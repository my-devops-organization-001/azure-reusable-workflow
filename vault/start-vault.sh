#!/usr/bin/env bash

# Run the vault server with the generated TLS certificates and configuration.
set -euo pipefail
sudo setcap cap_ipc_lock=+ep "$(which vault)"
getcap "$(which vault)"
cat > ~/vault-local/config.hcl <<EOF
ui = true
api_addr = "https://127.0.0.1:8200"
storage "file" { path = "$HOME/vault-local/data" }
listener "tcp" {
  address       = "127.0.0.1:8200"
  tls_cert_file = "$HOME/vault-local/tls/vault.crt"
  tls_key_file  = "$HOME/vault-local/tls/vault.key"
}
EOF

vault server -config=$HOME/vault-local/config.hcl