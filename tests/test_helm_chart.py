"""
Tests for the Helm chart configuration for Ohalo data platform.
Validates chart structure, values schema, security contexts, resource limits,
and deployment modes (SaaS vs self-hosted).
"""
import os
import pytest


class TestHelmChartStructure:
    """Validate Helm chart file structure and metadata."""

    def test_helm_chart_directory_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "helm", "data-platform")
        assert os.path.exists(path), "Helm chart directory must exist"

    def test_helm_chart_yaml_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "helm", "data-platform", "Chart.yaml")
        assert os.path.exists(path), "Chart.yaml must exist"

    def test_helm_values_yaml_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "helm", "data-platform", "values.yaml")
        assert os.path.exists(path), "values.yaml must exist"

    def test_helm_templates_directory_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "helm", "data-platform", "templates")
        assert os.path.exists(path), "templates/ directory must exist"


class TestHelmSaaSValues:
    """Validate Helm values for SaaS deployment mode."""

    def test_saas_deployment_mode_set(self, helm_values_saas):
        assert helm_values_saas["global"]["deploymentMode"] == "saas"

    def test_saas_image_tag_set(self, helm_values_saas):
        assert helm_values_saas["image"]["tag"] != "", "Image tag must be set in SaaS mode"
        assert helm_values_saas["image"]["tag"] != "latest", \
            "Image tag must not be 'latest' — use explicit SHA or semver"

    def test_saas_replica_count_minimum(self, helm_values_saas):
        assert helm_values_saas["replicaCount"] >= 2, \
            "SaaS mode must have at least 2 replicas for HA"

    def test_saas_resource_limits_set(self, helm_values_saas):
        resources = helm_values_saas["resources"]
        assert "limits" in resources, "CPU/memory limits must be set"
        assert "requests" in resources, "CPU/memory requests must be set"
        assert "cpu" in resources["limits"]
        assert "memory" in resources["limits"]

    def test_saas_elasticsearch_enabled(self, helm_values_saas):
        assert helm_values_saas["elasticsearch"]["enabled"] is True, \
            "Elasticsearch must be enabled in SaaS mode"

    def test_saas_redis_enabled(self, helm_values_saas):
        assert helm_values_saas["redis"]["enabled"] is True, \
            "Redis must be enabled in SaaS mode"

    def test_saas_autoscaling_enabled(self, helm_values_saas):
        assert helm_values_saas["autoscaling"]["enabled"] is True, \
            "Autoscaling must be enabled in SaaS mode for variable workloads"

    def test_saas_autoscaling_max_replicas_sufficient(self, helm_values_saas):
        assert helm_values_saas["autoscaling"]["maxReplicas"] >= 10, \
            "HPA max replicas must be sufficient for production burst capacity"

    def test_saas_hpa_cpu_threshold_reasonable(self, helm_values_saas):
        threshold = helm_values_saas["autoscaling"]["targetCPUUtilizationPercentage"]
        assert 50 <= threshold <= 80, \
            f"HPA CPU threshold {threshold}% outside recommended range 50-80%"

    def test_saas_irsa_annotation_set(self, helm_values_saas):
        annotations = helm_values_saas["serviceAccount"]["annotations"]
        assert "eks.amazonaws.com/role-arn" in annotations, \
            "IRSA annotation must be set for SaaS mode (AWS IRSA)"

    def test_saas_security_context_non_root(self, helm_values_saas):
        pod_sc = helm_values_saas["podSecurityContext"]
        assert pod_sc.get("runAsNonRoot") is True, \
            "Pods must run as non-root (security best practice)"

    def test_saas_security_context_run_as_user(self, helm_values_saas):
        pod_sc = helm_values_saas["podSecurityContext"]
        uid = pod_sc.get("runAsUser", 0)
        assert uid > 0, "runAsUser must be set to a non-root UID"

    def test_saas_container_no_privilege_escalation(self, helm_values_saas):
        container_sc = helm_values_saas["containerSecurityContext"]
        assert container_sc.get("allowPrivilegeEscalation") is False, \
            "allowPrivilegeEscalation must be False"

    def test_saas_container_read_only_filesystem(self, helm_values_saas):
        container_sc = helm_values_saas["containerSecurityContext"]
        assert container_sc.get("readOnlyRootFilesystem") is True, \
            "readOnlyRootFilesystem must be True"

    def test_saas_container_drops_all_capabilities(self, helm_values_saas):
        container_sc = helm_values_saas["containerSecurityContext"]
        caps = container_sc.get("capabilities", {})
        assert "ALL" in caps.get("drop", []), "Container must drop ALL capabilities"

    def test_saas_seccomp_profile_set(self, helm_values_saas):
        pod_sc = helm_values_saas["podSecurityContext"]
        seccomp = pod_sc.get("seccompProfile", {})
        assert seccomp.get("type") in ("RuntimeDefault", "Localhost"), \
            "seccompProfile must be set to RuntimeDefault or Localhost"

    def test_saas_monitoring_enabled(self, helm_values_saas):
        assert helm_values_saas["monitoring"]["enabled"] is True, \
            "Prometheus monitoring must be enabled in SaaS mode"

    def test_saas_service_monitor_enabled(self, helm_values_saas):
        assert helm_values_saas["monitoring"]["serviceMonitor"]["enabled"] is True, \
            "ServiceMonitor must be enabled for Prometheus scraping"


class TestHelmSelfHostedValues:
    """Validate Helm values for customer self-hosted deployment mode."""

    def test_self_hosted_mode_set(self, helm_values_self_hosted):
        assert helm_values_self_hosted["global"]["deploymentMode"] == "self-hosted"

    def test_self_hosted_external_elasticsearch(self, helm_values_self_hosted):
        es = helm_values_self_hosted["elasticsearch"]
        assert es["enabled"] is False, \
            "In self-hosted mode, internal Elasticsearch must be disabled"
        assert "externalUrl" in es, \
            "Self-hosted mode must specify externalUrl for customer Elasticsearch"

    def test_self_hosted_external_redis(self, helm_values_self_hosted):
        redis = helm_values_self_hosted["redis"]
        assert redis["enabled"] is False, \
            "In self-hosted mode, internal Redis must be disabled"

    def test_self_hosted_security_non_root(self, helm_values_self_hosted):
        pod_sc = helm_values_self_hosted["podSecurityContext"]
        assert pod_sc.get("runAsNonRoot") is True, \
            "Self-hosted must also run as non-root (ARO compatibility)"

    def test_self_hosted_no_privilege_escalation(self, helm_values_self_hosted):
        container_sc = helm_values_self_hosted["containerSecurityContext"]
        assert container_sc.get("allowPrivilegeEscalation") is False

    def test_self_hosted_drops_capabilities(self, helm_values_self_hosted):
        container_sc = helm_values_self_hosted["containerSecurityContext"]
        assert "ALL" in container_sc.get("capabilities", {}).get("drop", [])

    def test_self_hosted_minimum_replicas(self, helm_values_self_hosted):
        assert helm_values_self_hosted["replicaCount"] >= 2, \
            "Self-hosted mode should deploy at least 2 replicas"
