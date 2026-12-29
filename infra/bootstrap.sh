#!/usr/bin/env bash
# One-time setup, run by a person in Azure Cloud Shell (https://shell.azure.com, choose Bash).
# It gives GitHub permission to publish the tracker, without any password being stored.
# Safe to run again.
#
#   LOCATION=francecentral bash infra/bootstrap.sh    # to choose the region yourself
set -euo pipefail

APP_GROUP=lux-internships
SETUP_GROUP=lux-internships-setup
IDENTITY=lux-internships-github

cd "$(dirname "$0")"
say() { printf '\n==> %s\n' "$*"; }

gh auth status >/dev/null 2>&1 || gh auth login --hostname github.com --git-protocol https --web
repo=$(gh repo view --json nameWithOwner --jq .nameWithOwner)
# GitHub signs its requests with the names and permanent ids of the owner and repository.
subject=$(gh api "repos/$repo" --jq '"repo:\(.owner.login)@\(.owner.id)/\(.name)@\(.id):ref:refs/heads/main"')

subscription=$(az account show --query id -o tsv)
tenant=$(az account show --query tenantId -o tsv)
offer=$(az rest --method get --url "https://management.azure.com/subscriptions/$subscription?api-version=2022-12-01" \
  --query subscriptionPolicies.quotaId -o tsv)
say "Subscription: $(az account show --query name -o tsv) ($offer)"
if [[ $offer == *StudentsStarter* ]]; then
  echo "This is the limited Starter subscription, so Azure may refuse the steps below."
fi

say "Switching on the Azure services (can take a few minutes)"
for service in Microsoft.App Microsoft.ManagedIdentity Microsoft.Storage; do
  az provider register --namespace "$service" --wait
done

# Student subscriptions only allow a few regions, so find one that is allowed
# and has Container Apps, closest to Luxembourg first.
if [[ $(az group exists --name "$APP_GROUP") == true ]]; then
  LOCATION=$(az group show --name "$APP_GROUP" --query location -o tsv)
elif [[ -z ${LOCATION:-} ]]; then
  allowed=$(az policy assignment list --query '[].parameters.listOfAllowedLocations.value[]' -o tsv | tr -d ' ' | tr '[:upper:]' '[:lower:]')
  offered=$(az provider show --namespace Microsoft.App \
    --query "resourceTypes[?resourceType=='managedEnvironments'].locations[]" -o tsv | tr -d ' ' | tr '[:upper:]' '[:lower:]')
  for region in westeurope francecentral germanywestcentral belgiumcentral switzerlandnorth northeurope uksouth \
    italynorth swedencentral norwayeast polandcentral spaincentral austriaeast $allowed; do
    if grep -qx "$region" <<<"$offered" && { [[ -z $allowed ]] || grep -qx "$region" <<<"$allowed"; }; then
      LOCATION=$region
      break
    fi
  done
fi
if [[ -z ${LOCATION:-} ]]; then
  echo "No suitable region found. Your subscription allows: $allowed" >&2
  exit 1
fi
say "Region: $LOCATION"

say "Creating two resource groups: one for the app, one for this setup"
az group create --name "$APP_GROUP" --location "$LOCATION" -o none
az group create --name "$SETUP_GROUP" --location "$LOCATION" -o none

say "Creating the storage account for Terraform's records"
storage=luxtf$(printf %s "$subscription" | sha256sum | cut -c1-15) # the name must be unique in the world
az storage account create --name "$storage" --resource-group "$SETUP_GROUP" --location "$LOCATION" \
  --sku Standard_LRS --min-tls-version TLS1_2 --allow-blob-public-access false \
  --allow-shared-key-access false -o none
az storage container-rm create --name tfstate --storage-account "$storage" --resource-group "$SETUP_GROUP" -o none

say "Creating the identity GitHub will use, trusted only for the main branch of $repo"
az identity create --name "$IDENTITY" --resource-group "$SETUP_GROUP" --location "$LOCATION" -o none
az identity federated-credential create --name github-main --identity-name "$IDENTITY" --resource-group "$SETUP_GROUP" \
  --issuer https://token.actions.githubusercontent.com --subject "$subject" --audiences api://AzureADTokenExchange -o none
client=$(az identity show --name "$IDENTITY" --resource-group "$SETUP_GROUP" --query clientId -o tsv)
principal=$(az identity show --name "$IDENTITY" --resource-group "$SETUP_GROUP" --query principalId -o tsv)

# It may change the app's group and write Terraform's records, and nothing else.
az role assignment create --assignee-object-id "$principal" --assignee-principal-type ServicePrincipal \
  --role Contributor --scope "$(az group show --name "$APP_GROUP" --query id -o tsv)" -o none
az role assignment create --assignee-object-id "$principal" --assignee-principal-type ServicePrincipal \
  --role "Storage Blob Data Contributor" \
  --scope "$(az storage account show --name "$storage" --resource-group "$SETUP_GROUP" --query id -o tsv)" -o none

say "Telling GitHub where to publish (these are addresses, not passwords)"
gh variable set AZURE_CLIENT_ID --repo "$repo" --body "$client"
gh variable set AZURE_TENANT_ID --repo "$repo" --body "$tenant"
gh variable set AZURE_SUBSCRIPTION_ID --repo "$repo" --body "$subscription"
gh variable set TF_STATE_ACCOUNT --repo "$repo" --body "$storage"

say "Waiting two minutes for Azure to apply the permissions, then publishing"
sleep "${WAIT:-120}"
gh workflow run deploy.yml --repo "$repo" --ref main
say "Done. Watch it here: https://github.com/$repo/actions"
