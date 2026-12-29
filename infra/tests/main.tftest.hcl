# Checks the setup against a pretend Azure, so it needs no account and costs nothing.

mock_provider "azurerm" {
  mock_data "azurerm_resource_group" {
    defaults = { location = "westeurope" }
  }
  mock_resource "azurerm_container_app_environment" {
    defaults = {
      id = "/subscriptions/00000000-0000-0000-0000-000000000000/resourceGroups/test/providers/Microsoft.App/managedEnvironments/test"
    }
  }
}

variables {
  image = "ghcr.io/example/tracker:abc"
}

run "stays_free_and_reachable" {
  assert {
    condition     = azurerm_container_app.tracker.template[0].min_replicas == 0
    error_message = "The app must stop when nobody visits."
  }
  assert {
    condition     = azurerm_container_app.tracker.template[0].max_replicas == 1
    error_message = "The app must never run more than one copy."
  }
  assert {
    condition     = azurerm_container_app.tracker.template[0].container[0].image == var.image
    error_message = "The app must run the image that was just built."
  }
  assert {
    condition     = azurerm_container_app.tracker.ingress[0].external_enabled && !azurerm_container_app.tracker.ingress[0].allow_insecure_connections
    error_message = "The site must be public and HTTPS only."
  }
  assert {
    condition     = azurerm_container_app_environment.app.location == "westeurope"
    error_message = "The app must be in the same region as its resource group."
  }
}
