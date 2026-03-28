"""
CI/CD utilities for Ohalo DevOps Platform POC.
Manages GitHub Actions workflow generation, deployment strategies, and SLO gates.
"""
from __future__ import annotations
import re
from typing import Optional, Any


def build_github_actions_workflow(
    workflow_name: str,
    triggers: list[str],
    jobs: dict[str, dict],
) -> dict:
    """Build a GitHub Actions workflow configuration dict."""
    on_config: dict[str, Any] = {}
    for trigger in triggers:
        if trigger == "push":
            on_config["push"] = {"branches": ["main", "develop"]}
        elif trigger == "pull_request":
            on_config["pull_request"] = {"branches": ["main"]}
        elif trigger == "schedule":
            on_config["schedule"] = [{"cron": "0 2 * * 1"}]
        else:
            on_config[trigger] = {}

    return {
        "name": workflow_name,
        "on": on_config,
        "jobs": jobs,
    }


def build_security_scan_job(
    image_ref: str,
    severity_threshold: str = "HIGH",
    fail_on_fixable: bool = True,
) -> dict:
    """Build a GitHub Actions job for Trivy container scanning."""
    valid_severities = {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    if severity_threshold not in valid_severities:
        raise ValueError(f"Invalid severity_threshold: {severity_threshold!r}")

    return {
        "name": "trivy-scan",
        "runs-on": "ubuntu-latest",
        "steps": [
            {
                "name": "Run Trivy vulnerability scanner",
                "uses": "aquasecurity/trivy-action@master",
                "with": {
                    "image-ref": image_ref,
                    "format": "sarif",
                    "output": "trivy-results.sarif",
                    "severity": severity_threshold,
                    "exit-code": "1" if fail_on_fixable else "0",
                    "ignore-unfixed": str(not fail_on_fixable).lower(),
                },
            },
            {
                "name": "Upload Trivy scan results to GitHub Security tab",
                "uses": "github/codeql-action/upload-sarif@v2",
                "if": "always()",
                "with": {"sarif_file": "trivy-results.sarif"},
            },
        ],
    }


def build_canary_deployment_config(
    initial_weight: int = 20,
    increment: int = 20,
    interval_minutes: int = 5,
    rollback_error_rate: float = 0.05,
) -> dict:
    """Build a canary deployment configuration dict."""
    if not (1 <= initial_weight <= 99):
        raise ValueError("initial_weight must be between 1 and 99")
    if increment <= 0:
        raise ValueError("increment must be > 0")
    if not (0.0 < rollback_error_rate <= 1.0):
        raise ValueError("rollback_error_rate must be between 0.0 and 1.0")

    steps = []
    weight = initial_weight
    while weight < 100:
        steps.append({"weight": weight, "pause_minutes": interval_minutes})
        weight = min(weight + increment, 100)
    steps.append({"weight": 100, "pause_minutes": 0})

    return {
        "strategy": "canary",
        "initial_weight_percent": initial_weight,
        "increment_percent": increment,
        "interval_minutes": interval_minutes,
        "rollback_trigger": {
            "error_rate_threshold": rollback_error_rate,
            "metric": "http_request_errors_total",
        },
        "steps": steps,
    }


def calculate_dora_metrics(
    deployments_per_week: float,
    lead_time_hours: float,
    mttr_hours: float,
    change_failure_rate: float,
) -> dict:
    """Calculate DORA metrics ratings based on input values."""
    # Deployment Frequency
    if deployments_per_week >= 7:
        df_rating = "Elite"
    elif deployments_per_week >= 1:
        df_rating = "High"
    elif deployments_per_week >= 0.25:
        df_rating = "Medium"
    else:
        df_rating = "Low"

    # Lead Time for Changes
    if lead_time_hours < 1:
        lt_rating = "Elite"
    elif lead_time_hours <= 24 * 7:
        lt_rating = "High"
    elif lead_time_hours <= 24 * 30:
        lt_rating = "Medium"
    else:
        lt_rating = "Low"

    # MTTR
    if mttr_hours < 1:
        mttr_rating = "Elite"
    elif mttr_hours < 24:
        mttr_rating = "High"
    elif mttr_hours < 24 * 7:
        mttr_rating = "Medium"
    else:
        mttr_rating = "Low"

    # Change Failure Rate
    if change_failure_rate <= 0.05:
        cfr_rating = "Elite"
    elif change_failure_rate <= 0.15:
        cfr_rating = "High"
    elif change_failure_rate <= 0.30:
        cfr_rating = "Medium"
    else:
        cfr_rating = "Low"

    ratings = [df_rating, lt_rating, mttr_rating, cfr_rating]
    elite_count = ratings.count("Elite")
    overall = "Elite" if elite_count >= 3 else ("High" if ratings.count("High") + elite_count >= 3 else "Medium")

    return {
        "deployment_frequency": {"value": deployments_per_week, "unit": "per_week", "rating": df_rating},
        "lead_time_for_changes": {"value": lead_time_hours, "unit": "hours", "rating": lt_rating},
        "mean_time_to_restore": {"value": mttr_hours, "unit": "hours", "rating": mttr_rating},
        "change_failure_rate": {"value": change_failure_rate, "unit": "ratio", "rating": cfr_rating},
        "overall_rating": overall,
    }


def validate_helm_values(values: dict, required_keys: list[str]) -> list[str]:
    """Validate that a Helm values dict contains required keys."""
    missing = []
    for key in required_keys:
        # Support dot-notation: "image.repository"
        parts = key.split(".")
        current: Any = values
        found = True
        for part in parts:
            if not isinstance(current, dict) or part not in current:
                found = False
                break
            current = current[part]
        if not found:
            missing.append(key)
    return missing


def build_opa_policy_check(
    resource_type: str,
    required_labels: list[str],
    forbidden_annotations: Optional[list[str]] = None,
) -> dict:
    """Build an OPA policy configuration for Kubernetes resource validation."""
    return {
        "resource_type": resource_type,
        "rules": {
            "required_labels": required_labels,
            "forbidden_annotations": forbidden_annotations or [],
        },
        "enforcement": "deny",
        "message": f"Resource of type {resource_type!r} failed policy check.",
    }


def parse_image_reference(image_ref: str) -> dict:
    """Parse a Docker image reference into its components."""
    result: dict[str, Optional[str]] = {
        "registry": None,
        "repository": None,
        "tag": None,
        "digest": None,
        "full": image_ref,
    }

    # Extract digest
    if "@" in image_ref:
        image_ref, result["digest"] = image_ref.split("@", 1)

    # Extract tag
    if ":" in image_ref.split("/")[-1]:
        parts = image_ref.rsplit(":", 1)
        image_ref = parts[0]
        result["tag"] = parts[1]
    else:
        result["tag"] = "latest"

    # Split registry from repository
    parts = image_ref.split("/", 1)
    if len(parts) == 2 and ("." in parts[0] or ":" in parts[0] or parts[0] == "localhost"):
        result["registry"] = parts[0]
        result["repository"] = parts[1]
    else:
        result["repository"] = image_ref

    return result


def estimate_pipeline_duration(
    stages: list[dict],
    parallelism: int = 1,
) -> dict:
    """Estimate total CI/CD pipeline duration based on stage durations."""
    if parallelism < 1:
        raise ValueError("parallelism must be >= 1")

    serial_total = sum(s.get("duration_seconds", 0) for s in stages)
    parallel_total = sum(
        max(g) for g in [
            [s.get("duration_seconds", 0) for s in stages[i:i + parallelism]]
            for i in range(0, len(stages), parallelism)
        ]
    ) if stages else 0

    return {
        "stages": len(stages),
        "serial_duration_seconds": serial_total,
        "parallel_duration_seconds": parallel_total,
        "parallelism": parallelism,
        "estimated_speedup_percent": round(
            (1 - parallel_total / serial_total) * 100 if serial_total > 0 else 0, 1
        ),
    }
