# Azure DevOps Pipelines

This directory contains Azure Pipelines YAML definitions, reusable job and
deployment templates, and helper scripts for a local HashiCorp Vault setup.
Pipeline templates are building blocks; they must be connected to the correct
Azure DevOps project, repositories, variable groups, service connections, and
agent pools before they can run.

## Directory layout

```text
.azure/
|-- pipelines/
|   |-- ci.yml
|   `-- banking-app-ci-cd.yml
|-- templates/
|   |-- jobs/
|   |   |-- README.md
|   |   |-- checkout.yml
|   |   |-- prepare.yml
|   |   |-- build.yml
|   |   |-- lint.yml
|   |   |-- unit-tests.yml
|   |   |-- integration-tests.yml
|   |   |-- e2e-tests.yml
|   |   |-- sast.yml
|   |   |-- security-scan.yml
|   |   |-- build-image.yml
|   |   |-- scan-image.yml
|   |   |-- push-image.yml
|   |   |-- dast.yml
|   |   `-- jobs.zip
      |-- scripts/
|   `-- deploy/
|       |-- deploy-aks.yml
|       |-- deploy-appservice.yml
|       |-- deploy-containerapps.yml
|       `-- stages/
|           |-- deploy-staging.yml
|           `-- deploy-production.yml
`-- vault/
    |-- install.sh
    |-- ca.sh
    |-- start-vault.sh
    |-- create-role.sh
    |-- login.sh
    `-- unset.sh
```

## Pipeline definitions

| File | Purpose |
| --- | --- |
| `pipelines/ci.yml` | CI and container delivery flow that retrieves secrets, checks out application code, runs quality gates, builds/scans an image, and promotes it. |
| `pipelines/banking-app-ci-cd.yml` | Example banking application CI/CD pipeline with configurable production deployment. |
| `templates/jobs/prepare.yml` | Authenticates to Vault, reads configured secrets, and exposes them as masked output variables. |
| `templates/jobs/checkout.yml` | Clones an application repository using credentials supplied through pipeline variables. |
| `templates/jobs/build.yml` | Restores packages from a configured Nexus NuGet feed and builds the application. |
| Other `templates/jobs/*.yml` | Reusable test, lint, security scan, image build, image scan, DAST, and image-promotion jobs. |
| `templates/deploy/*.yml` | Deployment jobs for AKS, Azure App Service, and Azure Container Apps. |
| `templates/deploy/stages/*.yml` | Staging and production deployment stages. |

For details on the expected pipeline parameters and variable groups, see
[`templates/jobs/README.md`](templates/jobs/README.md).

### Connect a pipeline in Azure DevOps

1. Push this directory to the Azure Repos repository that will store the
   pipeline YAML.
2. In Azure DevOps, create a pipeline and select the intended YAML file, such
   as `.azure/pipelines/ci.yml`.
3. Check every `template:` reference against the repository layout and Azure
   Pipelines template-path rules. Template paths must resolve to files in the
   repository; update the YAML references if templates are stored elsewhere.
4. Configure the referenced agent pool, variable groups, service connections,
   repositories, and environments, granting each pipeline only the required
   permissions.
5. Run a validation build and confirm the stages and output variables are
   connected as expected before enabling automatic triggers.

The YAML files are examples and are not interchangeable without configuration.
In particular, confirm that all referenced templates exist and that stage,
job, and output-variable names agree between the caller and each template.

## Vault helper scripts

These Bash scripts under `vault/` are local setup helpers, not Azure DevOps
pipeline tasks:

| Script | Purpose |
| --- | --- |
| `install.sh` | Downloads and installs the Vault CLI on a Debian/Ubuntu-style host. |
| `ca.sh` | Creates local TLS CA and Vault server certificates under `~/vault-local/tls`. |
| `start-vault.sh` | Writes a local Vault configuration and starts Vault with file storage, listening on `127.0.0.1:8200`. |
| `create-role.sh` | Enables a KV v2 secrets engine and AppRole, then creates a read policy for the sample secret path. |
| `login.sh` | Demonstrates authenticating to Vault and reading secrets for a pipeline. Review and configure it before use. |
| `unset.sh` | Attempts to unset shell variables listed in a local environment file. Review before running. |

Run scripts from a Bash-compatible environment. Inspect them before execution,
and only use the local Vault configuration for development or testing; it uses
local file storage and binds the listener to loopback.

## Configure Vault for pipeline use

1. Install Vault and generate TLS files with the relevant scripts.
2. Start the Vault server and initialize/unseal it using the official Vault
   procedure. Store recovery material outside this repository in an approved
   secrets manager.
3. Configure the KV v2 engine, least-privilege policy, and AppRole required by
   the pipeline. Replace all sample paths and values with project-specific
   configuration.
4. Add the Vault URL, authentication method, secret path, CA certificate, and
   AppRole credentials as protected Azure DevOps variables. Mark credential
   variables secret and restrict variable-group access to authorized
   pipelines.
5. Ensure the pipeline agent can reach the Vault endpoint and trust its TLS
   certificate. Do not disable TLS verification to work around certificate
   errors.

The `prepare.yml` template expects values corresponding to its parameters
(`hvcUrl`, `hvcMethod`, `hvcPath`, `hvcCaCert`, `hvcRoleId`, and `hvcSecretId`).
Use output-variable references from that job in dependent stages/jobs, and
avoid writing secret values to files or pipeline logs.

## Security notice

**Do not commit credentials, tokens, private keys, or recovery material.**
[`vault/login.sh`](vault/login.sh) and the repository-root
[`export.md`](../export.md) currently contain credential-like values, and
[`vault/create-role.sh`](vault/create-role.sh) contains sample secret values.
Treat any real or previously used values in them as exposed. Before using or
sharing this repository:

- Remove credentials and sample secrets from tracked files and pipeline logs.
- Revoke or rotate any value that was real, shared, or used outside a
  disposable local test.
- Regenerate Vault recovery material if it may have been exposed.
- Keep Vault private keys and secret files outside the repository and restrict
  their filesystem permissions.
- Use short-lived, least-privilege Vault tokens and AppRole SecretIDs; do not
  put them directly in YAML or scripts.

For Azure DevOps secret-variable guidance, see
[Set secret variables](https://learn.microsoft.com/en-us/azure/devops/pipelines/process/set-secret-variables).
For Vault operations, see the
[HashiCorp Vault documentation](https://developer.hashicorp.com/vault/docs).

![Uploaded test result to xenus](nexus.png)