"""
Tests for CI/CD utilities module.
Covers GitHub Actions workflow generation, deployment strategies, DORA metrics, and OPA policies.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.cicd_utils import (
    build_github_actions_workflow,
    build_security_scan_job,
    build_canary_deployment_config,
    calculate_dora_metrics,
    validate_helm_values,
    build_opa_policy_check,
    parse_image_reference,
    estimate_pipeline_duration,
)


# ─── build_github_actions_workflow ───────────────────────────────────────────

class TestBuildGithubActionsWorkflow:
    def test_workflow_name(self):
        wf = build_github_actions_workflow("ci-pipeline", ["push"], {})
        assert wf["name"] == "ci-pipeline"

    def test_push_trigger(self):
        wf = build_github_actions_workflow("ci", ["push"], {})
        assert "push" in wf["on"]

    def test_pull_request_trigger(self):
        wf = build_github_actions_workflow("ci", ["pull_request"], {})
        assert "pull_request" in wf["on"]

    def test_schedule_trigger(self):
        wf = build_github_actions_workflow("ci", ["schedule"], {})
        assert "schedule" in wf["on"]

    def test_jobs_included(self):
        jobs = {"build": {"runs-on": "ubuntu-latest", "steps": []}}
        wf = build_github_actions_workflow("ci", ["push"], jobs)
        assert "build" in wf["jobs"]

    def test_multiple_triggers(self):
        wf = build_github_actions_workflow("ci", ["push", "pull_request"], {})
        assert "push" in wf["on"]
        assert "pull_request" in wf["on"]


# ─── build_security_scan_job ─────────────────────────────────────────────────

class TestBuildSecurityScanJob:
    def test_job_name(self):
        job = build_security_scan_job("myimage:v1")
        assert job["name"] == "trivy-scan"

    def test_trivy_action_used(self):
        job = build_security_scan_job("myimage:v1")
        step_names = [s.get("uses", "") for s in job["steps"]]
        assert any("trivy" in s for s in step_names)

    def test_severity_threshold(self):
        job = build_security_scan_job("myimage:v1", severity_threshold="CRITICAL")
        trivy_step = job["steps"][0]
        assert trivy_step["with"]["severity"] == "CRITICAL"

    def test_fail_on_fixable(self):
        job = build_security_scan_job("myimage:v1", fail_on_fixable=True)
        trivy_step = job["steps"][0]
        assert trivy_step["with"]["exit-code"] == "1"

    def test_no_fail_on_fixable(self):
        job = build_security_scan_job("myimage:v1", fail_on_fixable=False)
        trivy_step = job["steps"][0]
        assert trivy_step["with"]["exit-code"] == "0"

    def test_invalid_severity_raises(self):
        with pytest.raises(ValueError):
            build_security_scan_job("myimage:v1", severity_threshold="NONE")

    def test_sarif_upload_step(self):
        job = build_security_scan_job("myimage:v1")
        uses_list = [s.get("uses", "") for s in job["steps"]]
        assert any("upload-sarif" in u for u in uses_list)


# ─── build_canary_deployment_config ──────────────────────────────────────────

class TestBuildCanaryDeploymentConfig:
    def test_strategy_is_canary(self):
        cfg = build_canary_deployment_config()
        assert cfg["strategy"] == "canary"

    def test_initial_weight(self):
        cfg = build_canary_deployment_config(initial_weight=10)
        assert cfg["initial_weight_percent"] == 10

    def test_steps_reach_100(self):
        cfg = build_canary_deployment_config(initial_weight=20, increment=20)
        assert cfg["steps"][-1]["weight"] == 100

    def test_rollback_trigger_present(self):
        cfg = build_canary_deployment_config()
        assert "rollback_trigger" in cfg

    def test_error_rate_in_rollback(self):
        cfg = build_canary_deployment_config(rollback_error_rate=0.01)
        assert cfg["rollback_trigger"]["error_rate_threshold"] == 0.01

    def test_invalid_initial_weight_raises(self):
        with pytest.raises(ValueError):
            build_canary_deployment_config(initial_weight=0)

    def test_invalid_initial_weight_100_raises(self):
        with pytest.raises(ValueError):
            build_canary_deployment_config(initial_weight=100)

    def test_invalid_increment_raises(self):
        with pytest.raises(ValueError):
            build_canary_deployment_config(increment=0)

    def test_invalid_error_rate_raises(self):
        with pytest.raises(ValueError):
            build_canary_deployment_config(rollback_error_rate=0.0)


# ─── calculate_dora_metrics ───────────────────────────────────────────────────

class TestCalculateDoraMetrics:
    def test_elite_performer(self):
        result = calculate_dora_metrics(
            deployments_per_week=14,
            lead_time_hours=0.5,
            mttr_hours=0.25,
            change_failure_rate=0.01,
        )
        assert result["overall_rating"] == "Elite"

    def test_deployment_frequency_elite(self):
        result = calculate_dora_metrics(7, 0.5, 0.5, 0.01)
        assert result["deployment_frequency"]["rating"] == "Elite"

    def test_deployment_frequency_low(self):
        result = calculate_dora_metrics(0.1, 0.5, 0.5, 0.01)
        assert result["deployment_frequency"]["rating"] == "Low"

    def test_lead_time_high(self):
        result = calculate_dora_metrics(1, 24, 1, 0.05)
        assert result["lead_time_for_changes"]["rating"] == "High"

    def test_mttr_elite(self):
        result = calculate_dora_metrics(1, 1, 0.5, 0.05)
        assert result["mean_time_to_restore"]["rating"] == "Elite"

    def test_change_failure_rate_elite(self):
        result = calculate_dora_metrics(1, 1, 1, 0.03)
        assert result["change_failure_rate"]["rating"] == "Elite"

    def test_all_fields_present(self):
        result = calculate_dora_metrics(1, 1, 1, 0.1)
        assert "deployment_frequency" in result
        assert "lead_time_for_changes" in result
        assert "mean_time_to_restore" in result
        assert "change_failure_rate" in result
        assert "overall_rating" in result


# ─── validate_helm_values ─────────────────────────────────────────────────────

class TestValidateHelmValues:
    def test_all_present(self):
        values = {"image": {"repository": "nginx", "tag": "1.25"}}
        assert validate_helm_values(values, ["image.repository", "image.tag"]) == []

    def test_missing_key(self):
        values = {"image": {"repository": "nginx"}}
        missing = validate_helm_values(values, ["image.repository", "image.tag"])
        assert "image.tag" in missing

    def test_nested_missing(self):
        missing = validate_helm_values({}, ["replicas"])
        assert "replicas" in missing

    def test_deep_nesting(self):
        values = {"a": {"b": {"c": "found"}}}
        assert validate_helm_values(values, ["a.b.c"]) == []

    def test_empty_required(self):
        assert validate_helm_values({}, []) == []


# ─── parse_image_reference ────────────────────────────────────────────────────

class TestParseImageReference:
    def test_simple_image_tag(self):
        r = parse_image_reference("nginx:1.25")
        assert r["tag"] == "1.25"
        assert r["repository"] == "nginx"

    def test_registry_repo_tag(self):
        r = parse_image_reference("ghcr.io/myorg/myapp:v1.0")
        assert r["registry"] == "ghcr.io"
        assert r["repository"] == "myorg/myapp"
        assert r["tag"] == "v1.0"

    def test_digest_extracted(self):
        r = parse_image_reference("nginx@sha256:abc123")
        assert r["digest"] == "sha256:abc123"

    def test_no_tag_defaults_to_latest(self):
        r = parse_image_reference("nginx")
        assert r["tag"] == "latest"

    def test_full_ref_preserved(self):
        ref = "nginx:1.25"
        r = parse_image_reference(ref)
        assert r["full"] == ref


# ─── estimate_pipeline_duration ───────────────────────────────────────────────

class TestEstimatePipelineDuration:
    def test_serial_total(self):
        stages = [{"duration_seconds": 60}, {"duration_seconds": 30}]
        result = estimate_pipeline_duration(stages, parallelism=1)
        assert result["serial_duration_seconds"] == 90

    def test_parallel_faster_than_serial(self):
        stages = [{"duration_seconds": 60}, {"duration_seconds": 60}]
        result = estimate_pipeline_duration(stages, parallelism=2)
        assert result["parallel_duration_seconds"] <= result["serial_duration_seconds"]

    def test_stage_count(self):
        stages = [{"duration_seconds": 30}] * 5
        result = estimate_pipeline_duration(stages, parallelism=1)
        assert result["stages"] == 5

    def test_invalid_parallelism_raises(self):
        with pytest.raises(ValueError):
            estimate_pipeline_duration([], parallelism=0)

    def test_empty_stages(self):
        result = estimate_pipeline_duration([], parallelism=1)
        assert result["serial_duration_seconds"] == 0

    def test_speedup_percent_with_parallel(self):
        stages = [{"duration_seconds": 60}] * 4
        result = estimate_pipeline_duration(stages, parallelism=2)
        assert result["estimated_speedup_percent"] >= 0
