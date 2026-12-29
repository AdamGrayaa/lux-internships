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
