# The tracker's Azure setup. GitHub runs this on every change to the main branch.

terraform {
  required_version = "~> 1.17"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 5.16"
    }
  }

  # Terraform's record of what it created. bootstrap.sh makes the storage account,
  # and the workflow passes its name.
  backend "azurerm" {
    container_name   = "tfstate"
    key              = "lux-internships.tfstate"
    use_oidc         = true
    use_azuread_auth = true
  }
}

provider "azurerm" {
  features {}
  # bootstrap.sh switches on the Azure services, because the GitHub identity
  # is only allowed to touch one resource group.
  resource_provider_registrations = "none"
}

variable "resource_group" {
  description = "The group bootstrap.sh made for the app."
  type        = string
  default     = "lux-internships"
}

variable "image" {
  description = "The container image to run, with the commit it was built from as its tag."
  type        = string
}

data "azurerm_resource_group" "app" {
  name = var.resource_group
}

# The place container apps run in.
resource "azurerm_container_app_environment" "app" {
  name                = "lux-internships"
  resource_group_name = data.azurerm_resource_group.app.name
  location            = data.azurerm_resource_group.app.location

  workload_profile {
    name                  = "Consumption" # pay only while the app runs
    workload_profile_type = "Consumption"
  }

  lifecycle {
    prevent_destroy = true # replacing this would change the site's address
  }
}

resource "azurerm_container_app" "tracker" {
  name                         = "tracker"
  resource_group_name          = data.azurerm_resource_group.app.name
  container_app_environment_id = azurerm_container_app_environment.app.id
  workload_profile_name        = "Consumption"
  revision_mode                = "Single" # a new version replaces the old one once it is healthy

  template {
    min_replicas = 0 # nobody visiting: nothing runs, so nothing is used up
    max_replicas = 1 # a rush of visitors can't run up a bill

    container {
      name   = "tracker"
      image  = var.image
      cpu    = 0.25
      memory = "0.5Gi"

      startup_probe {
        transport = "HTTP"
        path      = "/health"
        port      = 8080
      }

      liveness_probe {
        transport = "HTTP"
        path      = "/health"
        port      = 8080
      }
    }
  }

  ingress {
    external_enabled           = true  # reachable from the internet
    allow_insecure_connections = false # over HTTPS only
    target_port                = 8080

    traffic_weight {
      latest_revision = true
      percentage      = 100
    }
  }
}

output "url" {
  value = "https://${azurerm_container_app.tracker.ingress[0].fqdn}"
}
