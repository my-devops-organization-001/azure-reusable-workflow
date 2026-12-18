#!/usr/bin/env bash
set -euo pipefail
# KV v2 engine and a test secret
vault secrets enable -path=secret kv-v2
vault kv put secret/myapp db_password='S3cr3t!' api_key='abc123'

# Read-only policy
vault policy write azdo-read - <<'EOF'
path "secret/data/myapp" {
  capabilities = ["read"]
}
EOF

# AppRole for the pipeline
vault auth enable approle
vault write auth/approle/role/azdo-pipeline \
  token_policies="azdo-read" token_ttl=15m token_max_ttl=30m

# These two go into Azure DevOps as secret variables
vault read  -field=role_id   auth/approle/role/azdo-pipeline/role-id
vault write -f -field=secret_id auth/approle/role/azdo-pipeline/secret-id