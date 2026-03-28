variable "cluster_name" {
  description = "Name of the Elasticsearch cluster"
  type        = string
  default     = "ohalo-data-platform"
}

variable "namespace" {
  description = "Kubernetes namespace for the Elasticsearch cluster"
  type        = string
  default     = "data-platform"
}

variable "environment" {
  description = "Deployment environment"
  type        = string
  default     = "production"
}

variable "elasticsearch_version" {
  description = "Elasticsearch version"
  type        = string
  default     = "8.11.1"
}

variable "eck_operator_version" {
  description = "ECK Operator Helm chart version"
  type        = string
  default     = "2.10.0"
}

variable "master_node_count" {
  description = "Number of master nodes (must be odd)"
  type        = number
  default     = 3
}

variable "data_hot_node_count" {
  description = "Number of hot data nodes"
  type        = number
  default     = 3
}

variable "data_warm_node_count" {
  description = "Number of warm data nodes"
  type        = number
  default     = 2
}

variable "master_memory_gb" {
  description = "Memory in GB for master nodes"
  type        = number
  default     = 4
}

variable "master_cpu" {
  description = "CPU request for master nodes"
  type        = string
  default     = "1"
}

variable "master_cpu_limit" {
  description = "CPU limit for master nodes"
  type        = string
  default     = "2"
}

variable "data_memory_gb" {
  description = "Memory in GB for hot data nodes"
  type        = number
  default     = 16
}

variable "data_cpu" {
  description = "CPU request for hot data nodes"
  type        = string
  default     = "4"
}

variable "data_cpu_limit" {
  description = "CPU limit for hot data nodes"
  type        = string
  default     = "8"
}

variable "warm_memory_gb" {
  description = "Memory in GB for warm data nodes"
  type        = number
  default     = 8
}

variable "warm_cpu" {
  description = "CPU request for warm nodes"
  type        = string
  default     = "2"
}

variable "master_storage_gb" {
  description = "Storage in GB for master nodes"
  type        = number
  default     = 20
}

variable "data_hot_storage_gb" {
  description = "Storage in GB for hot data nodes"
  type        = number
  default     = 500
}

variable "data_warm_storage_gb" {
  description = "Storage in GB for warm data nodes"
  type        = number
  default     = 2000
}

variable "storage_class_name" {
  description = "StorageClass for hot data nodes"
  type        = string
  default     = "gp3-elasticsearch"
}

variable "warm_storage_class_name" {
  description = "StorageClass for warm data nodes (can be cheaper storage)"
  type        = string
  default     = "gp3-elasticsearch"
}

variable "kms_key_arn" {
  description = "KMS key ARN for EBS volume encryption"
  type        = string
  default     = ""
}

variable "enable_kibana" {
  description = "Whether to deploy Kibana alongside Elasticsearch"
  type        = bool
  default     = true
}

variable "monitoring_cluster_name" {
  description = "Name of a separate monitoring Elasticsearch cluster (for ECK monitoring)"
  type        = string
  default     = "monitoring"
}
