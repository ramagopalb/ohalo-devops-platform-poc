variable "cluster_name" {
  description = "Name of the EKS cluster"
  type        = string
}

variable "kubernetes_version" {
  description = "Kubernetes version for the EKS cluster"
  type        = string
  default     = "1.29"
}

variable "vpc_id" {
  description = "VPC ID where the cluster will be deployed"
  type        = string
}

variable "private_subnet_ids" {
  description = "List of private subnet IDs for worker nodes"
  type        = list(string)
}

variable "kms_key_arn" {
  description = "KMS key ARN for encrypting Kubernetes secrets"
  type        = string
}

variable "enable_public_endpoint" {
  description = "Whether to enable public API endpoint access"
  type        = bool
  default     = false
}

variable "public_access_cidrs" {
  description = "CIDR blocks allowed to access the public API endpoint"
  type        = list(string)
  default     = []
}

variable "on_demand_instance_types" {
  description = "EC2 instance types for on-demand node group"
  type        = list(string)
  default     = ["m5.xlarge", "m5.2xlarge"]
}

variable "on_demand_desired" {
  description = "Desired number of on-demand nodes"
  type        = number
  default     = 3
}

variable "on_demand_min" {
  description = "Minimum number of on-demand nodes"
  type        = number
  default     = 2
}

variable "on_demand_max" {
  description = "Maximum number of on-demand nodes"
  type        = number
  default     = 10
}

variable "spot_instance_types" {
  description = "EC2 instance types for spot node group"
  type        = list(string)
  default     = ["m5.xlarge", "m5.2xlarge", "m4.xlarge", "m4.2xlarge", "r5.xlarge"]
}

variable "spot_desired" {
  description = "Desired number of spot nodes"
  type        = number
  default     = 2
}

variable "spot_min" {
  description = "Minimum number of spot nodes"
  type        = number
  default     = 0
}

variable "spot_max" {
  description = "Maximum number of spot nodes"
  type        = number
  default     = 20
}

variable "tags" {
  description = "Tags to apply to all resources"
  type        = map(string)
  default = {
    Project     = "ohalo-devops-platform"
    ManagedBy   = "terraform"
    Environment = "production"
  }
}
