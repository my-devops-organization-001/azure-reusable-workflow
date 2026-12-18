#!/bin/bash

unset_exported_var() {
local ENV_FILE= "${1:-.azure_env.sh}"
while IFS='=' read -r key value; do
    # Skip empty lines and comments
    [[ -z "$key" || "$key" == \#* ]] && continue
    # Trim whitespace
    key="${key// /}"
    unset "$key"
    echo $value;
    echo "Unset: $key"
done < "$ENV_FILE"

}

unset_exported_var