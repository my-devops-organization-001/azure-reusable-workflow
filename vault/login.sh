      set -euo pipefail
      export HVC_URL="https://127.0.0.1:8200"
      export HVC_METHOD="approle"
      export HVC_PATH="secret/data/myapp"
      export VAULT_ROLE_ID="5cec16a9-422b-3dfe-6d99-2986ac8cad13"
      export VAULT_SECRET_ID="44501e72-1ba3-b11e-0316-44be66b4e44f"
      export CA_CERT="$(cat ~/vault-local/tls/ca.crt | sed 's/$/\\n/' | tr -d '\n')"

      echo "Connecting to HashiCorp Vault at ${HVC_URL} using method ${HVC_METHOD} and path ${HVC_PATH}"

      command -v jq >/dev/null || { echo "##vso[task.logissue type=error]jq is required on the agent"; exit 1; }

      CURL=(curl --silent --show-error --fail --max-time 30)

      # ---- 0. Write the CA cert string to a temp file ----
      if [[ -n "${CA_CERT:-}" ]]; then
        CA_FILE="$(mktemp)"
        trap 'rm -f "$CA_FILE"' EXIT
        # printf %b turns literal "\n" into real newlines if the variable was saved on one line
        printf '%b\n' "$CA_CERT" > "$CA_FILE"
        grep -q "BEGIN CERTIFICATE" "$CA_FILE" || { echo "##vso[task.logissue type=error]CA_CERT does not look like a PEM certificate"; exit 1; }
        CURL+=(--cacert "$CA_FILE")
      fi

      # ---- 1. Authenticate ----
      case "$HVC_METHOD" in
        approle)
          payload=$(jq -n --arg r "$VAULT_ROLE_ID" --arg s "$VAULT_SECRET_ID" \
                    '{role_id:$r, secret_id:$s}')
          VAULT_TOKEN=$("${CURL[@]}" --request POST --data "$payload" \
                    "${HVC_URL}/v1/auth/approle/login" | jq -r '.auth.client_token')
          ;;
        userpass)
          payload=$(jq -n --arg p "$VAULT_PASSWORD" '{password:$p}')
          VAULT_TOKEN=$("${CURL[@]}" --request POST --data "$payload" \
                    "${HVC_URL}/v1/auth/userpass/login/${VAULT_USERNAME}" | jq -r '.auth.client_token')
          ;;
        token)
          : "${VAULT_TOKEN:?VAULT_TOKEN must be set for token auth}"
          ;;
        *)
          echo "##vso[task.logissue type=error]Unsupported hvcMethod: $HVC_METHOD"; exit 1 ;;
      esac

      [[ -z "${VAULT_TOKEN:-}" || "$VAULT_TOKEN" == "null" ]] && { echo "##vso[task.logissue type=error]Vault login failed"; exit 1; }
      echo "##vso[task.setsecret]$VAULT_TOKEN"

      # ---- 2. Read secrets ----
      resp=$("${CURL[@]}" --header "X-Vault-Token: $VAULT_TOKEN" "${HVC_URL}/v1/${HVC_PATH}")
      data=$(jq -c 'if (.data.data and .data.metadata) then .data.data else .data end' <<<"$resp")

      # ---- 3. Export each key as a masked pipeline variable ----
      count=0
      while IFS= read -r key; do
        value=$(jq -r --arg k "$key" '.[$k] | tostring' <<<"$data")
        name=$(printf '%s' "$key" | tr -c 'A-Za-z0-9_' '_' | tr '[:lower:]' '[:upper:]')

        value=${value//'%'/'%25'} # escape % first
        value=${value//$'\r'/'%0D'} # escape carriage return
        value=${value//$'\n'/'%0A'} # escape newlines

        echo "##vso[task.setsecret]$value"
        printf '%s=%s\n' "$name" "$value" >> env # for debugging only, will be masked in logs``
       # echo "##vso[task.setvariable variable=${name};issecret=true]$value"
        echo "##vso[task.setvariable variable=${name};issecret=true;isOutput=true]$value"
        echo "Exported secret -> $name"
        count=$((count+1))
      done < <(jq -r 'keys[]' <<<"$data")

      echo "Loaded $count secret(s)"

      # ---- 4. Revoke the short-lived token ----
      "${CURL[@]}" --request POST --header "X-Vault-Token: $VAULT_TOKEN" \
        "${HVC_URL}/v1/auth/token/revoke-self" >/dev/null || true