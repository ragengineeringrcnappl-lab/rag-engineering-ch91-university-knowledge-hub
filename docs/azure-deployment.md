# Azure deployment (Chapter 91)

Template: `deploy/azure/main.bicep`.

What it creates:
- Azure Container Apps environment with three apps: control plane (8001), data plane (8000), UI (80).
- Azure Database for PostgreSQL Flexible Server with `vector` allow-listed (pgvector).
- Azure OpenAI account with two deployments: `text-embedding-3-large` (used at `dimensions=1536`) and `gpt-4o-mini`.
- Azure Key Vault for the identity, signing and service secrets.

Feature flags (Azure flags) are plain environment variables read by `backend/app/feature_flags.py`:

| Flag | Default | Effect |
|---|---|---|
| FF_AZURE_EMBEDDINGS_ENABLED | false | Use Azure `text-embedding-3-large` instead of the offline hashing embedder. |
| FF_AZURE_CHAT_ENABLED | false | Use the Azure chat deployment for answers instead of the extractive answerer. |
| FF_POLICY_CACHE_ENABLED | true | Serve repeated decisions from the bounded cache. |
| FF_DEGRADED_MODE_ENABLED | true | Allow low-risk reads from cache when the control plane is down. |

Status: the Bicep file is a template. It has NOT been deployed or validated here, because no Azure CLI or
subscription was available. Validate with `az bicep build --file deploy/azure/main.bicep` before use.

## Azure deployment flag

Deployment is OFF by default (`AZURE_DEPLOYMENT_ENABLED=false` in `.env.example`).
With the flag off, `deploy/azure/deploy.sh` prints a message and changes nothing.

To use it:

1. Copy `deploy/azure/main.parameters.example.json` to `deploy/azure/main.parameters.json`.
   Fill in every `<set-me...>` value. This file holds secrets and is git-ignored. Never commit it.
2. `az login`, then:
   ```bash
   export AZURE_DEPLOYMENT_ENABLED=true
   export AZURE_RESOURCE_GROUP=<rg-name>
   export AZURE_LOCATION=eastus
   export AZURE_DEPLOYMENT_MODE=validate   # or "deploy" to create resources
   bash deploy/azure/deploy.sh
   ```
3. In GitHub, the same flag is the repository variable `AZURE_DEPLOYMENT_ENABLED`. The deploy job
   uses OIDC secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, and the secret
   `AZURE_PARAMETERS_JSON`, with the contents of the parameters file. Variables:
   `AZURE_RESOURCE_GROUP`, `AZURE_LOCATION`, and optionally `AZURE_DEPLOYMENT_MODE`.

The Bicep template is validated in CI with `az bicep build` on every change under `deploy/azure/`.
The Azure OpenAI feature flags (`FF_AZURE_EMBEDDINGS_ENABLED`, `FF_AZURE_CHAT_ENABLED`) are separate.
They default to false in the app, so a deployed app still uses the offline embedder and extractive answers
until they are turned on.
