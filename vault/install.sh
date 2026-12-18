#!/bin/bash

set -e

cd /tmp

# Download the correct Vault version for x86_64
wget -O vault_2.2.2_linux_amd64.zip \
https://releases.hashicorp.com/vault/2.2.2/vault_2.2.2_linux_amd64.zip

# Check if unzip is installed
if ! command -v unzip &> /dev/null
then
    echo "unzip not found. Installing..."
    sudo apt-get update
    sudo apt-get install -y unzip
fi


# Extract AMD64 archive
unzip vault_2.2.2_linux_amd64.zip

# Install Vault executable
sudo install -m 0755 vault /usr/local/bin/vault

# Grant memory-locking capability
sudo setcap cap_ipc_lock=+ep /usr/local/bin/vault

# Return to original directory
cd -

echo "Vault installation completed!"

# Verify installation
vault version
getcap /usr/local/bin/vault
