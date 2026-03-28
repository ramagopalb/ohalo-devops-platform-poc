"""
Tests for GitHub Actions CI/CD pipeline configuration.
Validates security gate presence, BuildKit caching, canary deployment logic,
rollback mechanisms, and pipeline structure.
"""
import os
import re
import pytest
import yaml


def load_workflow():
    path = os.path.join(
        os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml"
    )
    with open(path) as f:
        return yaml.safe_load(f)


def load_workflow_raw():
    path = os.path.join(
        os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml"
    )
    with open(path) as f:
        return f.read()


class TestCICDWorkflowStructure:
    """Validate CI/CD workflow file structure and triggers."""

    def test_workflow_file_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml")
        assert os.path.exists(path), "ci-cd.yml must exist"

    def test_workflow_triggers_on_main_push(self):
        wf = load_workflow()
        assert "main" in wf.get("on", {}).get("push", {}).get("branches", []), \
            "Workflow must trigger on push to main"

    def test_workflow_triggers_on_develop_push(self):
        wf = load_workflow()
        branches = wf.get("on", {}).get("push", {}).get("branches", [])
        assert "develop" in branches, "Workflow must trigger on push to develop"

    def test_workflow_triggers_on_pull_request(self):
        wf = load_workflow()
        assert "pull_request" in wf.get("on", {}), "Workflow must trigger on pull_request"

    def test_workflow_has_manual_dispatch(self):
        wf = load_workflow()
        assert "workflow_dispatch" in wf.get("on", {}), \
            "Workflow must support manual dispatch for on-demand deployments"

    def test_workflow_has_concurrency_control(self):
        wf = load_workflow()
        assert "concurrency" in wf, "Workflow must have concurrency control to prevent duplicate runs"

    def test_workflow_jobs_defined(self):
        wf = load_workflow()
        assert "jobs" in wf and len(wf["jobs"]) > 0, "Workflow must define jobs"


class TestSecurityGates:
    """Validate all required security scanning jobs are present."""

    def test_trivy_scan_job_exists(self):
        wf = load_workflow()
        assert "trivy-scan" in wf["jobs"], "Trivy container scanning job must exist"

    def test_snyk_scan_job_exists(self):
        wf = load_workflow()
        assert "snyk-scan" in wf["jobs"], "Snyk dependency audit job must exist"

    def test_checkov_scan_job_exists(self):
        wf = load_workflow()
        assert "checkov-scan" in wf["jobs"], "Checkov IaC scanning job must exist"

    def test_opa_policy_job_exists(self):
        wf = load_workflow()
        assert "opa-policy" in wf["jobs"], "OPA policy compliance job must exist"

    def test_security_gates_run_in_parallel(self):
        wf = load_workflow()
        jobs = wf["jobs"]
        # Trivy, Snyk, Checkov, OPA should all depend on lint (not each other) = parallel
        trivy_needs = jobs.get("trivy-scan", {}).get("needs", [])
        snyk_needs = jobs.get("snyk-scan", {}).get("needs", [])
        checkov_needs = jobs.get("checkov-scan", {}).get("needs", [])
        opa_needs = jobs.get("opa-policy", {}).get("needs", [])
        # None of the security gates should depend on each other
        if isinstance(trivy_needs, str):
            trivy_needs = [trivy_needs]
        if isinstance(snyk_needs, str):
            snyk_needs = [snyk_needs]
        assert "snyk-scan" not in trivy_needs, "Trivy and Snyk should run in parallel"
        assert "trivy-scan" not in snyk_needs, "Trivy and Snyk should run in parallel"

    def test_trivy_exits_on_critical_vulnerabilities(self):
        raw = load_workflow_raw()
        assert "exit-code" in raw and '"1"' in raw, \
            "Trivy must be configured to exit with code 1 on critical vulnerabilities"

    def test_trivy_scans_critical_and_high(self):
        raw = load_workflow_raw()
        assert "CRITICAL,HIGH" in raw, "Trivy must scan for CRITICAL and HIGH severity"

    def test_snyk_fails_on_high_severity(self):
        raw = load_workflow_raw()
        assert "severity-threshold=high" in raw or "severity_threshold" in raw, \
            "Snyk must fail on high severity vulnerabilities"

    def test_checkov_scans_terraform(self):
        raw = load_workflow_raw()
        assert "terraform" in raw.lower() and "checkov" in raw.lower(), \
            "Checkov must scan Terraform IaC"

    def test_sarif_output_uploaded_to_github_security(self):
        raw = load_workflow_raw()
        assert "upload-sarif" in raw, "Security scan results must be uploaded to GitHub Security tab"

    def test_build_push_requires_all_security_gates(self):
        wf = load_workflow()
        build_needs = wf["jobs"].get("build-push", {}).get("needs", [])
        if isinstance(build_needs, str):
            build_needs = [build_needs]
        assert "trivy-scan" in build_needs, "Build must wait for Trivy scan"
        assert "snyk-scan" in build_needs, "Build must wait for Snyk scan"
        assert "checkov-scan" in build_needs, "Build must wait for Checkov scan"
        assert "opa-policy" in build_needs, "Build must wait for OPA policy check"


class TestBuildAndCaching:
    """Validate Docker BuildKit caching configuration."""

    def test_buildkit_cache_from_configured(self):
        raw = load_workflow_raw()
        assert "cache-from: type=gha" in raw, \
            "BuildKit must use GitHub Actions cache for layer reuse"

    def test_buildkit_cache_to_configured(self):
        raw = load_workflow_raw()
        assert "cache-to: type=gha,mode=max" in raw, \
            "BuildKit must write cache with mode=max for maximum layer reuse"

    def test_docker_buildx_setup_present(self):
        raw = load_workflow_raw()
        assert "setup-buildx-action" in raw, "Docker Buildx must be set up for BuildKit support"

    def test_image_signing_configured(self):
        raw = load_workflow_raw()
        assert "cosign" in raw, "Images must be signed with cosign for supply chain security"

    def test_image_provenance_enabled(self):
        raw = load_workflow_raw()
        assert "provenance: true" in raw, "Docker build must generate SBOM provenance"


class TestCanaryDeployment:
    """Validate canary deployment and rollback logic."""

    def test_deploy_staging_job_exists(self):
        wf = load_workflow()
        assert "deploy-staging" in wf["jobs"], "Staging deployment job must exist"

    def test_deploy_production_job_exists(self):
        wf = load_workflow()
        assert "deploy-production" in wf["jobs"], "Production deployment job must exist"

    def test_canary_weight_configured(self):
        raw = load_workflow_raw()
        assert "canary" in raw.lower(), "Canary deployment logic must be configured"

    def test_production_requires_staging_success(self):
        wf = load_workflow()
        prod_needs = wf["jobs"].get("deploy-production", {}).get("needs", [])
        if isinstance(prod_needs, str):
            prod_needs = [prod_needs]
        assert "deploy-staging" in prod_needs, \
            "Production deployment must require successful staging deployment"

    def test_production_runs_only_on_main(self):
        wf = load_workflow()
        prod_job = wf["jobs"].get("deploy-production", {})
        condition = prod_job.get("if", "")
        assert "main" in str(condition), \
            "Production deployment must only run on main branch"

    def test_helm_atomic_flag_for_production(self):
        raw = load_workflow_raw()
        assert "--atomic" in raw, \
            "Production helm deploy must use --atomic for automatic rollback on failure"

    def test_rollback_on_failure_configured(self):
        raw = load_workflow_raw()
        assert "rollback" in raw.lower(), "Rollback logic must be configured"
        assert "if: failure()" in raw, "Rollback must trigger on job failure"

    def test_environment_protection_staging(self):
        wf = load_workflow()
        staging_env = wf["jobs"].get("deploy-staging", {}).get("environment", {})
        if isinstance(staging_env, str):
            env_name = staging_env
        else:
            env_name = staging_env.get("name", "")
        assert "staging" in env_name.lower(), "Staging deployment must use staging environment"

    def test_environment_protection_production(self):
        wf = load_workflow()
        prod_env = wf["jobs"].get("deploy-production", {}).get("environment", {})
        if isinstance(prod_env, str):
            env_name = prod_env
        else:
            env_name = prod_env.get("name", "")
        assert "production" in env_name.lower() or "prod" in env_name.lower(), \
            "Production deployment must use production environment (requires approval)"


class TestTestsJob:
    """Validate unit test job in pipeline."""

    def test_test_job_exists(self):
        wf = load_workflow()
        assert "test" in wf["jobs"], "Unit test job must exist"

    def test_coverage_upload_configured(self):
        raw = load_workflow_raw()
        assert "codecov" in raw.lower() or "coverage" in raw.lower(), \
            "Test coverage must be reported"

    def test_junit_output_configured(self):
        raw = load_workflow_raw()
        assert "junit-xml" in raw or "junit_xml" in raw, \
            "JUnit XML output must be configured for test result publishing"
