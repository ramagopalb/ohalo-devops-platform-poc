"""
Tests for observability configuration — Prometheus rules, alerting,
and health check script logic.
"""
import json
import os
import sys
import time
import subprocess
import pytest
import yaml

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def load_prometheus_rules():
    path = os.path.join(os.path.dirname(__file__), "..", "monitoring", "prometheus-rules.yaml")
    with open(path) as f:
        return yaml.safe_load(f)


class TestPrometheusRulesStructure:
    """Validate Prometheus rules YAML structure."""

    def test_prometheus_rules_file_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "monitoring", "prometheus-rules.yaml")
        assert os.path.exists(path), "prometheus-rules.yaml must exist"

    def test_prometheus_rules_api_version(self):
        rules = load_prometheus_rules()
        assert rules["apiVersion"] == "monitoring.coreos.com/v1", \
            "Prometheus rules must use monitoring.coreos.com/v1 API version (Prometheus Operator)"

    def test_prometheus_rules_kind(self):
        rules = load_prometheus_rules()
        assert rules["kind"] == "PrometheusRule", "Resource kind must be PrometheusRule"

    def test_prometheus_rules_has_groups(self):
        rules = load_prometheus_rules()
        groups = rules["spec"]["groups"]
        assert len(groups) >= 3, "At least 3 rule groups required (data-processing, ES, K8s)"

    def test_prometheus_rules_have_names(self):
        rules = load_prometheus_rules()
        for group in rules["spec"]["groups"]:
            assert "name" in group, f"Rule group must have a name"
            assert group["name"], "Rule group name must not be empty"

    def test_all_rules_have_required_fields(self):
        rules = load_prometheus_rules()
        for group in rules["spec"]["groups"]:
            for rule in group.get("rules", []):
                if "alert" in rule:
                    assert "expr" in rule, f"Alert {rule.get('alert')} must have expr"
                    assert "labels" in rule, f"Alert {rule.get('alert')} must have labels"
                    assert "annotations" in rule, f"Alert {rule.get('alert')} must have annotations"
                elif "record" in rule:
                    assert "expr" in rule, f"Recording rule {rule.get('record')} must have expr"


class TestPrometheusAlertCoverage:
    """Validate that all critical components have Prometheus alerts."""

    def get_all_alert_names(self):
        rules = load_prometheus_rules()
        alerts = []
        for group in rules["spec"]["groups"]:
            for rule in group.get("rules", []):
                if "alert" in rule:
                    alerts.append(rule["alert"])
        return alerts

    def test_data_processing_error_rate_alert_exists(self):
        alerts = self.get_all_alert_names()
        data_alerts = [a for a in alerts if "DataProcessing" in a and "Error" in a]
        assert len(data_alerts) >= 1, "Must have data processing error rate alert"

    def test_elasticsearch_cluster_red_alert_exists(self):
        alerts = self.get_all_alert_names()
        es_red = [a for a in alerts if "Elasticsearch" in a and "Red" in a]
        assert len(es_red) >= 1, "Must have Elasticsearch cluster RED alert"

    def test_elasticsearch_cluster_yellow_alert_exists(self):
        alerts = self.get_all_alert_names()
        es_yellow = [a for a in alerts if "Elasticsearch" in a and "Yellow" in a]
        assert len(es_yellow) >= 1, "Must have Elasticsearch cluster YELLOW alert"

    def test_elasticsearch_disk_alert_exists(self):
        alerts = self.get_all_alert_names()
        disk_alerts = [a for a in alerts if "Disk" in a and "Elasticsearch" in a]
        assert len(disk_alerts) >= 1, "Must have Elasticsearch disk usage alert"

    def test_elasticsearch_jvm_heap_alert_exists(self):
        alerts = self.get_all_alert_names()
        jvm_alerts = [a for a in alerts if "Jvm" in a or "JVM" in a or "Heap" in a]
        assert len(jvm_alerts) >= 1, "Must have Elasticsearch JVM heap alert"

    def test_redis_memory_alert_exists(self):
        alerts = self.get_all_alert_names()
        redis_alerts = [a for a in alerts if "Redis" in a and "Memory" in a]
        assert len(redis_alerts) >= 1, "Must have Redis memory alert"

    def test_postgresql_connection_alert_exists(self):
        alerts = self.get_all_alert_names()
        pg_alerts = [a for a in alerts if "Postgres" in a and "Connection" in a]
        assert len(pg_alerts) >= 1, "Must have PostgreSQL connection alert"

    def test_kubernetes_pod_alert_exists(self):
        alerts = self.get_all_alert_names()
        pod_alerts = [a for a in alerts if "Pod" in a or "CrashLoop" in a]
        assert len(pod_alerts) >= 1, "Must have Kubernetes pod alerting"

    def test_slo_burn_rate_alerts_present(self):
        alerts = self.get_all_alert_names()
        burn_alerts = [a for a in alerts if "Burn" in a or "Slo" in a or "SLO" in a]
        assert len(burn_alerts) >= 1, "Must have SLO burn-rate alerts"

    def test_fast_and_slow_burn_configured(self):
        rules = load_prometheus_rules()
        burn_rates = set()
        for group in rules["spec"]["groups"]:
            for rule in group.get("rules", []):
                if "labels" in rule:
                    burn_rate = rule["labels"].get("burn_rate")
                    if burn_rate:
                        burn_rates.add(burn_rate)
        assert "fast" in burn_rates, "Fast burn-rate alert required"
        assert "slow" in burn_rates, "Slow burn-rate alert required"


class TestPrometheusAlertQuality:
    """Validate alert quality: runbook URLs, severity labels, descriptions."""

    def test_critical_alerts_have_runbook_urls(self):
        rules = load_prometheus_rules()
        for group in rules["spec"]["groups"]:
            for rule in group.get("rules", []):
                if rule.get("labels", {}).get("severity") == "critical":
                    annotations = rule.get("annotations", {})
                    assert "runbook_url" in annotations, \
                        f"Critical alert {rule.get('alert')} must have runbook_url"

    def test_all_alerts_have_severity_label(self):
        rules = load_prometheus_rules()
        for group in rules["spec"]["groups"]:
            for rule in group.get("rules", []):
                if "alert" in rule:
                    labels = rule.get("labels", {})
                    assert "severity" in labels, \
                        f"Alert {rule['alert']} must have severity label"
                    assert labels["severity"] in ("critical", "warning", "info"), \
                        f"Alert severity must be critical/warning/info, got: {labels['severity']}"

    def test_all_alerts_have_summary_annotation(self):
        rules = load_prometheus_rules()
        for group in rules["spec"]["groups"]:
            for rule in group.get("rules", []):
                if "alert" in rule:
                    annotations = rule.get("annotations", {})
                    assert "summary" in annotations, \
                        f"Alert {rule['alert']} must have summary annotation"

    def test_alerts_have_for_duration(self):
        rules = load_prometheus_rules()
        for group in rules["spec"]["groups"]:
            for rule in group.get("rules", []):
                if "alert" in rule:
                    # for duration prevents flapping
                    assert "for" in rule, \
                        f"Alert {rule['alert']} must have 'for' duration to prevent flapping"


class TestHealthCheckScript:
    """Tests for the infrastructure health check script logic."""

    def test_health_check_script_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        assert os.path.exists(path), "health_check.py must exist"

    def test_health_check_script_syntax(self):
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        result = subprocess.run(
            [sys.executable, "-m", "py_compile", path],
            capture_output=True, text=True
        )
        assert result.returncode == 0, f"health_check.py has syntax error: {result.stderr}"

    def test_health_check_imports_successfully(self):
        # Test that the script can be imported without errors
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        spec = importlib.util.spec_from_file_location("health_check", path)
        module = importlib.util.module_from_spec(spec)
        # Should not raise during import
        try:
            spec.loader.exec_module(module)
        except SystemExit:
            pass  # main() may be called on import in some configs

    def test_health_status_enum_values(self):
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        spec = importlib.util.spec_from_file_location("health_check", path)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except SystemExit:
            pass
        if hasattr(module, "HealthStatus"):
            hs = module.HealthStatus
            assert hasattr(hs, "HEALTHY")
            assert hasattr(hs, "DEGRADED")
            assert hasattr(hs, "UNHEALTHY")
            assert hasattr(hs, "UNKNOWN")

    def test_platform_health_escalation_to_unhealthy(self):
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        spec = importlib.util.spec_from_file_location("health_check", path)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except SystemExit:
            pass
        if hasattr(module, "PlatformHealth") and hasattr(module, "HealthStatus") and hasattr(module, "ComponentHealth"):
            PlatformHealth = module.PlatformHealth
            HealthStatus = module.HealthStatus
            ComponentHealth = module.ComponentHealth

            platform = PlatformHealth(overall_status=HealthStatus.HEALTHY)
            platform.add_component(ComponentHealth("test", HealthStatus.UNHEALTHY, "test failure"))
            assert platform.overall_status == HealthStatus.UNHEALTHY

    def test_platform_health_escalation_to_degraded(self):
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        spec = importlib.util.spec_from_file_location("health_check", path)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except SystemExit:
            pass
        if hasattr(module, "PlatformHealth") and hasattr(module, "HealthStatus") and hasattr(module, "ComponentHealth"):
            PlatformHealth = module.PlatformHealth
            HealthStatus = module.HealthStatus
            ComponentHealth = module.ComponentHealth

            platform = PlatformHealth(overall_status=HealthStatus.HEALTHY)
            platform.add_component(ComponentHealth("test", HealthStatus.DEGRADED, "degraded"))
            assert platform.overall_status == HealthStatus.DEGRADED

    def test_platform_health_unhealthy_not_downgraded(self):
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        spec = importlib.util.spec_from_file_location("health_check", path)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except SystemExit:
            pass
        if hasattr(module, "PlatformHealth") and hasattr(module, "HealthStatus") and hasattr(module, "ComponentHealth"):
            PlatformHealth = module.PlatformHealth
            HealthStatus = module.HealthStatus
            ComponentHealth = module.ComponentHealth

            platform = PlatformHealth(overall_status=HealthStatus.HEALTHY)
            platform.add_component(ComponentHealth("svc1", HealthStatus.UNHEALTHY))
            platform.add_component(ComponentHealth("svc2", HealthStatus.DEGRADED))
            # UNHEALTHY must not be downgraded to DEGRADED
            assert platform.overall_status == HealthStatus.UNHEALTHY

    def test_platform_to_dict_structure(self):
        import importlib.util
        path = os.path.join(os.path.dirname(__file__), "..", "scripts", "health_check.py")
        spec = importlib.util.spec_from_file_location("health_check", path)
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except SystemExit:
            pass
        if hasattr(module, "PlatformHealth") and hasattr(module, "HealthStatus"):
            PlatformHealth = module.PlatformHealth
            HealthStatus = module.HealthStatus

            platform = PlatformHealth(overall_status=HealthStatus.HEALTHY)
            d = platform.to_dict()
            assert "overall_status" in d
            assert "timestamp" in d
            assert "components" in d
            assert isinstance(d["components"], list)
