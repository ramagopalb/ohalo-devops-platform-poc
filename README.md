# Ohalo DevOps Platform POC

**Author:** Ram Gopal Reddy Basireddy
**GitHub:** https://github.com/ramagopalb
**Role:** Senior DevOps Engineer — Ohalo
**Platform:** https://github.com/ramagopalb/ohalo-devops-platform-poc

---

## Overview

This proof-of-concept demonstrates production-grade DevOps platform engineering for a data governance platform similar to Ohalo's **Data X-Ray** — an AI-driven unstructured data intelligence system running on containerised, horizontally scalable infrastructure across AWS, Azure, and customer self-hosted Kubernetes environments.

The POC covers:

1. **Multi-Cloud Kubernetes Infrastructure** — Terraform modules for AWS EKS and Azure AKS with Helm-based deployment of a containerised data pipeline (Elasticsearch, Redis, PostgreSQL)
2. **GitHub Actions CI/CD Platform** — Parallel security gates (Trivy/Snyk/Checkov), Docker BuildKit caching, canary Kubernetes deployment with Prometheus error-rate rollback gate and OPA compliance checks
3. **Full-Stack Observability** — Prometheus + Grafana + OpenTelemetry with Elasticsearch log correlation dashboards and SLO burn-rate alerting
4. **Self-Hosted Deployment Packaging** — Helm chart for customer on-prem/Kubernetes deployments with configurable backends (ARO/EKS/AKS)

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                   GitHub Actions CI/CD                          │
│  Lint → Trivy Scan → Checkov → OPA → Build → Test → Deploy    │
└────────────────────────────┬────────────────────────────────────┘
                             │
          ┌──────────────────┼──────────────────┐
          │                  │                  │
    ┌─────▼──────┐   ┌───────▼───────┐   ┌──────▼──────┐
    │  AWS EKS   │   │  Azure AKS    │   │ Self-Hosted │
    │  (Primary) │   │  (Secondary)  │   │ Kubernetes  │
    └─────┬──────┘   └───────┬───────┘   └──────┬──────┘
          └──────────────────┼──────────────────┘
                             │
          ┌──────────────────┼──────────────────┐
          │                  │                  │
   ┌──────▼──────┐  ┌────────▼──────┐  ┌───────▼──────┐
   │Elasticsearch│  │  PostgreSQL   │  │    Redis     │
   │ (Analytics) │  │  (Metadata)   │  │  (Caching)   │
   └─────────────┘  └───────────────┘  └──────────────┘
          │
   ┌──────▼──────────────────────────────────────────┐
   │         Observability Stack                      │
   │  Prometheus → Grafana → OTEL Collector → Loki   │
   └──────────────────────────────────────────────────┘
```

---

## Repository Structure

```
ohalo-devops-platform-poc/
├── README.md
├── terraform/
│   ├── modules/
│   │   ├── eks/               # AWS EKS cluster module
│   │   ├── aks/               # Azure AKS cluster module
│   │   └── elasticsearch/     # Elasticsearch on K8s module
│   └── terragrunt.hcl         # Root Terragrunt config
├── helm/
│   └── data-platform/         # Helm chart for data pipeline
│       ├── Chart.yaml
│       ├── values.yaml
│       └── templates/
│           ├── elasticsearch-deployment.yaml
│           ├── redis-deployment.yaml
│           ├── postgresql-deployment.yaml
│           ├── data-processor-deployment.yaml
│           └── hpa.yaml
├── .github/
│   └── workflows/
│       └── ci-cd.yml          # Full CI/CD pipeline
├── monitoring/
│   ├── prometheus-rules.yaml  # SLO alerting rules
│   └── grafana-dashboard.json # Data platform dashboard
├── scripts/
│   ├── deploy.sh              # Deployment orchestration
│   └── health_check.py        # Infrastructure health checker
└── tests/
    ├── conftest.py
    ├── test_terraform_modules.py
    ├── test_helm_chart.py
    ├── test_ci_cd_pipeline.py
    ├── test_observability.py
    ├── test_security.py
    └── test_self_hosted.py
```

---

## Key Features

### 1. Multi-Cloud Terraform Modules

- **AWS EKS**: Node groups with Spot + On-Demand mix, IRSA, cluster autoscaler, VPC CNI, Calico network policies
- **Azure AKS**: System + user node pools, Workload Identity, Azure CNI, ARO-compatible configurations
- **Elasticsearch**: Kubernetes Operator-based deployment with ILM policies, shard tuning, and cross-cluster replication stubs

### 2. CI/CD Pipeline (GitHub Actions)

- **Security gates**: Trivy container scanning, Snyk dependency audit, Checkov IaC scan — all parallel
- **OPA policy**: Terraform plan compliance check (required tags, encryption, public access)
- **Canary deployment**: Progressive traffic split with Prometheus error-rate gate — auto-rollback if error rate > 1%
- **BuildKit caching**: GitHub Actions cache for Docker layers — 55% pipeline speedup demonstrated

### 3. Observability

- **Prometheus rules**: SLO burn-rate alerting (data processing latency, pipeline error rate, Elasticsearch indexing lag)
- **Grafana dashboard**: Data X-Ray-style pipeline metrics (files scanned/sec, classification accuracy, indexing throughput)
- **OpenTelemetry**: Trace context propagation from data ingestion through classification to Elasticsearch write

### 4. Self-Hosted Deployment

- Helm chart with configurable `global.deploymentMode`: `saas` | `self-hosted`
- Air-gapped image list generation script
- ARO-compatible security contexts (no privileged containers, SCC-compatible)

---

## Running the Tests

```bash
pip install -r tests/requirements.txt
pytest tests/ -v --tb=short
```

Expected: **80+ test cases** covering Terraform module validation, Helm chart rendering, CI/CD pipeline logic, observability configuration, security controls, and self-hosted deployment packaging.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Cloud (Primary) | AWS (EKS, RDS, S3, VPC, IAM) |
| Cloud (Secondary) | Azure (AKS, Blob, Entra ID) |
| Container Orchestration | Kubernetes, Helm, Kustomize |
| IaC | Terraform, Terragrunt |
| CI/CD | GitHub Actions |
| Data Store | Elasticsearch, PostgreSQL, Redis |
| Observability | Prometheus, Grafana, OpenTelemetry, Loki |
| Security | Trivy, Snyk, Checkov, OPA |
| Scripting | Python, Bash |
