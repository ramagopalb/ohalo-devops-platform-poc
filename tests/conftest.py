"""
Pytest configuration and shared fixtures for Ohalo DevOps Platform POC tests.
"""
import json
import os
import sys
import pytest

# Ensure project root is on path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

# ── Constants ──────────────────────────────────────────────────────────────────
CLUSTER_NAME = "ohalo-platform-test"
NAMESPACE = "data-platform"
AWS_REGION = "eu-west-2"
ES_VERSION = "8.11.1"
K8S_VERSION = "1.29"


# ── Terraform variable fixtures ────────────────────────────────────────────────
@pytest.fixture
def eks_module_vars():
    """Default valid variables for the EKS Terraform module."""
    return {
        "cluster_name": CLUSTER_NAME,
        "kubernetes_version": K8S_VERSION,
        "vpc_id": "vpc-0123456789abcdef0",
        "private_subnet_ids": [
            "subnet-0123456789abcdef0",
            "subnet-0123456789abcdef1",
            "subnet-0123456789abcdef2",
        ],
        "kms_key_arn": "arn:aws:kms:eu-west-2:123456789012:key/00000000-0000-0000-0000-000000000000",
        "enable_public_endpoint": False,
        "on_demand_instance_types": ["m5.xlarge", "m5.2xlarge"],
        "on_demand_desired": 3,
        "on_demand_min": 2,
        "on_demand_max": 10,
        "spot_instance_types": ["m5.xlarge", "m5.2xlarge", "m4.xlarge"],
        "spot_desired": 2,
        "spot_min": 0,
        "spot_max": 20,
        "tags": {
            "Project": "ohalo-devops-platform",
            "Environment": "test",
            "ManagedBy": "terraform",
            "DataClassification": "internal",
            "Compliance": "iso27001",
        },
    }


@pytest.fixture
def elasticsearch_module_vars():
    """Default valid variables for the Elasticsearch Terraform module."""
    return {
        "cluster_name": "ohalo-data-platform",
        "namespace": NAMESPACE,
        "environment": "test",
        "elasticsearch_version": ES_VERSION,
        "master_node_count": 3,
        "data_hot_node_count": 3,
        "data_warm_node_count": 2,
        "master_memory_gb": 4,
        "data_memory_gb": 16,
        "warm_memory_gb": 8,
        "data_hot_storage_gb": 500,
        "data_warm_storage_gb": 2000,
        "storage_class_name": "gp3-elasticsearch",
        "enable_kibana": True,
    }


@pytest.fixture
def helm_values_saas():
    """Helm values for SaaS (Ohalo-managed) deployment mode."""
    return {
        "global": {
            "deploymentMode": "saas",
            "imageRegistry": "123456789012.dkr.ecr.eu-west-2.amazonaws.com",
        },
        "image": {
            "repository": "ohalo-data-processor",
            "tag": "sha-abc1234",
            "pullPolicy": "IfNotPresent",
        },
        "replicaCount": 3,
        "resources": {
            "requests": {"cpu": "1", "memory": "2Gi"},
            "limits": {"cpu": "4", "memory": "8Gi"},
        },
        "elasticsearch": {
            "enabled": True,
            "host": "ohalo-data-platform-es-http.data-platform.svc.cluster.local",
            "port": 9200,
            "tls": {"enabled": True},
        },
        "redis": {
            "enabled": True,
            "host": "redis-master.data-platform.svc.cluster.local",
            "port": 6379,
        },
        "postgresql": {
            "enabled": True,
            "host": "postgresql.data-platform.svc.cluster.local",
            "port": 5432,
            "database": "ohalo_platform",
        },
        "autoscaling": {
            "enabled": True,
            "minReplicas": 3,
            "maxReplicas": 20,
            "targetCPUUtilizationPercentage": 70,
        },
        "serviceAccount": {
            "create": True,
            "annotations": {
                "eks.amazonaws.com/role-arn": "arn:aws:iam::123456789012:role/ohalo-data-processor"
            },
        },
        "podSecurityContext": {
            "runAsNonRoot": True,
            "runAsUser": 1000,
            "fsGroup": 1000,
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "containerSecurityContext": {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        },
        "monitoring": {
            "enabled": True,
            "serviceMonitor": {"enabled": True, "interval": "30s"},
        },
    }


@pytest.fixture
def helm_values_self_hosted():
    """Helm values for customer self-hosted deployment mode."""
    return {
        "global": {
            "deploymentMode": "self-hosted",
            "imageRegistry": "customer-registry.example.com",
        },
        "image": {
            "repository": "ohalo-data-processor",
            "tag": "1.5.0",
            "pullPolicy": "Always",
        },
        "replicaCount": 2,
        "elasticsearch": {
            "enabled": False,  # Customer provides their own
            "externalUrl": "https://customer-es.example.com:9200",
        },
        "redis": {
            "enabled": False,  # Customer provides their own
            "externalUrl": "redis://customer-redis.example.com:6379",
        },
        "podSecurityContext": {
            "runAsNonRoot": True,
            "runAsUser": 1000,
            "fsGroup": 1000,
            "seccompProfile": {"type": "RuntimeDefault"},
        },
        "containerSecurityContext": {
            "allowPrivilegeEscalation": False,
            "readOnlyRootFilesystem": True,
            "capabilities": {"drop": ["ALL"]},
        },
    }


@pytest.fixture
def cicd_workflow_content():
    """Load the CI/CD workflow YAML content."""
    workflow_path = os.path.join(
        os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml"
    )
    with open(workflow_path) as f:
        return f.read()


@pytest.fixture
def prometheus_rules_content():
    """Load the Prometheus rules YAML content."""
    rules_path = os.path.join(
        os.path.dirname(__file__), "..", "monitoring", "prometheus-rules.yaml"
    )
    with open(rules_path) as f:
        return f.read()


@pytest.fixture
def mock_elasticsearch_healthy():
    """Mock Elasticsearch cluster health response — GREEN."""
    return {
        "cluster_name": "ohalo-data-platform",
        "status": "green",
        "timed_out": False,
        "number_of_nodes": 8,
        "number_of_data_nodes": 5,
        "active_primary_shards": 120,
        "active_shards": 240,
        "relocating_shards": 0,
        "initializing_shards": 0,
        "unassigned_shards": 0,
        "pending_tasks": 0,
    }


@pytest.fixture
def mock_elasticsearch_yellow():
    """Mock Elasticsearch cluster health response — YELLOW."""
    return {
        "cluster_name": "ohalo-data-platform",
        "status": "yellow",
        "timed_out": False,
        "number_of_nodes": 7,
        "number_of_data_nodes": 4,
        "active_primary_shards": 120,
        "active_shards": 200,
        "unassigned_shards": 40,
        "pending_tasks": 2,
    }


@pytest.fixture
def mock_elasticsearch_red():
    """Mock Elasticsearch cluster health response — RED."""
    return {
        "cluster_name": "ohalo-data-platform",
        "status": "red",
        "timed_out": False,
        "number_of_nodes": 5,
        "number_of_data_nodes": 2,
        "active_primary_shards": 80,
        "active_shards": 80,
        "unassigned_shards": 40,
        "pending_tasks": 10,
    }


@pytest.fixture
def mock_pods_running():
    """Mock kubectl get pods response — all running."""
    return {
        "items": [
            {
                "metadata": {"name": "ohalo-data-processor-abc123"},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [{"restartCount": 0, "ready": True}],
                },
            },
            {
                "metadata": {"name": "ohalo-data-processor-def456"},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [{"restartCount": 0, "ready": True}],
                },
            },
            {
                "metadata": {"name": "elasticsearch-master-0"},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [{"restartCount": 0, "ready": True}],
                },
            },
        ]
    }


@pytest.fixture
def mock_pods_crash_looping():
    """Mock kubectl get pods response — one pod crash-looping."""
    return {
        "items": [
            {
                "metadata": {"name": "ohalo-data-processor-abc123"},
                "status": {
                    "phase": "Running",
                    "containerStatuses": [{"restartCount": 0, "ready": True}],
                },
            },
            {
                "metadata": {"name": "ohalo-data-processor-crashed"},
                "status": {
                    "phase": "CrashLoopBackOff",
                    "containerStatuses": [{"restartCount": 12, "ready": False}],
                },
            },
        ]
    }
