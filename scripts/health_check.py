#!/usr/bin/env python3
"""
Health check utility for Ohalo DevOps Platform POC.
Checks Elasticsearch, Redis, PostgreSQL, and Kubernetes cluster health.
"""
import os
import json
import sys
import urllib.request
import urllib.error
from datetime import datetime, timezone
from typing import Optional


def check_elasticsearch(host: str, port: int = 9200, timeout: int = 5) -> dict:
    """Check Elasticsearch cluster health via REST API."""
    url = f"http://{host}:{port}/_cluster/health"
    try:
        req = urllib.request.Request(url)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode())
            return {
                "service": "elasticsearch",
                "status": data.get("status", "unknown"),
                "healthy": data.get("status") in ("green", "yellow"),
                "details": {
                    "cluster_name": data.get("cluster_name"),
                    "number_of_nodes": data.get("number_of_nodes"),
                    "active_shards": data.get("active_shards"),
                    "active_primary_shards": data.get("active_primary_shards"),
                    "unassigned_shards": data.get("unassigned_shards", 0),
                }
            }
    except Exception as e:
        return {
            "service": "elasticsearch",
            "status": "unreachable",
            "healthy": False,
            "error": str(e),
        }


def check_redis(host: str, port: int = 6379, timeout: int = 5) -> dict:
    """Check Redis connectivity via PING command."""
    import socket
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.sendall(b"PING\r\n")
        response = sock.recv(128).decode().strip()
        sock.close()
        healthy = response == "+PONG"
        return {
            "service": "redis",
            "status": "healthy" if healthy else "degraded",
            "healthy": healthy,
            "response": response,
        }
    except Exception as e:
        return {
            "service": "redis",
            "status": "unreachable",
            "healthy": False,
            "error": str(e),
        }


def check_postgres(host: str, port: int = 5432, timeout: int = 5) -> dict:
    """Check PostgreSQL connectivity."""
    import socket
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        sock.close()
        return {
            "service": "postgresql",
            "status": "healthy",
            "healthy": True,
        }
    except Exception as e:
        return {
            "service": "postgresql",
            "status": "unreachable",
            "healthy": False,
            "error": str(e),
        }


def check_kubernetes_api(api_server: str, token: Optional[str] = None, timeout: int = 5) -> dict:
    """Check Kubernetes API server health endpoint."""
    url = f"{api_server}/healthz"
    try:
        req = urllib.request.Request(url)
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode().strip()
            healthy = body == "ok"
            return {
                "service": "kubernetes_api",
                "status": "healthy" if healthy else "degraded",
                "healthy": healthy,
                "response": body,
            }
    except Exception as e:
        return {
            "service": "kubernetes_api",
            "status": "unreachable",
            "healthy": False,
            "error": str(e),
        }


def aggregate_health(checks: list[dict]) -> dict:
    """Aggregate multiple health check results into a single summary."""
    all_healthy = all(c.get("healthy", False) for c in checks)
    unhealthy = [c["service"] for c in checks if not c.get("healthy", False)]
    return {
        "overall": "healthy" if all_healthy else "degraded",
        "healthy": all_healthy,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "unhealthy_services": unhealthy,
    }


def format_health_report(result: dict) -> str:
    """Format the health report as a human-readable string."""
    lines = [
        f"Health Report — {result['timestamp']}",
        f"Overall Status: {result['overall'].upper()}",
        "",
    ]
    for check in result.get("checks", []):
        icon = "OK" if check.get("healthy") else "FAIL"
        lines.append(f"  [{icon}] {check['service']}: {check['status']}")
    if result.get("unhealthy_services"):
        lines.append(f"\nUnhealthy: {', '.join(result['unhealthy_services'])}")
    return "\n".join(lines)


def parse_endpoint(endpoint_str: str) -> tuple[str, int]:
    """Parse 'host:port' string into (host, port) tuple."""
    if ":" in endpoint_str:
        parts = endpoint_str.rsplit(":", 1)
        return parts[0], int(parts[1])
    return endpoint_str, 0


def get_env_config() -> dict:
    """Load service endpoints from environment variables."""
    return {
        "elasticsearch_host": os.environ.get("ES_HOST", "localhost"),
        "elasticsearch_port": int(os.environ.get("ES_PORT", "9200")),
        "redis_host": os.environ.get("REDIS_HOST", "localhost"),
        "redis_port": int(os.environ.get("REDIS_PORT", "6379")),
        "postgres_host": os.environ.get("POSTGRES_HOST", "localhost"),
        "postgres_port": int(os.environ.get("POSTGRES_PORT", "5432")),
        "k8s_api": os.environ.get("K8S_API", "https://localhost:6443"),
    }


def validate_config(config: dict) -> list[str]:
    """Validate configuration dict. Returns list of error messages."""
    errors = []
    required_keys = ["elasticsearch_host", "redis_host", "postgres_host"]
    for key in required_keys:
        if not config.get(key):
            errors.append(f"Missing required config: {key}")
    port_keys = ["elasticsearch_port", "redis_port", "postgres_port"]
    for key in port_keys:
        val = config.get(key)
        if val is not None and not (0 < val <= 65535):
            errors.append(f"Invalid port for {key}: {val}")
    return errors


def is_valid_endpoint(host: str, port: int) -> bool:
    """Check if host and port values are valid for a service endpoint."""
    if not host or not isinstance(host, str):
        return False
    if not isinstance(port, int) or not (1 <= port <= 65535):
        return False
    return True


if __name__ == "__main__":
    config = get_env_config()
    errors = validate_config(config)
    if errors:
        print("Configuration errors:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    checks = [
        check_elasticsearch(config["elasticsearch_host"], config["elasticsearch_port"]),
        check_redis(config["redis_host"], config["redis_port"]),
        check_postgres(config["postgres_host"], config["postgres_port"]),
    ]
    result = aggregate_health(checks)
    print(format_health_report(result))
    sys.exit(0 if result["healthy"] else 1)
