# DigitalOcean Kubernetes (DOKS) Cluster Setup

This document provides step-by-step instructions for setting up a DigitalOcean Kubernetes cluster for Phase V microservices deployment.

## Prerequisites

- DigitalOcean account with API access
- `doctl` CLI installed (https://docs.digitalocean.com/reference/doctl/how-to/install/)
- `kubectl` installed (https://kubernetes.io/docs/tasks/tools/)
- `helm` installed (https://helm.sh/docs/intro/install/)
- Docker installed locally

## Step 1: Install and Configure doctl

### Install doctl

**macOS (Homebrew):**
```bash
brew install doctl
```

**Linux:**
```bash
curl -sL https://github.com/digitalocean/doctl/releases/download/v1.104.0/doctl-1.104.0-linux-amd64.tar.gz | tar -xzv
sudo mv doctl /usr/local/bin/
```

**Windows:**
```powershell
winget install digitalocean.doctl
```

### Authenticate with DigitalOcean

```bash
# Create a Personal Access Token at:
# https://cloud.digitalocean.com/account/api/tokens

doctl auth init
# Enter your access token when prompted
```

### Verify Authentication

```bash
doctl account get
```

## Step 2: Create DOKS Cluster

### Option A: Using doctl (Recommended)

```bash
# Create a 3-node cluster with standard nodes
doctl kubernetes cluster create phase-v-cluster \
  --region nyc1 \
  --size s-4vcpu-8gb \
  --node-pool "name=worker-pool;size=s-4vcpu-8gb;count=3" \
  --wait
```

### Option B: Using Terraform

Create a file `terraform/main.tf`:

```hcl
provider "digitalocean" {
  token = var.do_token
}

variable "do_token" {
  description = "DigitalOcean API Token"
  type        = string
}

resource "digitalocean_kubernetes_cluster" "phase_v_cluster" {
  name        = "phase-v-cluster"
  region      = "nyc1"
  version     = "1.29"  # Use latest stable version
  auto_upgrade = true

  node_pool {
    name       = "default"
    size       = "s-4vcpu-8gb"
    node_count = 3
  }
}

output "kubeconfig" {
  value     = digitalocean_kubernetes_cluster.phase_v_cluster.kube_config[0].raw_config
  sensitive = true
}
```

Run Terraform:
```bash
cd terraform
terraform init
terraform apply -var-file="credentials.tfvars"
```

## Step 3: Configure kubectl

### Option A: Using doctl (Automatic)

```bash
# Save kubeconfig to default location
doctl kubernetes cluster kubeconfig save phase-v-cluster
```

### Option B: Manual Configuration

```bash
# Export kubeconfig from cluster
doctl kubernetes cluster kubeconfig show phase-v-cluster > ~/.kube/config
```

### Verify Connection

```bash
kubectl cluster-info
kubectl get nodes
```

Expected output:
```
NAME                  STATUS   ROLES    AGE   VERSION
pool-xxx-xxx-0        Ready    <none>   24s   v1.29.x
pool-xxx-xxx-1        Ready    <none>   24s   v1.29.x
pool-xxx-xxx-2        Ready    <none>   24s   v1.29.x
```

## Step 4: Create Namespaces

Apply the namespaces configuration:

```bash
kubectl apply -f infra/namespaces.yaml
```

Verify namespaces:
```bash
kubectl get namespaces

NAME              STATUS   AGE
default           Active   5m
dev               Active   1m
staging           Active   1m
prod              Active   1m
kube-node-lease   Active   5m
kube-public       Active   5m
kube-system       Active   5m
```

## Step 5: Install Helm Repositories

```bash
# Add required Helm repositories
helm repo add bitnami https://charts.bitnami.com/bitnami
helm repo add dapr https://dapr.github.io/helm-charts
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts

# Update local cache
helm repo update
```

## Step 6: Install Metrics Server (Optional but Recommended)

```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
```

## Step 7: Verify Cluster Readiness

```bash
# Check all system pods are running
kubectl get pods -n kube-system

# Check cluster resources
kubectl top nodes
```

## Step 8: Cluster Maintenance Commands

### Scale Node Pool

```bash
doctl kubernetes cluster node-pool resize phase-v-cluster --size s-4vcpu-8gb --count 5
```

### Upgrade Cluster

```bash
doctl kubernetes cluster upgrade phase-v-cluster
```

### Delete Cluster (When No Longer Needed)

```bash
doctl kubernetes cluster delete phase-v-cluster
```

## Next Steps

After cluster setup, proceed to:
1. [Deploy Kafka](./kafka-deployment.md)
2. [Install Dapr](./dapr-install.md)
3. [Deploy Microservices](./services/)

## Troubleshooting

### Connection Issues

```bash
# Regenerate kubeconfig
doctl kubernetes cluster kubeconfig save phase-v-cluster
```

### Pod Issues

```bash
# Check pod logs
kubectl logs <pod-name> -n <namespace>

# Describe pod for events
kubectl describe pod <pod-name> -n <namespace>
```

### Node Issues

```bash
# Check node conditions
kubectl get nodes -o wide
kubectl describe node <node-name>
```

## Environment Variables for CI/CD

Set these secrets in your GitHub repository:

| Variable | Description |
|----------|-------------|
| `DO_TOKEN` | DigitalOcean API Token |
| `DOKS_CLUSTER_NAME` | Name of your DOKS cluster |
| `DOKS_REGION` | Cluster region (e.g., nyc1) |
