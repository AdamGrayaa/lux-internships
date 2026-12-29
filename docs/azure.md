# The tracker on Azure

Change the code, push it to `main`, and a few minutes later the new version is live on Azure. Nobody clicks around in the Azure portal, and no password is stored anywhere.

```mermaid
flowchart LR
    A[Push to main] --> B[GitHub builds the container<br>and tests it]
    B --> C[Image stored in<br>GitHub's registry]
    C --> D[Terraform compares the plan<br>with what is on Azure]
    D --> E[Azure Container Apps<br>runs the new version]
```

## What each part does

| File | Its job |
| --- | --- |
| `server.py` | Serves the page and `/api/jobs` as one normal web server, and remembers the job list for 6 hours |
| `Dockerfile` | The recipe for the container: Python plus the tracker's files |
| `infra/main.tf` | The Azure setup, written as code for Terraform |
| `infra/tests/` | Checks that setup against a pretend Azure, for free |
| `infra/bootstrap.sh` | The one-time setup that lets GitHub publish to Azure |
| `.github/workflows/deploy.yml` | The steps GitHub runs on every change |

## Switch it on (once)

You need a full Azure subscription, such as Azure for Students. The more limited "Azure for Students Starter" may refuse Container Apps.

1. **Make the container image public**, so Azure can download it: open the [package settings](https://github.com/users/AdamGrayaa/packages/container/lux-internships/settings), choose "Change visibility", then "Public". GitHub does not let you make it private again. The image holds only the site's own code.
2. Open [Azure Cloud Shell](https://shell.azure.com), choose **Bash**, and paste:

       gh auth login --hostname github.com --git-protocol https --web
       gh repo clone AdamGrayaa/lux-internships
       bash lux-internships/infra/bootstrap.sh

3. Watch the first deployment in the repository's [Actions tab](https://github.com/AdamGrayaa/lux-internships/actions). The site's address is in its summary.

If a step fails, fix what the message says and run the script again. It picks up where it stopped.

## What it costs

[Azure's free monthly allowance for Container Apps](https://learn.microsoft.com/azure/container-apps/billing) covers about 200 hours of this app running. It only runs while someone is visiting and for a few minutes after, and never more than one copy at a time. The first visit after a quiet spell is slower, because the container has to start and read the job feeds again. Terraform's records take up a few kilobytes of paid storage, so expect that to be close to nothing.

## Switch it off

In Cloud Shell, this deletes everything on Azure:

    az group delete --name lux-internships
    az group delete --name lux-internships-setup

Then delete the `AZURE_CLIENT_ID` variable in the repository's settings (Secrets and variables, Actions, Variables), so GitHub stops trying to publish. Running `bootstrap.sh` again brings it all back.

## Questions you may get in an interview

**Why a container?** The same package runs on a laptop, in the tests and on Azure, so "it works on my machine" means it works everywhere.

**Why Terraform instead of the portal?** The setup is written down, reviewed like code and repeatable. Deleting it and creating it again gives the same result.

**How does GitHub log in to Azure without a password?** Through OpenID Connect. For each run, GitHub issues a short-lived signed token that says which repository and branch it comes from. Azure trusts only this repository's `main` branch, so there is no key to leak.

**What could a stolen token do?** Change the one resource group the app lives in and Terraform's records, and nothing else in the subscription. That is "least privilege".

**What is Terraform state, and why is it on Azure?** It is Terraform's record of what it created. Each GitHub run starts on an empty machine, so the record has to live somewhere shared. The storage also locks it, so two runs can't change it at once.

**What happens if a new version is broken?** The tests stop most mistakes before they reach Azure. If the container still fails its health check, Azure keeps sending visitors to the old version.

**Why Container Apps and not Kubernetes?** It is one small site. Container Apps can stop completely when nobody visits, and there is no cluster to look after.
