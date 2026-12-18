#!/usr/bin/env bash
set -euo pipefail

mkdir -p ~/vault-local/{tls,data} && cd ~/vault-local/tls

# CA
openssl genrsa -out ca.key 4096 # key, is secret, keep it safe
openssl req -x509 -new -nodes -key ca.key -sha256 -days 365 \
  -subj "/CN=Local Vault CA" -out ca.crt # the certificate,sharable, can be used to verify the key

# Server cert with SAN for 127.0.0.1
cat > vault.cnf <<'EOF'
[req]
distinguished_name = dn
req_extensions = v3
prompt = no
[dn]
CN = localhost
[v3]
subjectAltName = DNS:localhost,IP:127.0.0.1
EOF

# generate server key and certificate signing request (CSR)
openssl genrsa -out vault.key 2048 # generates a private key for Vault server
openssl req -new -key vault.key -out vault.csr -config vault.cnf # generates a certificate signing request (CSR) for the Vault server using the private key and the configuration file
openssl x509 -req -in vault.csr -CA ca.crt -CAkey ca.key -CAcreateserial \ 
  -out vault.crt -days 365 -sha256 -extfile vault.cnf -extensions v3  # requests a certificate from the CA using the CSR and signs it with the CA's private key, creating a server certificate for Vault