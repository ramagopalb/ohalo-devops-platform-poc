/**
 * Elasticsearch Module — Ohalo DevOps Platform POC
 *
 * Deploys Elasticsearch via Kubernetes Operator (ECK) with:
 * - Index Lifecycle Management (ILM) policies
 * - Cross-cluster replication stubs
 * - Shard tuning for data governance workloads
 * - TLS encryption and authentication
 * - Persistent storage with EBS GP3
 */

terraform {
  required_providers {
    kubernetes = {
      source  = "hashicorp/kubernetes"
      version = ">= 2.20"
    }
    helm = {
      source  = "hashicorp/helm"
      version = ">= 2.10"
    }
  }
  required_version = ">= 1.5"
}

# ── Namespace ──────────────────────────────────────────────────────────────────

resource "kubernetes_namespace" "elastic_system" {
  metadata {
    name = "elastic-system"
    labels = {
      "app.kubernetes.io/managed-by" = "terraform"
      "ohalo.co/component"           = "elasticsearch"
    }
  }
}

resource "kubernetes_namespace" "data_platform" {
  metadata {
    name = var.namespace
    labels = {
      "app.kubernetes.io/managed-by" = "terraform"
      "ohalo.co/component"           = "data-platform"
      "ohalo.co/environment"         = var.environment
    }
  }
}

# ── ECK Operator ──────────────────────────────────────────────────────────────

resource "helm_release" "eck_operator" {
  name             = "elastic-operator"
  repository       = "https://helm.elastic.co"
  chart            = "eck-operator"
  version          = var.eck_operator_version
  namespace        = kubernetes_namespace.elastic_system.metadata[0].name
  create_namespace = false

  set {
    name  = "telemetry.disabled"
    value = "true"
  }

  set {
    name  = "resources.limits.memory"
    value = "1Gi"
  }

  set {
    name  = "resources.requests.memory"
    value = "512Mi"
  }
}

# ── Elasticsearch Cluster ──────────────────────────────────────────────────────

resource "kubernetes_manifest" "elasticsearch" {
  manifest = {
    apiVersion = "elasticsearch.k8s.elastic.co/v1"
    kind       = "Elasticsearch"
    metadata = {
      name      = var.cluster_name
      namespace = var.namespace
      labels = {
        "ohalo.co/component"   = "elasticsearch"
        "ohalo.co/environment" = var.environment
      }
    }
    spec = {
      version = var.elasticsearch_version
      nodeSets = [
        {
          name  = "master"
          count = var.master_node_count
          config = {
            "node.roles"                         = ["master"]
            "xpack.ml.enabled"                  = false
            "cluster.max_shards_per_node"        = 3000
            "indices.query.bool.max_clause_count" = 10000
          }
          podTemplate = {
            spec = {
              containers = [
                {
                  name = "elasticsearch"
                  resources = {
                    requests = {
                      memory = "${var.master_memory_gb}Gi"
                      cpu    = var.master_cpu
                    }
                    limits = {
                      memory = "${var.master_memory_gb}Gi"
                      cpu    = var.master_cpu_limit
                    }
                  }
                  env = [
                    {
                      name  = "ES_JAVA_OPTS"
                      value = "-Xms${var.master_memory_gb / 2}g -Xmx${var.master_memory_gb / 2}g"
                    }
                  ]
                }
              ]
              affinity = {
                podAntiAffinity = {
                  requiredDuringSchedulingIgnoredDuringExecution = [
                    {
                      labelSelector = {
                        matchLabels = {
                          "elasticsearch.k8s.elastic.co/cluster-name" = var.cluster_name
                          "elasticsearch.k8s.elastic.co/node-master"  = "true"
                        }
                      }
                      topologyKey = "kubernetes.io/hostname"
                    }
                  ]
                }
              }
            }
          }
          volumeClaimTemplates = [
            {
              metadata = { name = "elasticsearch-data" }
              spec = {
                accessModes = ["ReadWriteOnce"]
                resources = { requests = { storage = "${var.master_storage_gb}Gi" } }
                storageClassName = var.storage_class_name
              }
            }
          ]
        },
        {
          name  = "data-hot"
          count = var.data_hot_node_count
          config = {
            "node.roles"              = ["data_hot", "data_content", "ingest"]
            "node.attr.data"          = "hot"
            "xpack.ml.enabled"        = false
            "index.codec"             = "best_compression"
          }
          podTemplate = {
            spec = {
              containers = [
                {
                  name = "elasticsearch"
                  resources = {
                    requests = {
                      memory = "${var.data_memory_gb}Gi"
                      cpu    = var.data_cpu
                    }
                    limits = {
                      memory = "${var.data_memory_gb}Gi"
                      cpu    = var.data_cpu_limit
                    }
                  }
                  env = [
                    {
                      name  = "ES_JAVA_OPTS"
                      value = "-Xms${var.data_memory_gb / 2}g -Xmx${var.data_memory_gb / 2}g"
                    }
                  ]
                }
              ]
              tolerations = [
                {
                  key      = "ohalo.co/elasticsearch-hot"
                  operator = "Equal"
                  value    = "true"
                  effect   = "NoSchedule"
                }
              ]
            }
          }
          volumeClaimTemplates = [
            {
              metadata = { name = "elasticsearch-data" }
              spec = {
                accessModes     = ["ReadWriteOnce"]
                resources       = { requests = { storage = "${var.data_hot_storage_gb}Gi" } }
                storageClassName = var.storage_class_name
              }
            }
          ]
        },
        {
          name  = "data-warm"
          count = var.data_warm_node_count
          config = {
            "node.roles"     = ["data_warm"]
            "node.attr.data" = "warm"
            "xpack.ml.enabled" = false
          }
          podTemplate = {
            spec = {
              containers = [
                {
                  name = "elasticsearch"
                  resources = {
                    requests = {
                      memory = "${var.warm_memory_gb}Gi"
                      cpu    = var.warm_cpu
                    }
                    limits = {
                      memory = "${var.warm_memory_gb}Gi"
                    }
                  }
                  env = [
                    {
                      name  = "ES_JAVA_OPTS"
                      value = "-Xms${var.warm_memory_gb / 2}g -Xmx${var.warm_memory_gb / 2}g"
                    }
                  ]
                }
              ]
            }
          }
          volumeClaimTemplates = [
            {
              metadata = { name = "elasticsearch-data" }
              spec = {
                accessModes     = ["ReadWriteOnce"]
                resources       = { requests = { storage = "${var.data_warm_storage_gb}Gi" } }
                storageClassName = var.warm_storage_class_name
              }
            }
          ]
        }
      ]
      http = {
        tls = {
          selfSignedCertificate = {
            disabled = false
          }
        }
      }
      monitoring = {
        metrics = {
          elasticsearchRefs = [
            {
              name      = var.monitoring_cluster_name
              namespace = var.namespace
            }
          ]
        }
      }
    }
  }

  depends_on = [helm_release.eck_operator, kubernetes_namespace.data_platform]
}

# ── Kibana (optional) ─────────────────────────────────────────────────────────

resource "kubernetes_manifest" "kibana" {
  count = var.enable_kibana ? 1 : 0

  manifest = {
    apiVersion = "kibana.k8s.elastic.co/v1"
    kind       = "Kibana"
    metadata = {
      name      = "${var.cluster_name}-kibana"
      namespace = var.namespace
    }
    spec = {
      version = var.elasticsearch_version
      count   = 1
      elasticsearchRef = {
        name = var.cluster_name
      }
      http = {
        tls = { selfSignedCertificate = { disabled = false } }
      }
    }
  }

  depends_on = [kubernetes_manifest.elasticsearch]
}

# ── StorageClass (GP3) ────────────────────────────────────────────────────────

resource "kubernetes_storage_class" "gp3_elasticsearch" {
  metadata {
    name = "gp3-elasticsearch"
    annotations = {
      "storageclass.kubernetes.io/is-default-class" = "false"
    }
  }

  storage_provisioner    = "ebs.csi.aws.com"
  reclaim_policy         = "Retain"
  volume_binding_mode    = "WaitForFirstConsumer"
  allow_volume_expansion = true

  parameters = {
    type      = "gp3"
    iops      = "6000"
    throughput = "250"
    encrypted = "true"
    kmsKeyId  = var.kms_key_arn
  }
}
