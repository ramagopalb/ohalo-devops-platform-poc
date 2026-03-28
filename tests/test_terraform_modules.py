"""
Tests for Terraform module configurations — EKS, Elasticsearch, Terragrunt.
Validates required variables, resource naming, tagging compliance, security controls.
"""
import os
import re
import pytest
import yaml


# ── EKS Module Variable Tests ─────────────────────────────────────────────────

class TestEKSModuleVariables:
    """Validate EKS Terraform module variable definitions and constraints."""

    def test_eks_vars_file_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "variables.tf")
        assert os.path.exists(path), "EKS variables.tf must exist"

    def test_eks_main_file_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        assert os.path.exists(path), "EKS main.tf must exist"

    def test_eks_outputs_file_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "outputs.tf")
        assert os.path.exists(path), "EKS outputs.tf must exist"

    def test_eks_vars_contains_required_fields(self, eks_module_vars):
        required = ["cluster_name", "kubernetes_version", "vpc_id", "private_subnet_ids",
                    "kms_key_arn", "tags"]
        for field in required:
            assert field in eks_module_vars, f"EKS vars must contain '{field}'"

    def test_eks_cluster_name_format(self, eks_module_vars):
        name = eks_module_vars["cluster_name"]
        assert len(name) <= 100, "Cluster name must be <= 100 chars"
        assert re.match(r"^[a-z0-9-]+$", name), "Cluster name must be lowercase alphanumeric with hyphens"

    def test_eks_kubernetes_version_format(self, eks_module_vars):
        version = eks_module_vars["kubernetes_version"]
        assert re.match(r"^\d+\.\d+$", version), f"K8s version must be x.y format, got: {version}"

    def test_eks_private_subnets_minimum_count(self, eks_module_vars):
        subnets = eks_module_vars["private_subnet_ids"]
        assert len(subnets) >= 3, "EKS requires at least 3 subnets for HA"

    def test_eks_kms_key_arn_format(self, eks_module_vars):
        arn = eks_module_vars["kms_key_arn"]
        assert arn.startswith("arn:aws:kms:"), "KMS key ARN must be a valid AWS KMS ARN"

    def test_eks_public_endpoint_disabled_by_default(self, eks_module_vars):
        assert eks_module_vars["enable_public_endpoint"] is False, \
            "Public API endpoint must be disabled by default for security"

    def test_eks_spot_instance_types_diversity(self, eks_module_vars):
        spot_types = eks_module_vars["spot_instance_types"]
        assert len(spot_types) >= 3, \
            "Spot node group must have at least 3 instance type alternatives for availability"

    def test_eks_on_demand_min_replicas(self, eks_module_vars):
        assert eks_module_vars["on_demand_min"] >= 2, \
            "On-demand node group must have at least 2 minimum nodes for HA"

    def test_eks_spot_min_can_be_zero(self, eks_module_vars):
        assert eks_module_vars["spot_min"] >= 0, "Spot min must be >= 0"

    def test_eks_tags_contain_compliance_fields(self, eks_module_vars):
        tags = eks_module_vars["tags"]
        assert "DataClassification" in tags, "Tags must include DataClassification (OPA requirement)"
        assert "Compliance" in tags, "Tags must include Compliance tag"
        assert "ManagedBy" in tags, "Tags must include ManagedBy tag"
        assert tags["ManagedBy"] == "terraform"

    def test_eks_tags_contain_environment(self, eks_module_vars):
        tags = eks_module_vars["tags"]
        assert "Environment" in tags

    def test_eks_main_tf_contains_encryption_config(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "encryption_config" in content, "EKS cluster must have encryption_config block"
        assert "secrets" in content, "EKS encryption must cover secrets"

    def test_eks_main_tf_contains_oidc_provider(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "aws_iam_openid_connect_provider" in content, \
            "EKS module must create OIDC provider for IRSA"

    def test_eks_main_tf_contains_cluster_logging(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "enabled_cluster_log_types" in content, "EKS cluster must have logging enabled"
        assert "audit" in content, "EKS audit logging must be enabled"

    def test_eks_main_tf_has_spot_node_group(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "main.tf")
        with open(path) as f:
            content = f.read()
        assert 'capacity_type   = "SPOT"' in content or "SPOT" in content, \
            "EKS must have a spot node group for cost optimization"

    def test_eks_outputs_contain_cluster_endpoint(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "outputs.tf")
        with open(path) as f:
            content = f.read()
        assert "cluster_endpoint" in content, "EKS outputs must export cluster_endpoint"

    def test_eks_outputs_contain_oidc_arn(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "outputs.tf")
        with open(path) as f:
            content = f.read()
        assert "oidc_provider_arn" in content, "EKS outputs must export oidc_provider_arn for IRSA setup"

    def test_eks_outputs_contain_ca_data(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules", "eks", "outputs.tf")
        with open(path) as f:
            content = f.read()
        assert "cluster_certificate_authority_data" in content


# ── Elasticsearch Module Tests ────────────────────────────────────────────────

class TestElasticsearchModule:
    """Validate Elasticsearch Terraform module for Ohalo data platform."""

    def test_elasticsearch_main_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules",
                            "elasticsearch", "main.tf")
        assert os.path.exists(path)

    def test_elasticsearch_vars_exist(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules",
                            "elasticsearch", "variables.tf")
        assert os.path.exists(path)

    def test_elasticsearch_master_nodes_odd_count(self, elasticsearch_module_vars):
        count = elasticsearch_module_vars["master_node_count"]
        assert count % 2 == 1, "Elasticsearch master node count must be odd to avoid split-brain"

    def test_elasticsearch_master_nodes_minimum_three(self, elasticsearch_module_vars):
        assert elasticsearch_module_vars["master_node_count"] >= 3, \
            "Minimum 3 master nodes required for quorum"

    def test_elasticsearch_hot_data_nodes_minimum(self, elasticsearch_module_vars):
        assert elasticsearch_module_vars["data_hot_node_count"] >= 3, \
            "At least 3 hot data nodes for replica availability"

    def test_elasticsearch_memory_heap_constraint(self, elasticsearch_module_vars):
        # JVM heap should be 50% of node memory, never exceed 31GB (G1GC limit)
        data_memory = elasticsearch_module_vars["data_memory_gb"]
        heap_gb = data_memory / 2
        assert heap_gb <= 31, f"JVM heap {heap_gb}GB exceeds 31GB G1GC compressed oops limit"

    def test_elasticsearch_warm_nodes_configured(self, elasticsearch_module_vars):
        assert elasticsearch_module_vars["data_warm_node_count"] >= 1, \
            "Warm tier required for ILM cost optimization"

    def test_elasticsearch_version_format(self, elasticsearch_module_vars):
        version = elasticsearch_module_vars["elasticsearch_version"]
        assert re.match(r"^\d+\.\d+\.\d+$", version), f"Invalid ES version format: {version}"

    def test_elasticsearch_major_version_supported(self, elasticsearch_module_vars):
        version = elasticsearch_module_vars["elasticsearch_version"]
        major = int(version.split(".")[0])
        assert major >= 8, "Elasticsearch version must be 8+ for modern security features"

    def test_elasticsearch_main_uses_eck_operator(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules",
                            "elasticsearch", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "eck-operator" in content or "elastic-operator" in content, \
            "Elasticsearch must be deployed via ECK operator"

    def test_elasticsearch_main_configures_ilm(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules",
                            "elasticsearch", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "data_hot" in content or "data-hot" in content, \
            "Elasticsearch must configure hot tier for ILM"
        assert "data_warm" in content or "data-warm" in content, \
            "Elasticsearch must configure warm tier for ILM"

    def test_elasticsearch_main_configures_tls(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules",
                            "elasticsearch", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "tls" in content, "Elasticsearch must have TLS configured"

    def test_elasticsearch_storage_class_gp3(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules",
                            "elasticsearch", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "gp3" in content, "Elasticsearch storage must use GP3 for better IOPS"

    def test_elasticsearch_storage_retention(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "modules",
                            "elasticsearch", "main.tf")
        with open(path) as f:
            content = f.read()
        assert "Retain" in content, "Elasticsearch PVC reclaim policy must be Retain to prevent data loss"

    def test_elasticsearch_hot_storage_sufficient(self, elasticsearch_module_vars):
        assert elasticsearch_module_vars["data_hot_storage_gb"] >= 100, \
            "Hot node storage must be at least 100GB for data governance workloads"


# ── Terragrunt Configuration Tests ───────────────────────────────────────────

class TestTerragruntConfiguration:
    """Validate Terragrunt root configuration for DRY IaC."""

    def test_terragrunt_hcl_exists(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        assert os.path.exists(path)

    def test_terragrunt_remote_state_configured(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "remote_state" in content, "Terragrunt must configure remote state"
        assert 's3' in content, "Remote state backend must be S3"

    def test_terragrunt_state_encryption_enabled(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "encrypt" in content and "true" in content, \
            "Terragrunt remote state must have encryption enabled"

    def test_terragrunt_state_locking_configured(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "dynamodb_table" in content, \
            "Terragrunt remote state must use DynamoDB for state locking"

    def test_terragrunt_common_tags_include_compliance(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "iso27001" in content or "Compliance" in content, \
            "Terragrunt common tags must include compliance tag for OPA policy"

    def test_terragrunt_provider_generated(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "generate" in content and "provider" in content, \
            "Terragrunt must use generate block for provider configuration (DRY principle)"

    def test_terragrunt_kms_state_encryption(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "aws:kms" in content, "S3 remote state must use KMS server-side encryption"

    def test_terragrunt_assume_role_for_deployment(self):
        path = os.path.join(os.path.dirname(__file__), "..", "terraform", "terragrunt.hcl")
        with open(path) as f:
            content = f.read()
        assert "assume_role" in content and "TerraformDeployRole" in content, \
            "Terragrunt must assume a deployment role (least-privilege access)"
