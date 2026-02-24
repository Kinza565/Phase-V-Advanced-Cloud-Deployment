# Phase V: Advanced Cloud Deployment Architecture

## Overview

This document describes the architecture for Phase V of the microservices project, utilizing **DigitalOcean Kubernetes (DOKS)**, **Apache Kafka**, and **Dapr** for cloud-native deployment.

## System Architecture

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                         DigitalOcean Kubernetes (DOKS)                           │
│                                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────────────┐ │
│  │                        Dapr System Namespace                                 │ │
│  │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐      │ │
│  │  │  Operator   │  │  Placement  │  │  Sidecar    │  │   Sentry    │      │ │
│  │  │             │  │             │  │  Injector   │  │   (mTLS)    │      │ │
│  │  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘      │ │
│  └─────────────────────────────────────────────────────────────────────────────┘ │
│                                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────────────┐ │
│  │                           Redis Namespace                                    │ │
│  │  ┌─────────────────────────────────────────────────────────────────────┐   │ │
│  │  │                    Redis Cluster (State Store)                      │   │ │
│  │  │  ┌───────────┐  ┌───────────┐  ┌───────────┐                       │   │ │
│  │  │  │  Master   │  │  Replica  │  │  Replica  │   (Persistent)       │   │ │
│  │  │  └───────────┘  └───────────┘  └───────────┘                       │   │ │
│  │  │                    PV: 8Gi (do-block-storage)                         │   │ │
│  │  └─────────────────────────────────────────────────────────────────────┘   │ │
│  └─────────────────────────────────────────────────────────────────────────────┘ │
│                                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────────────┐ │
│  │                        Kafka Namespace (default)                             │ │
│  │  ┌─────────────────────────────────────────────────────────────────────┐   │ │
│  │  │                    Kafka Cluster                                      │   │ │
│  │  │  ┌───────────┐  ┌───────────┐  ┌───────────┐                       │   │ │
│  │  │  │ Broker 1  │  │ Broker 2  │  │ Broker 3  │  (Partitions)        │   │ │
│  │  │  └───────────┘  └───────────┘  └───────────┘                       │   │ │
│  │  └─────────────────────────────────────────────────────────────────────┘   │ │
│  │  Topics: orders, payments, order-events, payment-events                    │ │
│  └─────────────────────────────────────────────────────────────────────────────┘ │
│                                                                                   │
│  ┌─────────────────────────────────────────────────────────────────────────────┐ │
│  │              Application Namespaces (dev/staging/prod)                       │ │
│  │                                                                               │ │
│  │  ┌──────────────────────────────┐    ┌──────────────────────────────┐       │ │
│  │  │     Order Service            │    │     Payment Service         │       │ │
│  │  │  ┌────────────────────────┐  │    │  ┌────────────────────────┐  │       │ │
│  │  │  │ Pod                    │  │    │  │ Pod                    │  │       │ │
│  │  │  │ ┌──────┐ ┌──────────┐  │  │    │  │ ┌──────┐ ┌──────────┐  │  │       │ │
│  │  │  │ │ app   │ │ daprd    │  │  │    │  │ │ app   │ │ daprd    │  │  │       │ │
│  │  │  │ │ :8001 │ │ :3500    │  │  │    │  │ │ :8002 │ │ :3500    │  │  │       │ │
│  │  │  │ └──────┘ └──────────┘  │  │    │  │ └──────┘ └──────────┘  │  │       │ │
│  │  │  └────────────────────────┘  │    │  └────────────────────────┘  │       │ │
│  │  │  Resources: 512Mi, 500m     │    │  Resources: 512Mi, 500m     │       │ │
│  │  │  HPA: 2-10 replicas          │    │  HPA: 2-10 replicas         │       │ │
│  │  └──────────────────────────────┘    └──────────────────────────────┘       │ │
│  └─────────────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────────┘
```

## Components

### 1. DigitalOcean Kubernetes (DOKS)

- **Managed Kubernetes** service from DigitalOcean
- **Node Pool**: 3 nodes (s-4vcpu-8gb)
- **Kubernetes Version**: 1.29 (latest stable)
- **Features**: Auto-upgrades, load balancer integration, block storage

### 2. Apache Kafka

- **Purpose**: Event streaming and message broker
- **Deployment**: Bitnami Kafka Helm chart
- **Configuration**:
  - 3 partitions per topic
  - Replication factor: 1 (development)
  - Topics: `orders`, `payments`, `order-events`, `payment-events`
- **Access**: Internal Kubernetes service (`kafka-service.default.svc.cluster.local:9092`)

### 3. Redis (State Store)

- **Purpose**: Persistent state storage for microservices
- **Deployment**: Kubernetes Deployment with PersistentVolumeClaim
- **Storage**: 8Gi DigitalOcean Block Storage
- **Configuration**:
  - Persistence enabled (AOF + RDB)
  - Memory limit: 512Mi
  - HPA enabled (1-3 replicas)
- **Access**: `redis-service.redis.svc.cluster.local:6379`

### 4. Dapr (Distributed Application Runtime)

- **Purpose**: Service-to-service communication, pub/sub, state management
- **Components**:
  - **Operator**: Manages Dapr components
  - **Placement**: Service discovery
  - **Sidecar Injector**: Injects Dapr sidecar into pods
  - **Sentry**: mTLS for secure communication (optional)
- **Configuration**:
  - Pub/Sub: Kafka backend
  - State Store: Redis with persistent volume

### 5. Microservices

#### Order Service
- **Port**: 8001
- **Dapr App ID**: `order-service`
- **Responsibilities**:
  - Create and manage orders
  - Publish order events to Kafka
  - Subscribe to payment events
- **API Endpoints**:
  - `POST /orders` - Create order
  - `GET /orders` - List orders
  - `GET /orders/{id}` - Get order
  - `PUT /orders/{id}/status` - Update status
  - `/orders/receive` - Dapr subscription webhook

#### Payment Service
- **Port**: 8002
- **Dapr App ID**: `payment-service`
- **Responsibilities**:
  - Process payments
  - Subscribe to order events
  - Publish payment events
- **API Endpoints**:
  - `POST /payments` - Create payment
  - `GET /payments` - List payments
  - `GET /payments/{id}` - Get payment
  - `POST /payments/{id}/refund` - Refund payment

## Resource Configuration

### Order Service
```yaml
resources:
  requests:
    memory: "256Mi"
    cpu: "250m"
  limits:
    memory: "512Mi"
    cpu: "500m"

hpa:
  minReplicas: 2
  maxReplicas: 10
  targetCPUUtilization: 70
  targetMemoryUtilization: 80
```

### Payment Service
```yaml
resources:
  requests:
    memory: "256Mi"
    cpu: "250m"
  limits:
    memory: "512Mi"
    cpu: "500m"

hpa:
  minReplicas: 2
  maxReplicas: 10
  targetCPUUtilization: 70
  targetMemoryUtilization: 80
```

### Redis
```yaml
resources:
  requests:
    memory: "256Mi"
    cpu: "100m"
  limits:
    memory: "512Mi"
    cpu: "500m"

persistence:
  size: 8Gi
  storageClass: do-block-storage
```

## Data Flow

### Order Creation Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Client    │────►│   Order     │────►│    Dapr     │────►│   Kafka     │
│             │     │   Service   │     │   Sidecar   │     │   Topic     │
│             │     │             │     │             │     │  (orders)   │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                           │                                       │
                           │                                       ▼
                           │                               ┌─────────────┐
                           │                               │   Payment    │
                           │                               │   Service   │
                           │                               │  (subscriber)│
                           │                               └─────────────┘
                           ▼
                    ┌─────────────┐
                    │    Redis    │
                    │State Store  │
                    │  (PV: 8Gi)  │
                    └─────────────┘
```

### Payment Processing Flow

```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Order     │────►│   Payment   │────►│    Dapr     │────►│   Kafka     │
│   Event     │     │   Service   │     │   Sidecar   │     │   Topic     │
│ (from Kafka)│     │             │     │             │     │ (payments)  │
└─────────────┘     └─────────────┘     └─────────────┘     └─────────────┘
                           │                                       │
                           ▼                                       ▼
                    ┌─────────────┐                       ┌─────────────┐
                    │   Payment   │                       │    Order    │
                    │  Processor  │                       │   Service   │
                    │  (simulated)│                       │  (subscriber)
                    └─────────────┘                       └─────────────┘
```

## Secrets Management

### Kubernetes Secrets
- `redis-password` - Redis authentication
- `payment-service-secrets` - Payment gateway API keys
- `order-service-secrets` - Database connection
- `kafka-secret` - Kafka SASL credentials (production)
- `postgres-conn-string` - PostgreSQL connection (production)

### Usage in Deployments
```yaml
env:
  - name: REDIS_PASSWORD
    valueFrom:
      secretKeyRef:
        name: redis-password
        key: password
```

## Network Policies

### Development
- Allow all ingress/egress within namespace
- Allow egress to Kafka (port 9092)
- Allow egress to Dapr system (ports 80, 443)

### Production
- Restrict ingress to ingress-nginx namespace
- Allow specific service-to-service communication
- Enable mTLS via Dapr Sentry

## Monitoring

### Metrics
- **Prometheus**: Metrics collection on port 9090
- **ServiceMonitors**: Redis, Kafka, Order Service, Payment Service

### Dashboards
- Grafana dashboards for:
  - Kafka consumer lag
  - Redis memory usage
  - Service request rates
  - Error rates
  - HPA triggers

### Logging
- **Loki**: Log aggregation
- **Dapr Dashboard**: Component inspection

### Tracing
- **OpenTelemetry**: Distributed tracing (optional)
- Dapr configuration for tracing enabled

### Alert Rules
- Service down / crash
- High latency (p95 > 1s)
- High error rate (>5%)
- Kafka consumer lag (>100 messages)
- Redis memory high (>80%)

## Deployment Environments

| Environment | Namespace | Replicas | Resources | Storage |
|-------------|-----------|----------|-----------|---------|
| Development | dev | 1 | 256Mi/250m | 8Gi |
| Staging | staging | 2 | 512Mi/500m | 8Gi |
| Production | prod | 3 | 1Gi/1cpu | 16Gi |

## Deployment Checklist

### Pre-deployment
- [ ] DigitalOcean account with API access
- [ ] `doctl`, `kubectl`, `helm` installed
- [ ] GitHub repository secrets configured:
  - [ ] `DO_TOKEN`
  - [ ] `DOCKER_USERNAME` (optional)
  - [ ] `DOCKER_PASSWORD` (optional)

### Infrastructure
- [ ] Create DOKS cluster
- [ ] Apply namespaces: `kubectl apply -f infra/namespaces.yaml`
- [ ] Deploy Redis: `kubectl apply -f infra/redis-deployment.yaml`
- [ ] Deploy Monitoring: `kubectl apply -f infra/monitoring-stack.yaml`
- [ ] Install Kafka: `helm install kafka bitnami/kafka`
- [ ] Install Dapr: `helm install dapr dapr/dapr`

### Dapr Components
- [ ] Deploy pub/sub: `kubectl apply -f dapr/components/kafka-pubsub.yaml`
- [ ] Deploy state store: `kubectl apply -f dapr/components/statestore.yaml`
- [ ] Deploy secrets: `kubectl apply -f dapr/components/secrets.yaml`
- [ ] Deploy subscriptions: `kubectl apply -f dapr/components/subscription-*.yaml`

### Services
- [ ] Build and push Docker images
- [ ] Deploy order-service: `kubectl apply -f services/order-service/`
- [ ] Deploy payment-service: `kubectl apply -f services/payment-service/`

### Verification
- [ ] Check pods: `kubectl get pods -n <namespace>`
- [ ] Check services: `kubectl get svc`
- [ ] Check Dapr sidecars: `kubectl get pods -o jsonpath='{.items[*].metadata.annotations.dapr\.io/sidecar-injected}'`
- [ ] Run health checks: `curl http://<service>/health`
- [ ] Test Prometheus metrics: `curl http://<service>/metrics`
- [ ] Test end-to-end flow:
  - [ ] Create order: `POST /orders`
  - [ ] Verify Kafka message: `kafka-console-consumer`
  - [ ] Verify payment created: `GET /payments`

### Monitoring
- [ ] Access Grafana: `kubectl port-forward -n monitoring svc/grafana 3000:3000`
- [ ] Verify Prometheus targets
- [ ] Verify Loki datasource
- [ ] Check alert rules in Prometheus

### Alerts Configuration (Optional)
- [ ] Configure Slack/Email webhook in Alertmanager
- [ ] Test alert notifications

## Next Steps

1. [Set up DOKS cluster](../infra/doks-cluster-setup.md)
2. [Deploy Redis](../infra/redis-deployment.yaml)
3. [Deploy Kafka](../infra/kafka-deployment.yaml)
4. [Install Dapr](../infra/dapr-install.yaml)
5. [Deploy microservices](../services/)
6. [Configure CI/CD](../ci-cd/github-actions.yml)
