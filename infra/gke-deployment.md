# Google GKE Deployment Configuration
# Task: T115 - Google GKE cluster setup

## Prerequisites
- gcloud CLI installed
- kubectl installed
- Helm 3 installed

## Step 1: Login to GCP
```bash
gcloud auth login
gcloud config set project <project-id>
```

## Step 2: Enable required APIs
```bash
gcloud services enable container.googleapis.com
gcloud services enable compute.googleapis.com
```

## Step 3: Create GKE Cluster
```bash
# Create regional cluster (recommended for production)
gcloud container clusters create todo-app-gke \
  --region us-central1 \
  --node-count 3 \
  --machine-type n2-standard-2 \
  --enable-ip-alias \
  --enable-network-policy \
  --enable-vertical-pod-autoscaling

# Get credentials
gcloud container clusters get-credentials todo-app-gke --region us-central1
```

## Step 4: Install Dapr on GKE
```bash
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

## Step 6: Install Kafka (Google Cloud Pub/Sub or Strimzi)
```bash
# Option 1: Kafka on GKE using Strimzi
helm repo add strimzi https://strimzi.io/charts/
helm install kafka strimzi/strimzi-kafka-operator -n kafka --create-namespace

# Option 2: Use Google Cloud Pub/Sub (recommended for GCP)
gcloud pubsub topics create task-events
gcloud pubsub topics create reminders

# Create service account for Pub/Sub
gcloud iam service-accounts create todo-app-pubsub \
  --display-name="Todo App Pub/Sub"

gcloud pubsub subscriptions create task-events-sub \
  --topic=task-events \
  --ack-deadline=60

# Grant Pub/Sub permissions
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member=serviceAccount:todo-app-pubsub@$PROJECT_ID.iam.gserviceaccount.com \
  --role=roles/pubsub.publisher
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

## Environment Variables for GKE
Configure the following secrets:
```bash
# Database credentials (Cloud SQL)
kubectl create secret generic database-credentials \
  --from-literal=username=taskai \
  --from-literal=password=<your-db-password> \
  --from-literal=connection-string="postgresql://taskai:<password>@/<instance>/taskai?host=/cloudsql/<project>:<region>:<instance>" \
  -n todo-app-staging

# Pub/Sub credentials
kubectl create secret generic pubsub-credentials \
  --from-literal=project-id=<your-gcp-project> \
  --from-literal=service-account-key=<base64-encoded-service-account-json> \
  -n todo-app-staging

# JWT secret
kubectl create secret generic jwt-secret \
  --from-literal=secret-key=<your-jwt-secret> \
  -n todo-app-staging
```

## GKE-specific configurations
For Cloud SQL proxy sidecar:
```yaml
# Add to deployment.yaml
containers:
- name: cloudsql-proxy
  image: gcr.io/cloudsql-docker/gce-proxy:1.33.2
  command:
    - /cloud_sql_proxy
    - -instances=<project>:<region>:<instance>=tcp:5432
    - -credential_file=/secrets/cloudsql/credentials.json
  volumeMounts:
    - name: cloudsql-credentials
      mountPath: /secrets/cloudsql
      readOnly: true
volumes:
- name: cloudsql-credentials
  secret:
    secretName: cloudsql-credentials
```

## GKE annotations for services
```yaml
annotations:
  cloud.google.com/load-balancer-type: "Internal"
  cloud.google.com/neg: '{"ingress": true}'
```

## Using Google Cloud Armor (security)
```bash
# Create security policy
gcloud compute security-policies create todo-app-security-policy

# Add rate limiting rules
gcloud compute security-policies rules create 1000 \
  --security-policy todo-app-security-policy \
  --expression "evaluatePredefinedExpr()" \
  --action "deny-403"
```
