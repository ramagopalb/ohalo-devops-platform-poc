"""
Tests for security utilities module.
Covers IAM validation, secret management, compliance checks, and container security.
"""
import pytest
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.security_utils import (
    validate_iam_policy,
    generate_secret_name,
    mask_secret_value,
    validate_secret_name,
    hash_config,
    encode_base64,
    decode_base64,
    build_vault_policy,
    validate_vault_capabilities,
    check_container_image_tag,
    build_network_policy_rule,
    iso27001_compliance_check,
    sanitize_label_value,
)


# ─── validate_iam_policy ──────────────────────────────────────────────────────

class TestValidateIamPolicy:
    def test_valid_policy_no_violations(self):
        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": ["arn:aws:s3:::my-bucket/*"]}
            ],
        }
        assert validate_iam_policy(policy) == []

    def test_invalid_version(self):
        policy = {"Version": "1999-01-01", "Statement": [{"Effect": "Allow", "Action": "s3:*", "Resource": "*"}]}
        violations = validate_iam_policy(policy)
        assert any("Version" in v for v in violations)

    def test_wildcard_action_violation(self):
        policy = {
            "Version": "2012-10-17",
            "Statement": [{"Effect": "Allow", "Action": "*", "Resource": "arn:aws:s3:::bucket"}],
        }
        violations = validate_iam_policy(policy)
        assert any("wildcard Action" in v for v in violations)

    def test_wildcard_resource_violation(self):
        policy = {
            "Version": "2012-10-17",
            "Statement": [{"Effect": "Allow", "Action": ["s3:GetObject"], "Resource": "*"}],
        }
        violations = validate_iam_policy(policy)
        assert any("wildcard Resource" in v for v in violations)

    def test_empty_statements(self):
        policy = {"Version": "2012-10-17", "Statement": []}
        violations = validate_iam_policy(policy)
        assert any("Statement" in v for v in violations)

    def test_invalid_effect(self):
        policy = {
            "Version": "2012-10-17",
            "Statement": [{"Effect": "Maybe", "Action": "s3:Get*", "Resource": "arn:*"}],
        }
        violations = validate_iam_policy(policy)
        assert any("Effect" in v for v in violations)

    def test_non_dict_returns_error(self):
        violations = validate_iam_policy("not a dict")  # type: ignore
        assert len(violations) > 0

    def test_deny_statement_no_wildcard_violation(self):
        policy = {
            "Version": "2012-10-17",
            "Statement": [{"Effect": "Deny", "Action": "*", "Resource": "*"}],
        }
        # Deny wildcards are acceptable (explicit deny)
        violations = validate_iam_policy(policy)
        assert not any("wildcard Action" in v for v in violations)


# ─── generate_secret_name ─────────────────────────────────────────────────────

class TestGenerateSecretName:
    def test_format(self):
        name = generate_secret_name("postgres", "prod", "password")
        assert name == "/prod/postgres/password"

    def test_starts_with_slash(self):
        name = generate_secret_name("redis", "staging", "auth-token")
        assert name.startswith("/")

    def test_parts_in_name(self):
        name = generate_secret_name("elastic", "dev", "api-key")
        assert "elastic" in name
        assert "dev" in name
        assert "api-key" in name


# ─── mask_secret_value ────────────────────────────────────────────────────────

class TestMaskSecretValue:
    def test_masks_most_chars(self):
        masked = mask_secret_value("supersecretpassword", visible_chars=4)
        assert masked.endswith("word")
        assert "*" in masked

    def test_short_secret_all_masked(self):
        masked = mask_secret_value("abc", visible_chars=4)
        assert all(c == "*" for c in masked)

    def test_empty_string(self):
        assert mask_secret_value("") == ""

    def test_visible_chars_count(self):
        masked = mask_secret_value("password1234", visible_chars=4)
        assert masked[-4:] == "1234"


# ─── validate_secret_name ─────────────────────────────────────────────────────

class TestValidateSecretName:
    def test_valid_path_name(self):
        assert validate_secret_name("/prod/app/db-password") is True

    def test_valid_simple(self):
        assert validate_secret_name("my-secret") is True

    def test_invalid_empty(self):
        assert validate_secret_name("") is False

    def test_invalid_space(self):
        assert validate_secret_name("my secret") is False

    def test_too_long(self):
        assert validate_secret_name("a" * 513) is False


# ─── hash_config ──────────────────────────────────────────────────────────────

class TestHashConfig:
    def test_returns_sha256_hex(self):
        h = hash_config({"key": "value"})
        assert len(h) == 64
        assert all(c in "0123456789abcdef" for c in h)

    def test_same_config_same_hash(self):
        config = {"a": 1, "b": 2}
        assert hash_config(config) == hash_config(config)

    def test_different_configs_different_hashes(self):
        assert hash_config({"a": 1}) != hash_config({"a": 2})

    def test_order_independent(self):
        assert hash_config({"a": 1, "b": 2}) == hash_config({"b": 2, "a": 1})


# ─── encode/decode_base64 ─────────────────────────────────────────────────────

class TestBase64:
    def test_encode_decode_roundtrip(self):
        value = "my-secret-password"
        assert decode_base64(encode_base64(value)) == value

    def test_encode_is_base64(self):
        encoded = encode_base64("test")
        import base64
        assert base64.b64decode(encoded.encode()).decode() == "test"


# ─── validate_vault_capabilities ─────────────────────────────────────────────

class TestValidateVaultCapabilities:
    def test_all_valid(self):
        assert validate_vault_capabilities(["read", "list"]) == []

    def test_invalid_cap(self):
        result = validate_vault_capabilities(["read", "write", "fly"])
        assert "fly" in result
        assert "write" in result

    def test_empty_list(self):
        assert validate_vault_capabilities([]) == []

    def test_sudo_valid(self):
        assert validate_vault_capabilities(["sudo"]) == []


# ─── check_container_image_tag ────────────────────────────────────────────────

class TestCheckContainerImageTag:
    def test_latest_tag_not_compliant(self):
        result = check_container_image_tag("nginx:latest")
        assert result["compliant"] is False

    def test_pinned_digest_compliant(self):
        result = check_container_image_tag(
            "nginx@sha256:abc123def456abc123def456abc123def456abc123def456abc123def456abcd"
        )
        assert result["has_digest"] is True

    def test_no_tag_not_compliant(self):
        result = check_container_image_tag("nginx")
        assert result["compliant"] is False

    def test_versioned_tag_has_issue_about_digest(self):
        result = check_container_image_tag("myregistry.io/nginx:1.25.3")
        assert "issues" in result

    def test_image_field_set(self):
        result = check_container_image_tag("nginx:1.25")
        assert result["image"] == "nginx:1.25"


# ─── iso27001_compliance_check ────────────────────────────────────────────────

class TestIso27001ComplianceCheck:
    def test_fully_compliant(self):
        config = {
            "tls_enabled": True,
            "encryption_at_rest": True,
            "rbac_enabled": True,
            "gitops_enabled": True,
            "audit_logging_enabled": True,
            "container_scanning_enabled": True,
            "policy_as_code_enabled": True,
        }
        result = iso27001_compliance_check(config)
        assert result["compliant"] is True
        assert result["score_percent"] == 100.0

    def test_non_compliant(self):
        result = iso27001_compliance_check({})
        assert result["compliant"] is False
        assert result["score_percent"] == 0.0

    def test_partial_compliance(self):
        config = {"tls_enabled": True, "rbac_enabled": True}
        result = iso27001_compliance_check(config)
        assert 0 < result["score_percent"] < 100

    def test_failed_controls_listed(self):
        result = iso27001_compliance_check({"tls_enabled": False})
        assert len(result["failed"]) > 0


# ─── sanitize_label_value ─────────────────────────────────────────────────────

class TestSanitizeLabelValue:
    def test_valid_unchanged(self):
        assert sanitize_label_value("prod") == "prod"

    def test_special_chars_replaced(self):
        result = sanitize_label_value("my value!")
        assert " " not in result
        assert "!" not in result

    def test_truncated_to_63(self):
        result = sanitize_label_value("a" * 100)
        assert len(result) <= 63

    def test_empty_string(self):
        assert sanitize_label_value("") == ""
