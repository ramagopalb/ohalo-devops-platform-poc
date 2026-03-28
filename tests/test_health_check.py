"""
Tests for the health check utility module.
Covers health aggregation, config validation, and helper functions.
"""
import pytest
import sys
import os
from unittest.mock import patch, MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from scripts.health_check import (
    aggregate_health,
    format_health_report,
    parse_endpoint,
    get_env_config,
    validate_config,
    is_valid_endpoint,
)


# ─── aggregate_health ─────────────────────────────────────────────────────────

class TestAggregateHealth:
    def test_all_healthy(self):
        checks = [
            {"service": "elasticsearch", "healthy": True, "status": "green"},
            {"service": "redis", "healthy": True, "status": "healthy"},
        ]
        result = aggregate_health(checks)
        assert result["overall"] == "healthy"
        assert result["healthy"] is True

    def test_one_unhealthy(self):
        checks = [
            {"service": "elasticsearch", "healthy": True, "status": "green"},
            {"service": "redis", "healthy": False, "status": "unreachable"},
        ]
        result = aggregate_health(checks)
        assert result["overall"] == "degraded"
        assert result["healthy"] is False

    def test_unhealthy_services_listed(self):
        checks = [
            {"service": "redis", "healthy": False, "status": "unreachable"},
        ]
        result = aggregate_health(checks)
        assert "redis" in result["unhealthy_services"]

    def test_timestamp_present(self):
        result = aggregate_health([])
        assert "timestamp" in result

    def test_empty_checks_healthy(self):
        result = aggregate_health([])
        assert result["healthy"] is True

    def test_checks_field_in_result(self):
        checks = [{"service": "es", "healthy": True}]
        result = aggregate_health(checks)
        assert result["checks"] == checks


# ─── format_health_report ─────────────────────────────────────────────────────

class TestFormatHealthReport:
    def test_healthy_report_contains_ok(self):
        result = {
            "timestamp": "2025-01-01T00:00:00+00:00",
            "overall": "healthy",
            "checks": [{"service": "es", "healthy": True, "status": "green"}],
            "unhealthy_services": [],
        }
        report = format_health_report(result)
        assert "OK" in report

    def test_unhealthy_report_contains_fail(self):
        result = {
            "timestamp": "2025-01-01T00:00:00+00:00",
            "overall": "degraded",
            "checks": [{"service": "redis", "healthy": False, "status": "unreachable"}],
            "unhealthy_services": ["redis"],
        }
        report = format_health_report(result)
        assert "FAIL" in report

    def test_unhealthy_services_in_report(self):
        result = {
            "timestamp": "2025-01-01",
            "overall": "degraded",
            "checks": [],
            "unhealthy_services": ["postgres"],
        }
        report = format_health_report(result)
        assert "postgres" in report

    def test_overall_status_in_report(self):
        result = {
            "timestamp": "2025-01-01",
            "overall": "healthy",
            "checks": [],
            "unhealthy_services": [],
        }
        report = format_health_report(result)
        assert "HEALTHY" in report.upper()


# ─── parse_endpoint ───────────────────────────────────────────────────────────

class TestParseEndpoint:
    def test_host_port_tuple(self):
        host, port = parse_endpoint("localhost:9200")
        assert host == "localhost"
        assert port == 9200

    def test_no_port_returns_zero(self):
        host, port = parse_endpoint("elasticsearch")
        assert host == "elasticsearch"
        assert port == 0

    def test_ip_with_port(self):
        host, port = parse_endpoint("10.0.0.1:6379")
        assert host == "10.0.0.1"
        assert port == 6379


# ─── get_env_config ───────────────────────────────────────────────────────────

class TestGetEnvConfig:
    def test_default_es_host(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ES_HOST", None)
            config = get_env_config()
            assert config["elasticsearch_host"] == "localhost"

    def test_override_es_host(self):
        with patch.dict(os.environ, {"ES_HOST": "elastic.cluster:9200"}):
            config = get_env_config()
            assert config["elasticsearch_host"] == "elastic.cluster:9200"

    def test_default_es_port(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("ES_PORT", None)
            config = get_env_config()
            assert config["elasticsearch_port"] == 9200

    def test_default_redis_port(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("REDIS_PORT", None)
            config = get_env_config()
            assert config["redis_port"] == 6379

    def test_config_has_all_keys(self):
        config = get_env_config()
        for key in ["elasticsearch_host", "elasticsearch_port", "redis_host", "redis_port",
                    "postgres_host", "postgres_port", "k8s_api"]:
            assert key in config


# ─── validate_config ──────────────────────────────────────────────────────────

class TestValidateConfig:
    def test_valid_config(self):
        config = {
            "elasticsearch_host": "localhost",
            "elasticsearch_port": 9200,
            "redis_host": "localhost",
            "redis_port": 6379,
            "postgres_host": "localhost",
            "postgres_port": 5432,
        }
        assert validate_config(config) == []

    def test_missing_host_error(self):
        config = {
            "elasticsearch_host": "",
            "redis_host": "localhost",
            "postgres_host": "localhost",
        }
        errors = validate_config(config)
        assert any("elasticsearch_host" in e for e in errors)

    def test_invalid_port_error(self):
        config = {
            "elasticsearch_host": "localhost",
            "elasticsearch_port": 99999,
            "redis_host": "localhost",
            "postgres_host": "localhost",
        }
        errors = validate_config(config)
        assert any("elasticsearch_port" in e for e in errors)


# ─── is_valid_endpoint ────────────────────────────────────────────────────────

class TestIsValidEndpoint:
    def test_valid(self):
        assert is_valid_endpoint("localhost", 9200) is True

    def test_empty_host(self):
        assert is_valid_endpoint("", 9200) is False

    def test_port_zero(self):
        assert is_valid_endpoint("localhost", 0) is False

    def test_port_too_high(self):
        assert is_valid_endpoint("localhost", 70000) is False

    def test_port_one_valid(self):
        assert is_valid_endpoint("localhost", 1) is True

    def test_port_65535_valid(self):
        assert is_valid_endpoint("localhost", 65535) is True
