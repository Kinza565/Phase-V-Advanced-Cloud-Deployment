# Azure AKS Deployment Configuration
# Task: T114 - Azure AKS cluster setup

## Prerequisites
- Azure CLI installed
- kubectl installed
- Helm 3 installed

## Step 1: Login to Azure
```bash
az login
az account set --subscription <subscription-id>
```

## Step 2: Create Resource Group
```bash
az group create --name todo-app-rg --location eastus
```

## Step 3: Create AKS Cluster
```bash
# Create AKS cluster with 3 nodes
az aks create \
  --resource-group todo-app-rg \
  --name todo-app-aks \
  --node-count 3 \
  --node-vm-size Standard_DS2_v2 \
  --enable-managed-identity \
  --generate-ssh-keys

# Get credentials
az aks get-credentials --resource-group todo-app-rg --name todo-app-aks
```

## Step 4: Install Dapr on AKS
```bash
# Add Dapr to Kubernetes cluster
helm repo add dapr https://dapr.github.io/helm-charts
helm repo update
helm install dapr dapr/dapr \
  --namespace dapr-system \
  --create-namespace \
  --set global.ha.enabled=true
```

## Step 5: Create namespaces
```bash
kubectl create namespace todo-app-staging
kubectl create namespace todo-app-production
kubectl create namespace kafka
kubectl create namespace monitoring
```

## Step 6: Install Kafka (Azure Event Hubs alternative)
```bash
# Option 1: Kafka on AKS using Strimzi
helm repo add strimzi https://strimzi.io/charts/
helm install kafka strimzi/strimzi-kafka-operator -n kafka --create-namespace

# Option 2: Use Azure Event Hubs (recommended for production)
# Create Event Hubs namespace and Kafka topic via Azure Portal or CLI
az eventhubs namespace create \
  --name todo-app-kafka \
  --resource-group todo-app-rg \
  --sku Standard

az eventhubs kafka create \
  --resource-group todo-app-rg \
  --namespace-name todo-app-kafka \
  --name task-events
```

## Step 7: Deploy Application
```bash
# Update Helm dependencies
helm dependency update ./helm/todo-chatbot

# Deploy to staging
helm upgrade --install todo-chatbot ./helm/todo-chatbot \
  --namespace todo-app-staging \
  --create-namespace \
  --values ./helm/todo-chatbot/values-staging.yaml \
  --set global.imageRegistry=ghcr.io/<your-org> \
  --atomic \
  --timeout 10m \
  --wait
```

## Step 8: Deploy Dapr Components
```bash
# Apply Dapr components
kubectl apply -f dapr/components/ -n todo-app-staging
```

## Step 9: Verify Deployment
```bash
# Check pods
kubectl get pods -n todo-app-staging

# Check services
kubectl get svc -n todo-app-staging

# Get external IP
kubectl get svc -n todo-app-staging -l app=backend
```

## Environment Variables for AKS
Configure the following secrets:
```bash
# Database credentials
kubectl create secret generic database-credentials \
  --from-literal=username=taskai \
  --from-literal=password=<your-db-password> \
  --from-literal=connection-string="postgresql://taskai:<password>@<server>.postgres.database.azure.com:5432/taskai" \
  -n todo-app-staging

# Kafka/Event Hubs credentials
kubectl create secret generic kafka-credentials \
  --from-literal=bootstrap-servers=<your-event-hubs-namespace>.servicebus.windows.net:9093 \
  --from-literal=sasl-username=$ConnectionString \
  --from-literal=sasl-password=<your-event-hubs-connection-string> \
  -n todo-app-staging

# JWT secret
kubectl create secret generic jwt-secret \
  --from-literal=secret-key=<your-jwt-secret> \
  -n todo-app-staging
```

## Azure-specific annotations for services
Add to service YAML:
```yaml
annotations:
  service.beta.kubernetes.io/azure-load-balancer-internal: "true"
  service.beta.kubernetes.io/azure-load-balancer-health-probe-request-path: /health
```
