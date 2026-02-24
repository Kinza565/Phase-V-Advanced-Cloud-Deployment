# Deployment Flow Documentation

## Table of Contents

1. [Overview](#overview)
2. [Development Flow](#development-flow)
3. [Continuous Integration](#continuous-integration)
4. [Continuous Deployment](#continuous-deployment)
5. [Rollback Procedures](#rollback-procedures)
6. [Environment Configuration](#environment-configuration)
7. [Verification Steps](#verification-steps)

---

## Overview

This document describes the deployment flow for TaskAI, from local development through production deployment.

### Deployment Pipeline

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Commit    │────►│    Build    │────►│   Deploy    │────►│  Verify     │
│   (Git)     │     │   (CI)      │     │   (CD)      │     │             │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                         │                                        │
                         │                                        ▼
                   ┌─────┴─────┐                           ┌─────────────┐
                   │  Docker   │                           │  Monitor    │
                   │  Images   │                           │  & Alert    │
                   └───────────┘                           └─────────────┘
```

---

## Development Flow

### Local Development with Docker Compose

```bash
# Start all services locally
docker-compose up -d

# Access the application
# Frontend: http://localhost:3000
# Backend: http://localhost:8000
# API Docs: http://localhost:8000/docs
```

### Local Development with Minikube

```bash
# Deploy to local Kubernetes
.\scripts\deploy-minikube.ps1 -OpenAIKey "sk-your-key"

# Verify deployment
.\scripts\verify-deployment.ps1
```

---

## Continuous Integration

### Build Pipeline (GitHub Actions)

The build pipeline is defined in [`.github/workflows/build.yaml`](.github/workflows/build.yaml).

#### Trigger Conditions

| Event | Action |
|-------|--------|
| Push to `main` | Build all services |
| Push to `develop` | Build changed services |
| PR to `main` | Build changed services |
| Workflow dispatch | Build selected services |

#### Build Jobs

1. **detect-changes**: Identifies which services changed
2. **build-backend**: Builds FastAPI backend image
3. **build-frontend**: Builds Next.js frontend image
4. **build-notification-service**: Builds notification service image
5. **build-recurring-service**: Builds recurring service image
6. **summary**: Reports build results

#### Image Tags

| Tag | Description |
|-----|-------------|
| `sha-{commit-sha}` | Unique tag for each commit |
| `latest` | Latest build on main branch |
| `main` | Tag for main branch |
| `develop` | Tag for develop branch |

---

## Continuous Deployment

### Deploy Pipeline (GitHub Actions)

The deployment pipeline is defined in [`.github/workflows/deploy.yaml`](.github/workflows/deploy.yaml).

### Environments

#### Staging Deployment

**Trigger**: Push to `main` branch

```yaml
# Automatic deployment on main branch push
on:
  push:
    branches:
      - main
```

**Steps**:
1. Checkout code
2. Setup Helm and kubectl
3. Configure Kubernetes context (staging)
4. Update Helm dependencies
5. Deploy with `helm upgrade --install`
6. Verify rollout status
7. Send Slack notification

**Configuration**: [`helm/todo-chatbot/values-staging.yaml`](helm/todo-chatbot/values-staging.yaml)

#### Production Deployment

**Trigger**: Version tag push (`v*.*.*`)

```yaml
# Manual deployment or version tag
on:
  push:
    tags:
      - 'v*.*.*'
  workflow_dispatch:
    inputs:
      environment:
        type: choice
        options:
          - production
```

**Steps**:
1. Extract version from tag
2. All staging steps
3. Additional verification
4. Enhanced monitoring

**Configuration**: [`helm/todo-chatbot/values-production.yaml`](helm/todo-chatbot/values-production.yaml)

### Deployment Workflow

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                        DEPLOYMENT WORKFLOW                                  │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  1. Build Phase                                                             │
│     ├── Checkout code                                                       │
│     ├── Run tests                                                           │
│     ├── Build Docker images                                                 │
│     └── Push to registry (GHCR)                                            │
│                                                                             │
│  2. Deploy Phase                                                            │
│     ├── Update Helm dependencies                                            │
│     ├── Apply Dapr components                                              │
│     ├── Apply Kubernetes resources                                         │
│     └── Helm upgrade (--atomic --wait)                                     │
│                                                                             │
│  3. Verify Phase                                                            │
│     ├── kubectl rollout status                                              │
│     ├── Health check endpoints                                              │
│     └── Smoke tests                                                         │
│                                                                             │
│  4. Notify Phase                                                            │
│     ├── Slack success notification                                         │
│     └── Create deployment record                                            │
│                                                                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Rollback Procedures

### Manual Rollback

Use the rollback workflow ([`.github/workflows/rollback.yaml`](.github/workflows/rollback.yaml)):

1. Navigate to Actions → Rollback Deployment
2. Select environment (staging/production)
3. Provide reason for rollback
4. Optionally specify target version
5. Click "Run workflow"

### Helm Rollback

```bash
# List release history
helm history todo-chatbot -n todo-app-production

# Rollback to previous revision
helm rollback todo-chatbot -n todo-app-production

# Rollback to specific revision
helm rollback todo-chatbot 3 -n todo-app-production

# Verify rollback
kubectl rollout status deployment/todo-chatbot-backend -n todo-app-production
```

### Automatic Rollback

The deployment uses Helm's `--atomic` flag, which automatically rolls back on failure:

```bash
helm upgrade --install todo-chatbot . \
  --atomic \
  --timeout 10m \
  --wait
```

---

## Environment Configuration

### Development

```bash
# values.yaml (development)
global:
  imageRegistry: ""
  
backend:
  replicaCount: 1
  image:
    tag: "latest"
  service:
    type: NodePort
    
frontend:
  replicaCount: 1
  image:
    tag: "latest"
  service:
    type: NodePort
```

### Staging

```bash
# values-staging.yaml
global:
  imageRegistry: "ghcr.io/username"
  
backend:
  replicaCount: 2
  autoscaling:
    enabled: true
    minReplicas: 2
    maxReplicas: 5
    
frontend:
  replicaCount: 2
  
dapr:
  enabled: true
```

### Production

```bash
# values-production.yaml
global:
  imageRegistry: "ghcr.io/username"
  
backend:
  replicaCount: 3
  autoscaling:
    enabled: true
    minReplicas: 3
    maxReplicas: 10
    
frontend:
  replicaCount: 3
  
dapr:
  enabled: true
  
ingress:
  enabled: true
  className: "nginx"
  tls:
    - secretName: "todo-app-tls"
      hosts:
        - "todo-app.example.com"
```

---

## Verification Steps

### 1. Pod Health Check

```bash
# Check pod status
kubectl get pods -n todo-app

# Expected output:
# NAME                                     READY   STATUS    RESTARTS   AGE
# todo-chatbot-backend-xxxxx              2/2     Running   0          5m
# todo-chatbot-frontend-xxxxx            2/2     Running   0          5m
# todo-chatbot-notification-service-xxxxx 2/2     Running   0          5m
# todo-chatbot-recurring-service-xxxxx    2/2     Running   0          5m
```

### 2. Service Endpoints

```bash
# Check services
kubectl get svc -n todo-app

# Test endpoint
curl http://<service>:<port>/health
```

### 3. Dapr Components

```bash
# Check Dapr components
kubectl get components -n todo-app

# Check Dapr sidecars
kubectl get pods -n todo-app -l=dapr.io/app
```

### 4. Database Connectivity

```bash
# Check PostgreSQL connection
kubectl exec -it <backend-pod> -n todo-app -- python -c "
from core.database import engine
print(engine.url)
"
```

### 5. Kafka Topics

```bash
# List Kafka topics
kubectl kafka topics list -n kafka

# View messages
kubectl kafka console-consumer topic task-events -n kafka --from-beginning
```

### 6. Application Logs

```bash
# Backend logs
kubectl logs -f deployment/todo-chatbot-backend -n todo-app

# Frontend logs
kubectl logs -f deployment/todo-chatbot-frontend -n todo-app

# Dapr sidecar logs
kubectl logs <pod-name> -c daprd -n todo-app
```

### 7. Monitoring

```bash
# Access Prometheus
kubectl port-forward svc/prometheus 9090:9090 -n monitoring

# Access Grafana
kubectl port-forward svc/grafana 3000:3000 -n monitoring
# Default credentials: admin/admin
```

---

## Troubleshooting

### Deployment Stuck in Pending

```bash
# Check pending pods
kubectl get pods -n todo-app --field-selector=status.phase=Pending

# Describe pod for events
kubectl describe pod <pod-name> -n todo-app
```

### ImagePullBackOff

```bash
# Check image exists
docker pull ghcr.io/username/todo-chatbot/backend:latest

# Check secret
kubectl get secret -n todo-app | grep docker
```

### CrashLoopBackOff

```bash
# Check pod logs
kubectl logs <pod-name> -n todo-app

# Check previous logs
kubectl logs <pod-name> -n todo-app --previous
```

### Helm Release Failed

```bash
# Check Helm release status
helm status todo-chatbot -n todo-app

# Get Helm release history
helm history todo-chatbot -n todo-app

# Get last failed release notes
helm get notes todo-chatbot -n todo-app
```
