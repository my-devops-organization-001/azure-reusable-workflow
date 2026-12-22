#!/usr/bin/env python3
"""Package unit-test audit evidence and publish it to a Nexus raw repository.

Required environment variables:
    RESULTS_DIR, NEXUS_AUDIT_URL, NEXUS_USER, NEXUS_TOKEN

Local testing only: ALLOW_INSECURE_LOCALHOST=true permits http://localhost URLs.

Optional (Azure DevOps supplies most of these automatically):
    APPLICATION_NAME, SYSTEM_DEFINITIONID, BUILD_BUILDID, SYSTEM_JOBID,
    SYSTEM_JOBATTEMPT, BUILD_BUILDNUMBER, BUILD_SOURCEBRANCH,
    BUILD_SOURCEVERSION, BUILD_REPOSITORY_NAME, AGENT_NAME, AGENT_OS,
    AGENT_JOBSTATUS
"""

import base64
import hashlib
import json
import logging
import os
import re
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

log = logging.getLogger("audit-publisher")

UPLOAD_TIMEOUT_SECONDS = 180
UPLOAD_ATTEMPTS = 3
MANIFEST_NAME = "evidence-manifest.json"
METADATA_NAME = "build-metadata.json"

# Only top-level JSON files are archived and uploaded (subfolders are ignored).
ARCHIVE_PATTERN = "*.json"

# Evidence that must exist (top level, non-empty) or the job fails after upload.
REQUIRED_EVIDENCE = (
    "quality-gate-summary.json",
    "coverage.json",
)

SEGMENT_PATTERN = re.compile(r"[A-Za-z0-9._-]+")


# ==========================================
# 1. Security and utility functions
# ==========================================

class NoRedirectHandler(HTTPRedirectHandler):
    """Never follow redirects, so credentials cannot be forwarded elsewhere."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AuditError(RuntimeError):
    """Expected failure with a message that is safe to print."""


def env(name, default=None):
    """Return an env var, treating unresolved Azure macros like $(Var) as unset."""
    value = os.environ.get(name, "").strip()
    if value.startswith("$(") and value.endswith(")"):
        value = ""
    if value:
        return value
    if default is not None:
        return default
    raise AuditError(f"Required environment variable missing or unresolved: {name}")


def safe_segment(name, value):
    """Validate a value that becomes one URL path segment."""
    if value in (".", "..") or not SEGMENT_PATTERN.fullmatch(value):
        raise AuditError(
            f"{name} contains characters that are not allowed in a repository "
            "path (allowed: letters, digits, '.', '_', '-')."
        )
    return value


LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")


def validate_nexus_url(url):
    """Require HTTPS. Plain HTTP is allowed only when ALLOW_INSECURE_LOCALHOST=true
    AND the host is the local machine, so credentials never cross a network in clear text."""
    parsed = urlsplit(url)
    if parsed.username or parsed.password or parsed.query or parsed.fragment or not parsed.hostname:
        raise AuditError("NEXUS_AUDIT_URL must not contain credentials, a query or a fragment.")
    if parsed.scheme == "https":
        return
    allow_local = os.environ.get("ALLOW_INSECURE_LOCALHOST", "").lower() == "true"
    if parsed.scheme == "http" and allow_local and parsed.hostname in LOCAL_HOSTS:
        log.warning("Using plain HTTP to %s (local testing only).", parsed.hostname)
        return
    raise AuditError(
        "NEXUS_AUDIT_URL must be HTTPS. For local testing against localhost only, "
        "set ALLOW_INSECURE_LOCALHOST=true."
    )


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def mask_secret(value):
    """Ask Azure DevOps to mask a secret in all subsequent log output."""
    print(f"##vso[task.setsecret]{value}")


def set_output_variable(name, value):
    if "\n" in value or "\r" in value:
        raise AuditError(f"Refusing to emit multi-line pipeline variable: {name}")
    print(f"##vso[task.setvariable variable={name};isOutput=true]{value}")


def collect_files(results_dir):
    """Only top-level *.json files (no subfolders) are archived; reject symlinks."""
    files = []
    for path in sorted(results_dir.glob(ARCHIVE_PATTERN)):
        if path.is_symlink():
            raise AuditError(f"Symbolic links are not allowed in audit evidence: {path.name}")
        if path.is_file():
            files.append(path)
    return files


def normalise_tarinfo(info):
    """Strip owner and timestamp noise so archives do not leak agent details."""
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mode = 0o644
    return info


HTTP_HINTS = {
    400: "Often 'redeploy disabled' on a path that already exists, or an invalid path. Use a new attempt/build id.",
    401: "Credentials rejected. Check NEXUS_USER and NEXUS_TOKEN.",
    403: "Authenticated but not allowed. The user needs nexus:repository-view:raw:<repo>:add,edit.",
    404: "Wrong URL. It must look like https://host/repository/<repo-name> and the repository must exist.",
    405: "The URL does not point at a hosted raw repository (group or proxy repo, or a UI URL).",
    413: "A reverse proxy is limiting the upload size (nginx: client_max_body_size 0).",
}


def upload_file(opener, file_path, destination, authorization, content_type):
    """PUT a file with limited retries on transient failures."""
    size = file_path.stat().st_size
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        log.info("Uploading %s (attempt %d/%d)", file_path.name, attempt, UPLOAD_ATTEMPTS)
        try:
            with file_path.open("rb") as file:
                request = Request(
                    destination,
                    data=file,
                    method="PUT",
                    headers={
                        "Authorization": authorization,
                        "Content-Type": content_type,
                        "Content-Length": str(size),
                    },
                )
                with opener.open(request, timeout=UPLOAD_TIMEOUT_SECONDS) as response:
                    log.info("Upload successful: HTTP %d", response.status)
                    return
        except HTTPError as error:
            # Redirects are blocked, so 3xx also lands here: never retry those.
            transient = error.code in (408, 429) or error.code >= 500
            if not transient or attempt == UPLOAD_ATTEMPTS:
                hint = HTTP_HINTS.get(error.code, "")
                raise AuditError(
                    f"Nexus upload of {file_path.name} failed: HTTP {error.code} {error.reason}. {hint}".strip()
                ) from None
            log.warning("Transient HTTP %d, retrying", error.code)
        except (URLError, TimeoutError, ConnectionError) as error:
            if attempt == UPLOAD_ATTEMPTS:
                raise AuditError(f"Nexus upload of {file_path.name} failed: {type(error).__name__}") from None
            log.warning("Network error (%s), retrying", type(error).__name__)
        time.sleep(2 ** attempt)


# ==========================================
# 2. Evidence handling
# ==========================================

def build_metadata(application, pipeline_id, build_id, job_id, job_attempt):
    return {
        "application": application,
        "pipelineId": pipeline_id,
        "buildId": build_id,
        "buildNumber": os.environ.get("BUILD_BUILDNUMBER"),
        "jobId": job_id,
        "jobAttempt": job_attempt,
        "sourceBranch": os.environ.get("BUILD_SOURCEBRANCH"),
        "commit": os.environ.get("BUILD_SOURCEVERSION"),
        "repository": os.environ.get("BUILD_REPOSITORY_NAME"),
        "agentName": os.environ.get("AGENT_NAME"),
        "agentOS": os.environ.get("AGENT_OS"),
        "jobStatusBeforeUpload": os.environ.get("AGENT_JOBSTATUS"),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def find_missing_evidence(results_dir):
    return [
        pattern
        for pattern in REQUIRED_EVIDENCE
        if not any(p.is_file() and p.stat().st_size > 0 for p in results_dir.glob(pattern))
    ]


def write_manifest(results_dir, missing_evidence):
    files = [
        {
            "path": path.relative_to(results_dir).as_posix(),
            "size": path.stat().st_size,
            "sha256": sha256_file(path),
        }
        for path in collect_files(results_dir)
        if path.name != MANIFEST_NAME
    ]
    manifest = {"missingEvidence": missing_evidence, "files": files}
    (results_dir / MANIFEST_NAME).write_text(json.dumps(manifest, indent=4), encoding="utf-8")


def build_archive(results_dir, archive):
    with tarfile.open(archive, mode="w:gz") as tar:
        files = collect_files(results_dir)
        log.info("Archiving %d file(s) from %s", len(files), results_dir.resolve())
        for path in files:
            log.info("  + %s (%d bytes)", path.relative_to(results_dir).as_posix(), path.stat().st_size)
            tar.add(
                path,
                arcname=path.relative_to(results_dir).as_posix(),
                recursive=False,
                filter=normalise_tarinfo,
            )


# ==========================================
# 3. Main workflow
# ==========================================

def main():
    results_dir = Path(env("RESULTS_DIR"))
    nexus_url = env("NEXUS_AUDIT_URL").rstrip("/")
    nexus_user = env("NEXUS_USER")
    nexus_token = env("NEXUS_TOKEN")

    mask_secret(nexus_token)
    validate_nexus_url(nexus_url)

    # Fallbacks keep local runs working; pipeline runs always have real values.
    fallback = str(int(time.time()))
    application = safe_segment("APPLICATION_NAME", env("APPLICATION_NAME", f"{fallback}-app"))
    pipeline_id = safe_segment("SYSTEM_DEFINITIONID", env("SYSTEM_DEFINITIONID", fallback))
    build_id = safe_segment("BUILD_BUILDID", env("BUILD_BUILDID", fallback))
    job_id = safe_segment("SYSTEM_JOBID", env("SYSTEM_JOBID", fallback))
    job_attempt = safe_segment("SYSTEM_JOBATTEMPT", env("SYSTEM_JOBATTEMPT", "1"))

    results_dir.mkdir(parents=True, exist_ok=True)

    metadata = build_metadata(application, pipeline_id, build_id, job_id, job_attempt)
    (results_dir / METADATA_NAME).write_text(json.dumps(metadata, indent=4), encoding="utf-8")

    missing_evidence = find_missing_evidence(results_dir)
    write_manifest(results_dir, missing_evidence)

    authorization = "Basic " + base64.b64encode(f"{nexus_user}:{nexus_token}".encode("utf-8")).decode("ascii")
    opener = build_opener(NoRedirectHandler())

    destination = (
        f"{nexus_url}/{application}/unit-tests/"
        f"pipeline-{pipeline_id}/build-{build_id}/"
        f"job-{job_id}/attempt-{job_attempt}"
    )

    with tempfile.TemporaryDirectory(prefix="nexus-audit-") as temporary_directory:
        archive = Path(temporary_directory) / "unit-test-audit.tar.gz"
        build_archive(results_dir, archive)

        checksum = sha256_file(archive)
        checksum_file = archive.with_name(archive.name + ".sha256")
        checksum_file.write_text(f"{checksum}  {archive.name}\n", encoding="utf-8")

        upload_file(opener, archive, f"{destination}/{archive.name}", authorization, "application/gzip")
        upload_file(opener, checksum_file, f"{destination}/{checksum_file.name}", authorization, "text/plain")

    log.info("Audit location: %s", destination)
    log.info("Archive SHA256: %s", checksum)
    set_output_variable("auditUrl", destination)
    set_output_variable("auditSha256", checksum)

    # Evidence is uploaded even when incomplete (so it can be inspected),
    # but the job still fails.
    if missing_evidence:
        print("##vso[task.logissue type=error]Incomplete audit evidence was uploaded.")
        for evidence in missing_evidence:
            log.error("Missing evidence: %s", evidence)
        return 1

    log.info("Nexus audit publishing completed.")
    return 0


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    try:
        sys.exit(main())
    except AuditError as error:
        print(f"##vso[task.logissue type=error]Nexus audit publishing failed: {error}")
        sys.exit(1)
    except Exception as error:  # Never echo the exception text: it could carry secrets.
        print(f"##vso[task.logissue type=error]Nexus audit publishing failed: {type(error).__name__}")
        sys.exit(1)