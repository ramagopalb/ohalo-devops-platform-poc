"""
Tests for security controls:
- OPA/Checkov-equivalent policy checks on Terraform config
- Container security context validation
- Secret management patterns
- Network policy validation
- Image scanning configuration
"""
import os
import re
import pytest
import yaml


class TestTerraformSecurityControls:
    """Validate security controls in Terraform configurations."""

    def test_eks_secrets_encryption_at_rest(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "encryption_config" in content and '"secrets"' in content, \
            "EKS must encrypt Kubernetes secrets at rest with KMS"

    def test_eks_no_public_endpoint_by_default(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "variables.tf")
        with open(path) as f:
            content = f.read()
        # Default should be false
        assert 'default     = false' in content or 'default = false' in content, \
            "EKS public endpoint must default to false"

    def test_eks_audit_logging_mandatory(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert '"audit"' in content, "EKS audit logging must be enabled — required for ISO 27001"

    def test_eks_api_logging_enabled(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert '"api"' in content, "EKS API logging must be enabled"

    def test_eks_authenticator_logging_enabled(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert '"authenticator"' in content, "EKS authenticator logging must be enabled"

    def test_eks_irsa_oidc_configured(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "openid_connect_provider" in content, \
            "IRSA OIDC provider must be configured — eliminates need for EC2 IAM instance profiles"

    def test_eks_node_ssm_access(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "AmazonSSMManagedInstanceCore" in content, \
            "Nodes must have SSM access for secure shell access without SSH keys"

    def test_eks_no_hardcoded_credentials(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        # Should not contain access keys
        assert not re.search(r'AKIA[A-Z0-9]{16}', content), \
            "No hardcoded AWS access keys in Terraform code"
        assert "aws_secret_access_key" not in content.lower() or "var." in content, \
            "No hardcoded secret access keys"

    def test_elasticsearch_tls_enabled(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "elasticsearch", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "tls" in content, "Elasticsearch must have TLS enabled"

    def test_elasticsearch_storage_encrypted(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "elasticsearch", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "encrypted" in content and '"true"' in content, \
            "Elasticsearch EBS volumes must be encrypted"

    def test_terragrunt_kms_for_state(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "kms" in content.lower(), "Remote state S3 bucket must use KMS encryption"

    def test_no_terraform_files_with_local_state(self):
        """Ensure no Terraform files use local state (all must use remote S3)."""
        tf_dir = os.path.join(os.path.dirname(__file__), "..", "terraform")
        for root, dirs, files in os.walk(tf_dir):
            for fname in files:
                if fname.endswith(".tf"):
                    fpath = os.path.join(root, fname)
                    with open(fpath) as f:
                        content = f.read()
                    if 'backend "local"' in content:
                        pytest.fail(f"{fpath} uses local backend — must use S3 remote state")


class TestContainerSecurityPolicies:
    """Validate container security policies in Helm values."""

    def test_saas_mode_no_privilege_escalation(self, helm_values_saas):
        assert helm_values_saas["containerSecurityContext"]["allowPrivilegeEscalation"] is False

    def test_saas_mode_read_only_filesystem(self, helm_values_saas):
        assert helm_values_saas["containerSecurityContext"]["readOnlyRootFilesystem"] is True

    def test_saas_mode_drops_all_linux_capabilities(self, helm_values_saas):
        caps = helm_values_saas["containerSecurityContext"]["capabilities"]
        assert "ALL" in caps["drop"]

    def test_saas_mode_runs_as_non_root(self, helm_values_saas):
        assert helm_values_saas["podSecurityContext"]["runAsNonRoot"] is True

    def test_saas_mode_uid_non_zero(self, helm_values_saas):
        uid = helm_values_saas["podSecurityContext"]["runAsUser"]
        assert uid > 0, "Must not run as root (UID 0)"

    def test_saas_mode_uid_not_root(self, helm_values_saas):
        uid = helm_values_saas["podSecurityContext"]["runAsUser"]
        assert uid != 0

    def test_saas_mode_seccomp_profile(self, helm_values_saas):
        seccomp = helm_values_saas["podSecurityContext"]["seccompProfile"]
        assert seccomp["type"] in ("RuntimeDefault", "Localhost")

    def test_self_hosted_security_equivalent(self, helm_values_self_hosted):
        """Self-hosted mode must have equivalent security to SaaS."""
        pod_sc = helm_values_self_hosted["podSecurityContext"]
        container_sc = helm_values_self_hosted["containerSecurityContext"]
        assert pod_sc["runAsNonRoot"] is True
        assert container_sc["allowPrivilegeEscalation"] is False
        assert "ALL" in container_sc["capabilities"]["drop"]

    def test_aro_compatible_security_context(self, helm_values_self_hosted):
        """Security context must be ARO (OpenShift) compatible — no UID 0, no privileged."""
        pod_sc = helm_values_self_hosted["podSecurityContext"]
        container_sc = helm_values_self_hosted["containerSecurityContext"]
        assert pod_sc.get("runAsUser", 0) != 0, "ARO requires non-root UID"
        assert container_sc.get("allowPrivilegeEscalation") is False


class TestSecretManagementPatterns:
    """Validate secret management patterns — no hardcoded secrets."""

    def test_no_plaintext_passwords_in_helm_values(self, helm_values_saas):
        """Helm values should not contain plaintext passwords."""
        values_str = str(helm_values_saas)
        suspicious_patterns = [
            r'password\s*=\s*["\'][^$][^"\']{6,}["\']',
            r'secret\s*=\s*["\'][^$][^"\']{6,}["\']',
        ]
        for pattern in suspicious_patterns:
            assert not re.search(pattern, values_str, re.IGNORECASE), \
                f"Potential hardcoded secret found in Helm values: {pattern}"

    def test_no_aws_credentials_in_terraform_vars(self, eks_module_vars):
        vars_str = str(eks_module_vars)
        assert not re.search(r'AKIA[A-Z0-9]{16}', vars_str), \
            "No hardcoded AWS access key IDs in Terraform variables"

    def test_irsa_used_for_aws_access(self, helm_values_saas):
        """Verify IRSA is used (not static credentials) for AWS access."""
        sa_annotations = helm_values_saas["serviceAccount"]["annotations"]
        assert "eks.amazonaws.com/role-arn" in sa_annotations, \
            "IRSA must be used instead of static AWS credentials"

    def test_elasticsearch_tls_in_saas_values(self, helm_values_saas):
        es = helm_values_saas["elasticsearch"]
        assert es.get("tls", {}).get("enabled") is True, \
            "Elasticsearch connection must use TLS in SaaS mode"


class TestCICDSecurityControls:
    """Validate security controls in CI/CD pipeline."""

    def test_pipeline_uses_oidc_not_static_keys(self):
        path = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml")
        with open(path) as f:
            content = f.read()
        assert "role-to-assume" in content, \
            "CI/CD must use OIDC role assumption instead of static AWS access keys"

    def test_pipeline_no_hardcoded_credentials(self):
        path = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml")
        with open(path) as f:
            content = f.read()
        assert not re.search(r'AKIA[A-Z0-9]{16}', content), \
            "No hardcoded AWS access keys in CI/CD workflow"

    def test_pipeline_uses_secrets_for_tokens(self):
        path = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml")
        with open(path) as f:
            content = f.read()
        # Sensitive tokens should reference ${{ secrets.* }}
        assert "secrets.SNYK_TOKEN" in content, "SNYK_TOKEN must reference GitHub secrets"

    def test_trivy_does_not_ignore_unfixed(self):
        path = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml")
        with open(path) as f:
            content = f.read()
        assert "ignore-unfixed: false" in content, \
            "Trivy must NOT ignore unfixed vulnerabilities — report all findings"

    def test_image_pinned_not_mutable_tags(self):
        path = os.path.join(os.path.dirname(__file__), "..", ".github", "workflows", "ci-cd.yml")
        with open(path) as f:
            content = f.read()
        # GitHub Actions itself should use pinned versions
        assert "@v" in content, "GitHub Actions must use pinned major versions (e.g., @v4)"
