# Zero-Trust Enterprise RAG Knowledge Assistant on Azure Kubernetes Service (AKS)

A production-grade, cloud-native Retrieval-Augmented Generation (RAG) platform engineered on Microsoft Azure. Provisioned declaratively with Terraform, packaged via Helm, and deployed through a zero-downtime GitHub Actions CI/CD pipeline, this system enables secure PDF ingestion, vector semantic search using Qdrant, and context-grounded answer synthesis powered by Google Gemini.
## Architecture Diagram

```mermaid
flowchart TB
    User([End User / Browser]) -->|HTTP :80| LB["Azure Standard Load Balancer<br/>&lt;Public-IP&gt;:80"]

    subgraph VNet["Azure VNet 10.0.0.0/16"]
        subgraph NSG["NSG: Allow 80 & 443 | Deny SSH/RDP"]
            subgraph Subnet["AKS Subnet 10.0.1.0/24 - Azure CNI"]
                SvcAPI["K8s Service: LoadBalancer<br/>NodePort :31963"]
                SvcQdrant["K8s Service: ClusterIP<br/>10.1.100.73:6333"]

                subgraph Node["AKS Worker Node VM"]
                    API["Pod: rag-api<br/>FastAPI :8000 - Non-Root"]
                    Qdrant["Pod: qdrant<br/>Vector DB :6333"]
                end
            end
        end
    end

    PVC[("Azure Managed Disk<br/>PersistentVolume")]
    ACR[("Azure Container Registry")]
    Secret["Kubernetes Secret<br/>GEMINI_API_KEY"]
    Gemini(["Google Gemini API"])

    LB --> SvcAPI --> API
    API --> SvcQdrant --> Qdrant
    Qdrant --- PVC
    Node -.->|Managed Identity AcrPull| ACR
    Secret -.->|Env Var Injection| API
    API -->|HTTPS Egress via LB| Gemini

```

## Core Tech Stack

• Cloud & Orchestration: Azure Kubernetes Service (AKS v1.36), Azure Virtual Network (Azure CNI), Azure Load Balancer
• Infrastructure as Code (IaC): Terraform (azurerm provider)
• Packaging & Release Management: Helm v3 (--wait --atomic rolling upgrades)
• Containerization & Registry: Multi-stage Docker (python:3.12-slim), Azure Container Registry (ACR)
• CI/CD Automation: GitHub Actions with immutable Git-SHA image tagging
• Application & AI Stack: Python, FastAPI, Uvicorn, Qdrant Vector Database, Google Gemini API

## Zero-Trust Security Architecture

This deployment enforces defense-in-depth across identity, networking, compute, and secrets management:


### Passwordless Image Pulls
	Disabled ACR admin credentials (admin_enabled = false) and assigned the least-privilege AcrPull RBAC role to the AKS Kubelet Managed Identity. Eliminates static registry passwords and enforces Entra ID authentication.
### Network Micro-Segmentation
	Deployed AKS inside a custom VNet (10.0.0.0/16) and dedicated subnet (10.0.1.0/24) protected by an explicit NSG permitting only ports 80 and 443.	Blocks direct SSH (22), RDP (3389), and unauthorized lateral traffic.
### Isolated Vector Database
	Exposed qdrant-service strictly as an internal ClusterIP (10.1.0.0/16) with zero external IP assignment.	Prevents external internet access to indexed document embeddings; accessible only via internal DNS or kubectl port-forward.
### Non-Root Container Hardening
	Built a multi-stage Docker image that strips build tools and runs Uvicorn under an unprivileged appuser.	Minimizes container escape blast radius and reduces image attack surface.
### Decoupled Secret Injection
	Stored GEMINI_API_KEY inside a Kubernetes Secret (gemini-secret) mounted as an environment variable at runtime.	Keeps API keys completely out of Git history, Docker images, and Helm charts.
### Scoped CI/CD Identity
	Configured GitHub Actions with a Service Principal scoped strictly to the target Resource Group (Contributor).	Follows least-privilege blast-radius containment across automation pipelines.

## Repository Structure
```text
enterprise-rag-aks/
├── .github/
│   └── workflows/
│       └── deploy-aks.yml        # Automated build, ACR push & atomic Helm upgrade
├── app/
│   ├── Dockerfile                # Multi-stage non-root Python 3.12 container build
│   ├── main.py                   # FastAPI endpoints (/health, /upload, /ask, /)
│   ├── rag_engine.py             # PDF chunking, Gemini embeddings & Qdrant search
│   └── requirements.txt          # Pinned Python dependencies
├── helm/
│   └── rag-stack/
│       ├── Chart.yaml            # Helm chart metadata
│       ├── values.yaml           # Configurable replicas, image tags & service ports
│       └── templates/
│           ├── qdrant.yaml       # Qdrant Deployment & private ClusterIP Service
│           └── rag-api.yaml      # FastAPI Deployment (probes) & LoadBalancer Service
├── terraform/
│   ├── main.tf                   # VNet, Subnet, NSG, ACR, AKS & AcrPull RBAC
│   ├── variables.tf              # Parameterized region, SKU & CIDR configurations
│   └── outputs.tf                # Cluster name, RG & ACR login server outputs
└── .gitignore                    # Excludes Terraform state, caches & local secrets
```