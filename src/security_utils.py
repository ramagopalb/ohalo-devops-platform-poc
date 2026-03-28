"""
Security utilities for Ohalo DevOps Platform POC.
Implements IAM policy validation, secret management patterns, and compliance checks.
"""
from __future__ import annotations
import re
import json
import hashlib
import base64
from typing import Optional, Any


def validate_iam_policy(policy: dict) -> list[str]:
    """
    Validate an AWS IAM policy document for least-privilege issues.
    Returns a list of violation strings (empty if valid).
    """
    violations = []
    if not isinstance(policy, dict):
        return ["Policy must be a dict"]

    version = policy.get("Version")
    if version not in ("2012-10-17", "2008-10-17"):
        violations.append(f"Invalid Version: {version!r}. Expected '2012-10-17'.")

    statements = policy.get("Statement", [])
    if not statements:
        violations.append("Policy must have at least one Statement.")

    for i, stmt in enumerate(statements):
        effect = stmt.get("Effect")
        if effect not in ("Allow", "Deny"):
            violations.append(f"Statement[{i}]: Effect must be 'Allow' or 'Deny', got {effect!r}")

        action = stmt.get("Action", [])
        if isinstance(action, str):
            action = [action]
        resource = stmt.get("Resource", [])
        if isinstance(resource, str):
            resource = [resource]

        # Overly permissive checks
        if effect == "Allow" and "*" in action:
            violations.append(f"Statement[{i}]: wildcard Action '*' violates least-privilege.")
        if effect == "Allow" and "*" in resource:
            violations.append(f"Statement[{i}]: wildcard Resource '*' should be scoped.")

    return violations


def generate_secret_name(service: str, environment: str, secret_type: str) -> str:
    """Generate a consistent secret name following naming conventions."""
    # Format: /{environment}/{service}/{secret_type}
    parts = [environment, service, secret_type]
    cleaned = [re.sub(r"[^a-zA-Z0-9_/-]", "", p) for p in parts]
    return "/" + "/".join(cleaned)


def mask_secret_value(value: str, visible_chars: int = 4) -> str:
    """Mask a secret value, showing only the last N characters."""
    if not value:
        return ""
    if len(value) <= visible_chars:
        return "*" * len(value)
    return "*" * (len(value) - visible_chars) + value[-visible_chars:]


def validate_secret_name(name: str) -> bool:
    """Validate AWS Secrets Manager secret name format."""
    if not name or len(name) > 512:
        return False
    # AWS allows letters, digits, /, _, +, =, ., @, -
    return bool(re.match(r'^[a-zA-Z0-9/_+=.@\-]+$', name))


def hash_config(config: dict) -> str:
    """Generate a SHA256 hash of a configuration dict (for change detection)."""
    serialized = json.dumps(config, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(serialized.encode()).hexdigest()


def encode_base64(value: str) -> str:
    """Base64-encode a string (for Kubernetes secrets)."""
    return base64.b64encode(value.encode()).decode()


def decode_base64(value: str) -> str:
    """Base64-decode a string."""
    return base64.b64decode(value.encode()).decode()


def build_vault_policy(
    policy_name: str,
    paths: list[dict],
) -> dict:
    """
    Build a HashiCorp Vault policy definition.
    Each path dict should have 'path' and 'capabilities' keys.
    """
    rules = []
    for entry in paths:
        path = entry.get("path", "")
        caps = entry.get("capabilities", [])
        caps_str = json.dumps(caps)
        rules.append(f'path "{path}" {{\n  capabilities = {caps_str}\n}}')
    return {
        "name": policy_name,
        "rules": "\n\n".join(rules),
        "paths": paths,
    }


def validate_vault_capabilities(capabilities: list[str]) -> list[str]:
    """Validate Vault path capabilities. Returns list of invalid entries."""
    valid = {"create", "read", "update", "delete", "list", "sudo", "deny"}
    return [c for c in capabilities if c not in valid]


def check_container_image_tag(image: str) -> dict:
    """
    Check if a container image reference follows security best practices.
    Returns a dict with 'compliant' bool and 'issues' list.
    """
    issues = []

    # Check for 'latest' tag
    if image.endswith(":latest") or (":" not in image.split("/")[-1]):
        issues.append("Image uses 'latest' tag or no tag — pin to a specific digest or version.")

    # Check for digest pinning (best practice)
    has_digest = "@sha256:" in image
    if not has_digest and not issues:
        issues.append("Consider pinning image to a SHA256 digest for reproducibility.")

    # Check for registry domain (should not be pulling from Docker Hub without approval)
    if "/" not in image and not image.startswith("library/"):
        issues.append("No registry domain specified — image pulls from Docker Hub by default.")

    return {
        "image": image,
        "compliant": len(issues) == 0,
        "issues": issues,
        "has_digest": has_digest,
    }


def build_network_policy_rule(
    source_namespace: str,
    source_labels: dict,
    ports: list[int],
) -> dict:
    """Build a Kubernetes NetworkPolicy ingress rule dict."""
    return {
        "from": [
            {
                "namespaceSelector": {
                    "matchLabels": {"kubernetes.io/metadata.name": source_namespace}
                },
                "podSelector": {"matchLabels": source_labels},
            }
        ],
        "ports": [{"port": p, "protocol": "TCP"} for p in ports],
    }


def iso27001_compliance_check(config: dict) -> dict:
    """
    Run ISO 27001-aligned compliance checks against a platform config dict.
    Returns findings with pass/fail per control.
    """
    controls = {
        "A.10.1.1 - Encryption in transit": config.get("tls_enabled", False),
        "A.10.1.2 - Encryption at rest": config.get("encryption_at_rest", False),
        "A.9.4.1 - Information access restriction": config.get("rbac_enabled", False),
        "A.12.1.2 - Change management": config.get("gitops_enabled", False),
        "A.12.4.1 - Event logging": config.get("audit_logging_enabled", False),
        "A.12.6.1 - Vulnerability management": config.get("container_scanning_enabled", False),
        "A.14.2.5 - Secure system engineering": config.get("policy_as_code_enabled", False),
    }
    passed = [k for k, v in controls.items() if v]
    failed = [k for k, v in controls.items() if not v]
    return {
        "controls": controls,
        "passed": passed,
        "failed": failed,
        "score_percent": round(len(passed) / len(controls) * 100, 1),
        "compliant": len(failed) == 0,
    }


def sanitize_label_value(value: str) -> str:
    """Sanitize a string to be a valid Kubernetes label value."""
    # Must start and end with alphanumeric, max 63 chars
    cleaned = re.sub(r"[^a-zA-Z0-9._\-]", "-", value)
    cleaned = cleaned.strip("-_.").strip()
    return cleaned[:63]
