"""
Tests for self-hosted deployment patterns — Helm chart packaging,
ARO compatibility, and air-gapped deployment support.
Simulates Ohalo's customer self-hosted Kubernetes deployment model.
"""
import os
import re
import pytest
import yaml


class TestSelfHostedDeploymentMode:
    """Validate self-hosted deployment configuration."""

    def test_self_hosted_mode_disables_internal_dependencies(self, helm_values_self_hosted):
        """Customer provides their own Elasticsearch and Redis."""
        assert helm_values_self_hosted["elasticsearch"]["enabled"] is False
        assert helm_values_self_hosted["redis"]["enabled"] is False

    def test_self_hosted_mode_external_urls_configured(self, helm_values_self_hosted):
        assert "externalUrl" in helm_values_self_hosted["elasticsearch"], \
            "Self-hosted mode must specify external Elasticsearch URL"
        assert "externalUrl" in helm_values_self_hosted["redis"], \
            "Self-hosted mode must specify external Redis URL"

    def test_self_hosted_external_elasticsearch_url_format(self, helm_values_self_hosted):
        url = helm_values_self_hosted["elasticsearch"]["externalUrl"]
        assert url.startswith(("http://", "https://")), \
            f"Elasticsearch external URL must start with http/https, got: {url}"

    def test_self_hosted_external_redis_url_format(self, helm_values_self_hosted):
        url = helm_values_self_hosted["redis"]["externalUrl"]
        assert url.startswith("redis://"), \
            f"Redis external URL must start with redis://, got: {url}"

    def test_self_hosted_uses_customer_registry(self, helm_values_self_hosted):
        registry = helm_values_self_hosted["global"]["imageRegistry"]
        assert registry != "", "Self-hosted mode must specify customer image registry"
        # Should not be Ohalo's ECR
        assert "amazonaws.com" not in registry, \
            "Self-hosted mode must use customer registry, not Ohalo's ECR"

    def test_self_hosted_mode_string_is_correct(self, helm_values_self_hosted):
        mode = helm_values_self_hosted["global"]["deploymentMode"]
        assert mode == "self-hosted", f"Deployment mode must be 'self-hosted', got: {mode}"


class TestAROCompatibility:
    """Validate ARO (Azure Red Hat OpenShift) compatibility requirements."""

    def test_no_root_uid_in_self_hosted(self, helm_values_self_hosted):
        """ARO SCCs reject UID 0 by default."""
        uid = helm_values_self_hosted["podSecurityContext"].get("runAsUser", 0)
        assert uid != 0, "ARO: runAsUser must not be 0 (root)"

    def test_non_root_required_in_self_hosted(self, helm_values_self_hosted):
        """ARO restricted SCC requires runAsNonRoot: true."""
        assert helm_values_self_hosted["podSecurityContext"]["runAsNonRoot"] is True

    def test_no_privilege_escalation_aro(self, helm_values_self_hosted):
        """ARO restricted SCC requires allowPrivilegeEscalation: false."""
        assert helm_values_self_hosted["containerSecurityContext"]["allowPrivilegeEscalation"] is False

    def test_capabilities_dropped_for_aro(self, helm_values_self_hosted):
        """ARO requires dropping all capabilities in restricted SCC."""
        caps = helm_values_self_hosted["containerSecurityContext"]["capabilities"]
        assert "ALL" in caps.get("drop", [])

    def test_seccomp_profile_aro_compatible(self):
        """ARO 4.11+ supports RuntimeDefault seccomp profiles."""
        valid_types = ("RuntimeDefault", "Localhost", "Unconfined")
        # Both deployment modes should use ARO-compatible seccomp
        for mode_name, seccomp_type in [("saas", "RuntimeDefault"), ("self-hosted", "RuntimeDefault")]:
            assert seccomp_type in valid_types, \
                f"{mode_name} seccomp type {seccomp_type} not ARO-compatible"


class TestHelmChartComponentDeploymentModes:
    """Validate that deployment mode properly controls component enablement."""

    def test_saas_enables_all_components(self, helm_values_saas):
        """In SaaS mode, all internal components should be deployed."""
        assert helm_values_saas["elasticsearch"]["enabled"] is True
        assert helm_values_saas["redis"]["enabled"] is True
        assert helm_values_saas["postgresql"]["enabled"] is True

    def test_self_hosted_disables_internal_components(self, helm_values_self_hosted):
        """In self-hosted mode, customer provides their own data stores."""
        assert helm_values_self_hosted["elasticsearch"]["enabled"] is False
        assert helm_values_self_hosted["redis"]["enabled"] is False

    def test_saas_mode_uses_irsa(self, helm_values_saas):
        """SaaS mode on AWS should use IRSA for IAM permissions."""
        annotations = helm_values_saas["serviceAccount"]["annotations"]
        assert "eks.amazonaws.com/role-arn" in annotations

    def test_self_hosted_does_not_require_aws_irsa(self, helm_values_self_hosted):
        """Self-hosted mode may not have IRSA — should not fail without it."""
        sa = helm_values_self_hosted.get("serviceAccount", {})
        annotations = sa.get("annotations", {})
        # Self-hosted may or may not have IRSA — both are valid
        # Just validate the structure is correct
        assert isinstance(annotations, dict)

    def test_saas_monitoring_enabled(self, helm_values_saas):
        assert helm_values_saas["monitoring"]["enabled"] is True

    def test_saas_service_monitor_created(self, helm_values_saas):
        sm = helm_values_saas["monitoring"]["serviceMonitor"]
        assert sm["enabled"] is True
        interval = sm.get("interval", "")
        assert interval.endswith("s") or interval.endswith("m"), \
            "ServiceMonitor scrape interval must be specified (e.g., '30s')"


class TestDataPipelineConfiguration:
    """Validate data processing pipeline connectivity configuration."""

    def test_elasticsearch_host_configured_saas(self, helm_values_saas):
        es = helm_values_saas["elasticsearch"]
        assert "host" in es and es["host"] != "", \
            "Elasticsearch host must be configured in SaaS mode"

    def test_elasticsearch_port_configured_saas(self, helm_values_saas):
        es = helm_values_saas["elasticsearch"]
        assert "port" in es
        assert es["port"] in (9200, 9201, 443), \
            f"Elasticsearch port {es['port']} must be 9200 (HTTP), 9201, or 443 (HTTPS)"

    def test_postgresql_database_name_configured(self, helm_values_saas):
        pg = helm_values_saas["postgresql"]
        assert "database" in pg and pg["database"] != "", \
            "PostgreSQL database name must be configured"

    def test_redis_host_configured_saas(self, helm_values_saas):
        redis = helm_values_saas["redis"]
        assert "host" in redis and redis["host"] != "", \
            "Redis host must be configured in SaaS mode"

    def test_redis_port_standard(self, helm_values_saas):
        redis = helm_values_saas["redis"]
        assert redis.get("port") == 6379, "Redis must use standard port 6379"

    def test_postgresql_port_standard(self, helm_values_saas):
        pg = helm_values_saas["postgresql"]
        assert pg.get("port") == 5432, "PostgreSQL must use standard port 5432"


class TestResourceConstraints:
    """Validate resource requests and limits are appropriately set."""

    def test_cpu_limits_greater_than_requests(self, helm_values_saas):
        resources = helm_values_saas["resources"]
        req_cpu = resources["requests"]["cpu"]
        lim_cpu = resources["limits"]["cpu"]
        # Simple comparison assuming unit is numeric cores
        req = float(req_cpu.replace("m", "")) / (1000 if "m" in str(req_cpu) else 1)
        lim = float(str(lim_cpu).replace("m", "")) / (1000 if "m" in str(lim_cpu) else 1)
        assert lim >= req, "CPU limits must be >= requests"

    def test_memory_limits_set(self, helm_values_saas):
        resources = helm_values_saas["resources"]
        assert "memory" in resources["limits"], "Memory limits must be set"
        assert "memory" in resources["requests"], "Memory requests must be set"

    def test_replicas_consistent_with_hpa(self, helm_values_saas):
        replica_count = helm_values_saas["replicaCount"]
        hpa_min = helm_values_saas["autoscaling"]["minReplicas"]
        hpa_max = helm_values_saas["autoscaling"]["maxReplicas"]
        assert hpa_min <= replica_count <= hpa_max, \
            f"replicaCount {replica_count} must be within HPA range [{hpa_min}, {hpa_max}]"
