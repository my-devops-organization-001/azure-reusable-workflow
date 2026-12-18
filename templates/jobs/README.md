# Re-useable workflow
- The code contains in the folder is a set of pipeline template in azure devops
## Workflow order 
-  Prrepare stage
This stage consist of instructions for getting the Hashicorp vault secrets that will be used throuhg out the code 
[prepare state](./prepare.yml)
The secret to get is under in the [Ci pipiline](../../pipelines/ci.yml) at the prepare stage, The Kes used in the parameters must be use axaxtly in the azure variable group 
```yml
      - template: ../.azure/templates/jobs/prepare.yml
        parameters:
```

The key list below  must contain the secret in azure variable group
```
VAULT_ROLE_ID
VAULT_SECRET_ID
VAULT_URL
VAULT_METHOD
VAULT_PATH
VAULT_CA_CERT
```

## Checkout stage

The checkout stage is the logic that pull the code to the workspacce in the self hosted agent
- [Checkout](./checkout.yml) run the stage
```yml
- template: ../.azure/templates/jobs/checkout.yml
        parameters:
```

The key list below  must contain the secret in the Hashicorp Vault
```
REPO_URL="https://dev.azure.com/<ZDO_ORG>/<AZDO_PROJECT>/_git/<AZDO_REPO>"
REPO_BRANCH=name_of_branch
REPO_TOKEN=PAT
COMMIT=history-sha
```



```
access vault
VAULT_ROLE_ID
VAULT_SECRET_ID
VAULT_URL
VAULT_METHOD
VAULT_PATH
VAULT_CA_CERT

access code repo
REPO_URL
REPO_BRANCH
REPO_TOKEN

access Nexus registry
NEXUS_REGISTRY
NEXUS_USER
NEXUS_TOKEN

NEXUS_URL
NEXUS_REPORTS_REPO

NEXUS_NUGET_URL
NEXUS_NUGET_API_KEY

SPLUNK_URL
SPLUNK_HEC_TOKEN
DAST_TARGET_URL
```
