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
