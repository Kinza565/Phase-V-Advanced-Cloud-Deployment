# Deployment Flow - Phase V

This document provides step-by-step instructions for deploying the Phase V microservices to DigitalOcean Kubernetes.

## Prerequisites Checklist

- [ ] DigitalOcean account with API access
- [ ] `doctl`, `kubectl`, and `helm` installed locally
- [ ] Docker Hub or container registry account
- [ ] GitHub repository with CI/CD enabled
- [ ] GitHub secrets configured:
  - [ ] `DO_TOKEN`: DigitalOcean API token

## Quick Start

### 1. Create DOKS Cluster

```bash
# Authenticate with DigitalOcean
doctl auth init

# Create cluster
doctl kubernetes cluster create phase-v-cluster \
  --region nyc1 \
  --size s-4vcpu-8gb \
  --node-pool "name=worker-pool;size=s-4vcpu-8gb;count=3" \
  --wait

# Configure kubectl
doctl kubernetes cluster kubeconfig save phase-v-cluster
```

### 2. Deploy Namespaces

```bash
kubectl apply -f phase-v/infra/namespaces.yaml
```

Verify:
```bash
kubectl get namespaces
```

### 3. Deploy Redis (State Store)

```bash
# Deploy Redis with persistent volume
kubectl apply -f phase-v/infra/redis-deployment.yaml

# Verify Redis is running
kubectl get pods -n redis
kubectl get pvc -n redis
```

### 4. Deploy Kafka

```bash
# Add Helm repository
helm repo add bitnami https://charts.bitnami.com/bitnami
helm repo update

# Install Kafka
helm install kafka bitnami/kafka \
  --namespace default \
  --set persistence.size=8Gi \
  --set autoCreateTopicsEnable=false \
  --wait

# Verify Kafka
kubectl get pods -l app.kubernetes.io/name=kafka
```

### 5. Install Dapr

```bash
# Add Dapr Helm repository
helm repo add dapr https://dapr.github.io/helm-charts
helm repo update

# Install Dapr
helm install dapr dapr/dapr \
  --namespace dapr-system \
  --create-namespace \
  --set global.image.tag=1.13.0 \
  --wait

# Verify Dapr
kubectl get pods -n dapr-system
```

### 6. Deploy Dapr Components

```bash
# Deploy Kafka pub/sub component
kubectl apply -f phase-v/dapr/components/kafka-pubsub.yaml

# Deploy Redis state store
kubectl apply -f phase-v/dapr/components/statestore.yaml

# Deploy secrets
kubectl apply -f phase-v/dapr/components/secrets.yaml

# Deploy subscriptions
kubectl apply -f phase-v/dapr/components/subscription-order-events.yaml

# Verify components
kubectl get components -n dapr-components
```

### 7. Build and Push Docker Images

```bash
# Build order-service
docker build -t your-registry/order-service:latest phase-v/services/order-service/

# Build payment-service
docker build -t your-registry/payment-service:latest phase-v/services/payment-service/

# Push to registry
docker push your-registry/order-service:latest
docker push your-registry/payment-service:latest
```

### 8. Update Deployment Files

Edit `phase-v/services/order-service/deployment.yaml` and `phase-v/services/payment-service/deployment.yaml`:

```yaml
image: your-registry/order-service:latest  # Replace with your image
```

Or use sed:
```bash
sed -i 's|your-registry|ghcr.io/your-org|g' phase-v/services/*/deployment.yaml
```

### 9. Deploy Microservices

```bash
# Deploy order-service
kubectl apply -f phase-v/services/order-service/

# Deploy payment-service
kubectl apply -f phase-v/services/payment-service/
```

### 10. Verify Deployment

```bash
# Check pods
kubectl get pods -n default

# Check services
kubectl get svc

# Check Dapr sidecars
kubectl get pods -o jsonpath='{.items[*].metadata.annotations.dapr\.io/sidecar-injected}'

# View logs
kubectl logs -l app=order-service
kubectl logs -l app=payment-service
```

## Testing the Deployment

### Test 1: Health Check

```bash
# Port forward to order-service
kubectl port-forward svc/order-service 8001:80 &

# Test health endpoint
curl http://localhost:8001/health

# Test root endpoint
curl http://localhost:8001/
```

### Test 2: Create Order

```bash
curl -X POST http://localhost:8001/orders \
  -H "Content-Type: application/json" \
  -d '{
    "customer_id": "cust-123",
    "customer_email": "test@example.com",
    "items": [
      {
        "product_id": "prod-1",
        "product_name": "Widget",
        "quantity": 2,
        "unit_price": 19.99
      }
    ]
  }'
```

Expected response:
```json
{
  "order_id": "ORD-XXXXXXXX",
  "customer_id": "cust-123",
  "total_amount": 39.98,
  "status": "pending",
  ...
}
```

### Test 3: Verify Kafka Events

```bash
# List Kafka topics
kubectl exec -it kafka-0 -- kafka-topics.sh --list --bootstrap-server localhost:9092

# Consume orders topic
kubectl exec -it kafka-0 -- kafka-console-consumer.sh \
  --topic orders \
  --from-beginning \
  --bootstrap-server localhost:9092
```

### Test 4: Verify Payment Service

```bash
# Port forward to payment-service
kubectl port-forward svc/payment-service 8002:80 &

# Test health endpoint
curl http://localhost:8002/health

# List payments
curl http://localhost:8002/payments
```

### Test 5: Verify State Store (Redis)

```bash
# Check Redis
kubectl exec -it redis-master-0 -n redis -- redis-cli KEYS "statestore*"

# Check specific order
kubectl exec -it redis-master-0 -n redis -- redis-cli GET "statestore:order:ORD-XXXXXXXX"
```

### Test 6: End-to-End Flow

```bash
# 1. Create order
ORDER=$(curl -s -X POST http://localhost:8001/orders \
  -H "Content-Type: application/json" \
  -d '{"customer_id":"cust-1","customer_email":"test@example.com","items":[{"product_id":"p1","product_name":"Item","quantity":1,"price":10}]}')

ORDER_ID=$(echo $ORDER | jq -r '.order_id')
echo "Order ID: $ORDER_ID"

# 2. Wait for payment processing
sleep 5

# 3. Check order status
curl http://localhost:8001/orders/$ORDER_ID

# 4. Check payments
curl http://localhost:8002/payments
```

## CI/CD Deployment

### GitHub Actions Setup

1. Create GitHub repository secrets:
   - `DO_TOKEN`: DigitalOcean API token

2. Push code to trigger pipeline:
   ```bash
   git add .
   git commit -m "Deploy Phase V"
   git push origin main
   ```

### Manual CI/CD Run

```bash
# Deploy to dev
gh workflow run github-actions.yml -f environment=dev -f action=deploy

# Deploy to staging
gh workflow run github-actions.yml -f environment=staging -f action=deploy

# Deploy to prod
gh workflow run github-actions.yml -f environment=prod -f action=deploy

# Rollback prod
gh workflow run github-actions.yml -f environment=prod -f action=rollback
```

## Rollback Procedure

### Automatic Rollback (via CI/CD)

```bash
gh workflow run github-actions.yml -f environment=prod -f action=rollback
```

### Manual Rollback

```bash
# Rollback to previous version
kubectl rollout undo deployment/order-service -n prod
kubectl rollout undo deployment/payment-service -n prod

# Check rollout status
kubectl rollout status deployment/order-service -n prod
kubectl rollout status deployment/payment-service -n prod

# View rollout history
kubectl rollout history deployment/order-service -n prod
```

## Cleanup

```bash
# Delete microservices
kubectl delete -f phase-v/services/order-service/
kubectl delete -f phase-v/services/payment-service/

# Delete Dapr components
kubectl delete -f phase-v/dapr/components/

# Delete Redis
kubectl delete -f phase-v/infra/redis-deployment.yaml

# Delete Kafka
helm delete kafka

# Delete Dapr
helm delete dapr -n dapr-system

# Delete cluster (when done)
doctl kubernetes cluster delete phase-v-cluster
```

## Troubleshooting

### Common Issues

| Issue | Solution |
|-------|----------|
| Pods not starting | Check `kubectl describe pod <pod-name>` |
| Dapr sidecar not injected | Verify Dapr installation and annotations |
| Kafka connection failed | Check Kafka service and topics |
| Images not pulling | Verify registry credentials |
| Redis PVC stuck pending | Check storage class availability |
| State not persisting | Verify PVC bound and Redis config |

### Logs

```bash
# View order-service logs
kubectl logs -l app=order-service

# View payment-service logs
kubectl logs -l app=payment-service

# View Dapr sidecar logs
kubectl logs -l app=order-service -c daprd

# View Redis logs
kubectl logs -n redis -l app=redis
```

### Debug Mode

```bash
# Enable debug logging for Dapr
kubectl annotate pod <pod-name> dapr.io/log-level=debug

# Check Dapr configuration
kubectl get configurations.dapr.io -n dapr-system

# View Dapr component status
kubectl get components -n dapr-components -o wide
```

## Monitoring

### Access Dapr Dashboard

```bash
kubectl port-forward -n dapr-system svc/dapr-dashboard 8080:8080
# Open http://localhost:8080
```

### Prometheus Metrics

```bash
# Access Prometheus
kubectl port-forward svc/prometheus-server 9090:80
# Open http://localhost:9090
```

### Grafana Dashboards

```bash
# Access Grafana
kubectl port-forward svc/grafana 3000:80
# Default credentials: admin/admin
```

### Redis Monitoring

```bash
# Check Redis memory usage
kubectl exec -it redis-master-0 -n redis -- redis-cli INFO memory

# Monitor Redis connections
kubectl exec -it redis-master-0 -n redis -- redis-cli INFO clients
```

### Access Monitoring Stack

```bash
# Deploy monitoring stack
kubectl apply -f phase-v/infra/monitoring-stack.yaml

# Access Prometheus
kubectl port-forward -n monitoring svc/prometheus 9090:9090
# Open http://localhost:9090

# Access Grafana
kubectl port-forward -n monitoring svc/grafana 3000:3000
# Open http://localhost:3000 (admin/admin)

# Access Loki (for logs)
kubectl port-forward -n monitoring svc/loki 3100:3100
# Use http://localhost:3100 in Grafana as datasource
```

### Test Prometheus Metrics

```bash
# Test metrics endpoint on order-service
kubectl port-forward -n default svc/order-service 8001:80
curl http://localhost:8001/metrics

# Test metrics endpoint on payment-service
kubectl port-forward -n default svc/payment-service 8002:80
curl http://localhost:8002/metrics
```

### Verify Alert Rules

```bash
# Check Prometheus alerts
kubectl port-forward -n monitoring svc/prometheus 9090:9090
# Navigate to /rules in Prometheus UI

# Test alert trigger (simulate service down)
kubectl scale deployment order-service --replicas=0 -n default
```

## Deployment Checklist Summary

### Pre-deployment
- [ ] DOKS cluster created
- [ ] kubectl configured

### Infrastructure
- [ ] Namespaces applied
- [ ] Redis deployed with PVC
- [ ] Kafka installed via Helm
- [ ] Dapr installed via Helm

### Dapr Components
- [ ] Kafka pub/sub configured
- [ ] Redis state store configured
- [ ] Secrets applied
- [ ] Subscriptions created

### Services
- [ ] Docker images built
- [ ] order-service deployed
- [ ] payment-service deployed

### Verification
- [ ] All pods running
- [ ] Dapr sidecars injected
- [ ] Health checks passing
- [ ] End-to-end flow working

### Production
- [ ] CI/CD pipeline passing
- [ ] Smoke tests passing
- [ ] Monitoring configured
- [ ] Alerts configured
