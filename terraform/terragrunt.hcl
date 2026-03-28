# Ohalo DevOps Platform — Root Terragrunt Configuration
# Implements DRY multi-cloud IaC with shared remote state and provider config

locals {
  # Parse environment from directory path: envs/prod, envs/staging, etc.
  path_components = split("/", path_relative_to_include())
  environment     = local.path_components[0]
  region          = get_env("AWS_REGION", "eu-west-2")  # London region default

  # Common tags applied to all resources
  common_tags = {
    Project     = "ohalo-devops-platform"
    Environment = local.environment
    ManagedBy   = "terragrunt"
    CostCenter  = "platform-engineering"
    Owner       = "devops"
    # OPA policy requires these tags — CI gate will fail without them
    DataClassification = "internal"
    Compliance         = "iso27001"
  }

  # Account IDs per environment (loaded from env-specific config)
  account_map = {
    prod    = "111111111111"
    staging = "222222222222"
    dev     = "333333333333"
  }

  account_id = lookup(local.account_map, local.environment, "000000000000")
}

# ── Remote State ───────────────────────────────────────────────────────────────
remote_state {
  backend = "s3"

  generate = {
    path      = "backend.tf"
    if_exists = "overwrite_terragrunt"
  }

  config = {
    bucket         = "ohalo-tfstate-${local.environment}-${local.region}"
    key            = "${path_relative_to_include()}/terraform.tfstate"
    region         = local.region
    encrypt        = true
    dynamodb_table = "ohalo-tfstate-lock-${local.environment}"

    # Server-side encryption
    server_side_encryption_configuration = {
      rule = {
        apply_server_side_encryption_by_default = {
          sse_algorithm     = "aws:kms"
          kms_master_key_id = "alias/ohalo-tfstate-${local.environment}"
        }
      }
    }
  }
}

# ── AWS Provider Generation ────────────────────────────────────────────────────
generate "aws_provider" {
  path      = "provider.tf"
  if_exists = "overwrite_terragrunt"
  contents  = <<-EOF
    terraform {
      required_version = ">= 1.5"
      required_providers {
        aws = {
          source  = "hashicorp/aws"
          version = "~> 5.0"
        }
        kubernetes = {
          source  = "hashicorp/kubernetes"
          version = "~> 2.20"
        }
        helm = {
          source  = "hashicorp/helm"
          version = "~> 2.10"
        }
      }
    }

    provider "aws" {
      region = "${local.region}"

      default_tags {
        tags = ${jsonencode(local.common_tags)}
      }

      # Assume deployment role in target account
      assume_role {
        role_arn     = "arn:aws:iam::${local.account_id}:role/TerraformDeployRole"
        session_name = "terragrunt-${local.environment}"
      }
    }
  EOF
}

# ── Inputs passed to all child modules ────────────────────────────────────────
inputs = {
  environment = local.environment
  region      = local.region
  tags        = local.common_tags
}
