"""
Kubernetes utility functions for Ohalo DevOps Platform POC.
Generates and validates Kubernetes manifests for data governance workloads.
"""
from __future__ import annotations
from typing import Optional, Any
import re


VALID_DNS_LABEL_RE = re.compile(r'^[a-z0-9]([a-z0-9\-]{0,61}[a-z0-9])?$')


def is_valid_k8s_name(name: str) -> bool:
    """Check if a string is a valid Kubernetes resource name (DNS subdomain)."""
    if not name or len(name) > 253:
        return False
    parts = name.split(".")
    return all(VALID_DNS_LABEL_RE.match(p) for p in parts)


def is_valid_namespace(ns: str) -> bool:
    """Check if a string is a valid Kubernetes namespace name."""
    if not ns or len(ns) > 63:
        return False
    return bool(VALID_DNS_LABEL_RE.match(ns))


def build_namespace_manifest(name: str, labels: Optional[dict] = None) -> dict:
    """Build a Kubernetes Namespace manifest."""
    if not is_valid_namespace(name):
        raise ValueError(f"Invalid namespace name: {name!r}")
    manifest: dict[str, Any] = {
        "apiVersion": "v1",
        "kind": "Namespace",
        "metadata": {"name": name},
    }
    if labels:
        manifest["metadata"]["labels"] = labels
    return manifest


def build_deployment_manifest(
    name: str,
    namespace: str,
    image: str,
    replicas: int = 2,
    cpu_request: str = "100m",
    cpu_limit: str = "500m",
    memory_request: str = "128Mi",
    memory_limit: str = "512Mi",
    env_vars: Optional[dict] = None,
    labels: Optional[dict] = None,
    port: int = 8080,
) -> dict:
    """Build a Kubernetes Deployment manifest."""
    if not is_valid_k8s_name(name):
        raise ValueError(f"Invalid deployment name: {name!r}")
    if replicas < 0:
        raise ValueError("replicas must be >= 0")

    base_labels = labels or {"app": name}
    container: dict[str, Any] = {
        "name": name,
        "image": image,
        "ports": [{"containerPort": port}],
        "resources": {
            "requests": {"cpu": cpu_request, "memory": memory_request},
            "limits": {"cpu": cpu_limit, "memory": memory_limit},
        },
    }
    if env_vars:
        container["env"] = [{"name": k, "value": str(v)} for k, v in env_vars.items()]

    return {
        "apiVersion": "apps/v1",
        "kind": "Deployment",
        "metadata": {"name": name, "namespace": namespace, "labels": base_labels},
        "spec": {
            "replicas": replicas,
            "selector": {"matchLabels": base_labels},
            "template": {
                "metadata": {"labels": base_labels},
                "spec": {"containers": [container]},
            },
        },
    }


def build_hpa_manifest(
    name: str,
    namespace: str,
    target_deployment: str,
    min_replicas: int = 2,
    max_replicas: int = 10,
    cpu_target_percent: int = 70,
) -> dict:
    """Build a Kubernetes HorizontalPodAutoscaler manifest."""
    if min_replicas < 1:
        raise ValueError("min_replicas must be >= 1")
    if max_replicas < min_replicas:
        raise ValueError("max_replicas must be >= min_replicas")
    if not (1 <= cpu_target_percent <= 100):
        raise ValueError("cpu_target_percent must be between 1 and 100")

    return {
        "apiVersion": "autoscaling/v2",
        "kind": "HorizontalPodAutoscaler",
        "metadata": {"name": name, "namespace": namespace},
        "spec": {
            "scaleTargetRef": {
                "apiVersion": "apps/v1",
                "kind": "Deployment",
                "name": target_deployment,
            },
            "minReplicas": min_replicas,
            "maxReplicas": max_replicas,
            "metrics": [
                {
                    "type": "Resource",
                    "resource": {
                        "name": "cpu",
                        "target": {
                            "type": "Utilization",
                            "averageUtilization": cpu_target_percent,
                        },
                    },
                }
            ],
        },
    }


def build_network_policy(
    name: str,
    namespace: str,
    pod_selector: dict,
    allow_namespaces: Optional[list[str]] = None,
    allow_ports: Optional[list[int]] = None,
) -> dict:
    """Build a Kubernetes NetworkPolicy manifest."""
    ingress_rules: list[dict] = []
    if allow_namespaces:
        ingress_rules.append({
            "from": [
                {"namespaceSelector": {"matchLabels": {"kubernetes.io/metadata.name": ns}}}
                for ns in allow_namespaces
            ]
        })
    if allow_ports:
        ingress_rules.append({
            "ports": [{"port": p, "protocol": "TCP"} for p in allow_ports]
        })

    return {
        "apiVersion": "networking.k8s.io/v1",
        "kind": "NetworkPolicy",
        "metadata": {"name": name, "namespace": namespace},
        "spec": {
            "podSelector": pod_selector,
            "policyTypes": ["Ingress", "Egress"],
            "ingress": ingress_rules,
        },
    }


def build_secret_manifest(
    name: str,
    namespace: str,
    data: dict[str, str],
    secret_type: str = "Opaque",
) -> dict:
    """Build a Kubernetes Secret manifest (values should be base64-encoded)."""
    if not is_valid_k8s_name(name):
        raise ValueError(f"Invalid secret name: {name!r}")
    return {
        "apiVersion": "v1",
        "kind": "Secret",
        "metadata": {"name": name, "namespace": namespace},
        "type": secret_type,
        "data": data,
    }


def build_configmap_manifest(name: str, namespace: str, data: dict[str, str]) -> dict:
    """Build a Kubernetes ConfigMap manifest."""
    if not is_valid_k8s_name(name):
        raise ValueError(f"Invalid configmap name: {name!r}")
    return {
        "apiVersion": "v1",
        "kind": "ConfigMap",
        "metadata": {"name": name, "namespace": namespace},
        "data": data,
    }


def build_service_manifest(
    name: str,
    namespace: str,
    selector: dict,
    port: int,
    target_port: int,
    service_type: str = "ClusterIP",
) -> dict:
    """Build a Kubernetes Service manifest."""
    valid_types = {"ClusterIP", "NodePort", "LoadBalancer", "ExternalName"}
    if service_type not in valid_types:
        raise ValueError(f"Invalid service type: {service_type!r}")
    return {
        "apiVersion": "v1",
        "kind": "Service",
        "metadata": {"name": name, "namespace": namespace},
        "spec": {
            "selector": selector,
            "type": service_type,
            "ports": [{"port": port, "targetPort": target_port, "protocol": "TCP"}],
        },
    }


def calculate_resource_quota(
    cpu_cores: float,
    memory_gb: float,
    pod_count: int,
    namespace: str = "default",
) -> dict:
    """Calculate and build a Kubernetes ResourceQuota manifest."""
    if cpu_cores <= 0:
        raise ValueError("cpu_cores must be > 0")
    if memory_gb <= 0:
        raise ValueError("memory_gb must be > 0")
    if pod_count <= 0:
        raise ValueError("pod_count must be > 0")

    memory_mi = int(memory_gb * 1024)
    return {
        "apiVersion": "v1",
        "kind": "ResourceQuota",
        "metadata": {"name": f"{namespace}-quota", "namespace": namespace},
        "spec": {
            "hard": {
                "requests.cpu": str(cpu_cores),
                "requests.memory": f"{memory_mi}Mi",
                "limits.cpu": str(cpu_cores * 2),
                "limits.memory": f"{memory_mi * 2}Mi",
                "pods": str(pod_count),
            }
        },
    }


def parse_resource_string(resource: str) -> float:
    """Parse a Kubernetes resource string ('500m', '2', '4Gi', '256Mi') to a float (cores or bytes)."""
    resource = resource.strip()
    # CPU: millicores
    if resource.endswith("m"):
        return float(resource[:-1]) / 1000.0
    # Memory
    multipliers = {"Ki": 1024, "Mi": 1024**2, "Gi": 1024**3, "Ti": 1024**4,
                   "K": 1000, "M": 1000**2, "G": 1000**3, "T": 1000**4}
    for suffix, mult in multipliers.items():
        if resource.endswith(suffix):
            return float(resource[: -len(suffix)]) * mult
    return float(resource)


def labels_to_selector(labels: dict) -> str:
    """Convert a labels dict to a Kubernetes label selector string."""
    return ",".join(f"{k}={v}" for k, v in sorted(labels.items()))
