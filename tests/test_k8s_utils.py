"""
Tests for Kubernetes utilities module.
Covers manifest generation, resource validation, and configuration helpers.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.k8s_utils import (
    is_valid_k8s_name,
    is_valid_namespace,
    build_namespace_manifest,
    build_deployment_manifest,
    build_hpa_manifest,
    build_network_policy,
    build_secret_manifest,
    build_configmap_manifest,
    build_service_manifest,
    calculate_resource_quota,
    parse_resource_string,
    labels_to_selector,
)


# ─── is_valid_k8s_name ────────────────────────────────────────────────────────

class TestIsValidK8sName:
    def test_valid_simple(self):
        assert is_valid_k8s_name("my-service") is True

    def test_valid_with_numbers(self):
        assert is_valid_k8s_name("service-v2") is True

    def test_invalid_uppercase(self):
        assert is_valid_k8s_name("MyService") is False

    def test_invalid_empty(self):
        assert is_valid_k8s_name("") is False

    def test_invalid_starts_with_dash(self):
        assert is_valid_k8s_name("-service") is False

    def test_invalid_too_long(self):
        assert is_valid_k8s_name("a" * 254) is False


# ─── is_valid_namespace ───────────────────────────────────────────────────────

class TestIsValidNamespace:
    def test_valid(self):
        assert is_valid_namespace("ohalo-data") is True

    def test_valid_default(self):
        assert is_valid_namespace("default") is True

    def test_invalid_uppercase(self):
        assert is_valid_namespace("MyNS") is False

    def test_invalid_too_long(self):
        assert is_valid_namespace("a" * 64) is False

    def test_invalid_empty(self):
        assert is_valid_namespace("") is False


# ─── build_namespace_manifest ─────────────────────────────────────────────────

class TestBuildNamespaceManifest:
    def test_api_version(self):
        m = build_namespace_manifest("ohalo")
        assert m["apiVersion"] == "v1"

    def test_kind(self):
        m = build_namespace_manifest("ohalo")
        assert m["kind"] == "Namespace"

    def test_name_set(self):
        m = build_namespace_manifest("ohalo-data")
        assert m["metadata"]["name"] == "ohalo-data"

    def test_labels_included(self):
        m = build_namespace_manifest("ohalo", labels={"team": "platform"})
        assert m["metadata"]["labels"]["team"] == "platform"

    def test_invalid_name_raises(self):
        with pytest.raises(ValueError):
            build_namespace_manifest("My-INVALID-NS")


# ─── build_deployment_manifest ────────────────────────────────────────────────

class TestBuildDeploymentManifest:
    def test_kind_deployment(self):
        m = build_deployment_manifest("worker", "ohalo", "worker:v1.0")
        assert m["kind"] == "Deployment"

    def test_replicas_set(self):
        m = build_deployment_manifest("worker", "ohalo", "worker:v1.0", replicas=3)
        assert m["spec"]["replicas"] == 3

    def test_image_set(self):
        m = build_deployment_manifest("worker", "ohalo", "worker:v1.0")
        containers = m["spec"]["template"]["spec"]["containers"]
        assert containers[0]["image"] == "worker:v1.0"

    def test_env_vars_set(self):
        m = build_deployment_manifest("worker", "ohalo", "worker:v1.0",
                                      env_vars={"ES_HOST": "elastic:9200"})
        env = m["spec"]["template"]["spec"]["containers"][0]["env"]
        assert any(e["name"] == "ES_HOST" for e in env)

    def test_resource_limits_present(self):
        m = build_deployment_manifest("worker", "ohalo", "worker:v1.0")
        resources = m["spec"]["template"]["spec"]["containers"][0]["resources"]
        assert "limits" in resources
        assert "requests" in resources

    def test_invalid_replicas_raises(self):
        with pytest.raises(ValueError):
            build_deployment_manifest("worker", "ohalo", "worker:v1.0", replicas=-1)

    def test_namespace_set(self):
        m = build_deployment_manifest("worker", "ohalo-ns", "worker:v1.0")
        assert m["metadata"]["namespace"] == "ohalo-ns"


# ─── build_hpa_manifest ───────────────────────────────────────────────────────

class TestBuildHpaManifest:
    def test_kind_hpa(self):
        m = build_hpa_manifest("worker-hpa", "ohalo", "worker", 2, 10, 70)
        assert m["kind"] == "HorizontalPodAutoscaler"

    def test_min_replicas(self):
        m = build_hpa_manifest("worker-hpa", "ohalo", "worker", 3, 10, 70)
        assert m["spec"]["minReplicas"] == 3

    def test_max_replicas(self):
        m = build_hpa_manifest("worker-hpa", "ohalo", "worker", 2, 15, 70)
        assert m["spec"]["maxReplicas"] == 15

    def test_cpu_target(self):
        m = build_hpa_manifest("worker-hpa", "ohalo", "worker", 2, 10, 80)
        metrics = m["spec"]["metrics"][0]
        assert metrics["resource"]["target"]["averageUtilization"] == 80

    def test_invalid_min_replicas_raises(self):
        with pytest.raises(ValueError):
            build_hpa_manifest("hpa", "ns", "deploy", 0, 10, 70)

    def test_max_less_than_min_raises(self):
        with pytest.raises(ValueError):
            build_hpa_manifest("hpa", "ns", "deploy", 5, 3, 70)

    def test_invalid_cpu_target_raises(self):
        with pytest.raises(ValueError):
            build_hpa_manifest("hpa", "ns", "deploy", 2, 10, 110)


# ─── build_secret_manifest ────────────────────────────────────────────────────

class TestBuildSecretManifest:
    def test_kind_secret(self):
        m = build_secret_manifest("db-creds", "ohalo", {"password": "abc123"})
        assert m["kind"] == "Secret"

    def test_data_included(self):
        m = build_secret_manifest("db-creds", "ohalo", {"key": "val"})
        assert m["data"]["key"] == "val"

    def test_default_type_opaque(self):
        m = build_secret_manifest("s", "ns", {})
        assert m["type"] == "Opaque"

    def test_invalid_name_raises(self):
        with pytest.raises(ValueError):
            build_secret_manifest("My Invalid Secret", "ns", {})


# ─── build_service_manifest ───────────────────────────────────────────────────

class TestBuildServiceManifest:
    def test_kind_service(self):
        m = build_service_manifest("es-svc", "ohalo", {"app": "es"}, 9200, 9200)
        assert m["kind"] == "Service"

    def test_port_configured(self):
        m = build_service_manifest("redis-svc", "ohalo", {"app": "redis"}, 6379, 6379)
        assert m["spec"]["ports"][0]["port"] == 6379

    def test_service_type(self):
        m = build_service_manifest("svc", "ns", {}, 80, 80, service_type="LoadBalancer")
        assert m["spec"]["type"] == "LoadBalancer"

    def test_invalid_service_type_raises(self):
        with pytest.raises(ValueError):
            build_service_manifest("svc", "ns", {}, 80, 80, service_type="Invalid")


# ─── calculate_resource_quota ─────────────────────────────────────────────────

class TestCalculateResourceQuota:
    def test_kind_resource_quota(self):
        m = calculate_resource_quota(4, 8, 50, "ohalo")
        assert m["kind"] == "ResourceQuota"

    def test_pod_limit(self):
        m = calculate_resource_quota(4, 8, 50, "ohalo")
        assert m["spec"]["hard"]["pods"] == "50"

    def test_invalid_cpu_raises(self):
        with pytest.raises(ValueError):
            calculate_resource_quota(0, 8, 50)

    def test_invalid_memory_raises(self):
        with pytest.raises(ValueError):
            calculate_resource_quota(4, 0, 50)

    def test_invalid_pod_count_raises(self):
        with pytest.raises(ValueError):
            calculate_resource_quota(4, 8, 0)


# ─── parse_resource_string ────────────────────────────────────────────────────

class TestParseResourceString:
    def test_millicores(self):
        assert parse_resource_string("500m") == pytest.approx(0.5)

    def test_full_cores(self):
        assert parse_resource_string("2") == 2.0

    def test_gibibytes(self):
        assert parse_resource_string("4Gi") == 4 * 1024 ** 3

    def test_mebibytes(self):
        assert parse_resource_string("256Mi") == 256 * 1024 ** 2


# ─── labels_to_selector ───────────────────────────────────────────────────────

class TestLabelsToSelector:
    def test_single_label(self):
        assert labels_to_selector({"app": "es"}) == "app=es"

    def test_multiple_labels_sorted(self):
        result = labels_to_selector({"env": "prod", "app": "es"})
        assert result == "app=es,env=prod"

    def test_empty_labels(self):
        assert labels_to_selector({}) == ""
