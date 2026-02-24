# Monitoring & Logging Stack Deployment
# Task: T116 - Prometheus, Grafana, AlertManager deployment

## Prerequisites
- Helm 3 installed
- kubectl configured

## Step 1: Add Helm repos
```bash
helm repo add prometheus-community https://prometheus-community.github.io/helm-charts
helm repo add grafana https://grafana.github.io/helm-charts
helm repo update
```

## Step 2: Create monitoring namespace
```bash
kubectl create namespace monitoring
```

## Step 3: Install Prometheus Stack
```bash
helm install prometheus prometheus-community/kube-prometheus-stack \
  --namespace monitoring \
  --create-namespace \
  --set prometheus.prometheusSpec.retention=15d \
  --set prometheus.prometheusSpec.storageSpec.volumeClaimTemplate.spec.resources.requests.storage=50Gi \
  --set grafana.persistence.enabled=true \
  --set grafana.persistence.size=10Gi
```

## Step 4: Install Dapr metrics
```bash
# Dapr exposes metrics on port 9090
kubectl apply -f - <<EOF
apiVersion: v1
kind: Service
metadata:
  name: dapr-metrics
  namespace: dapr-system
  labels:
    app: dapr-metrics
spec:
  ports:
    - port: 9090
      targetPort: 9090
      name: metrics
  selector:
    app: dapr-operator
EOF

# Add Dapr service monitor
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: ServiceMonitor
metadata:
  name: dapr-service-monitor
  namespace: monitoring
  labels:
    release: prometheus
spec:
  selector:
    matchLabels:
      app: dapr-metrics
  endpoints:
    - port: metrics
EOF
```

## Step 5: Configure Grafana Dashboards
```bash
# Import Dapr dashboard
kubectl apply -f - <<EOF
apiVersion: v1
kind: ConfigMap
metadata:
  name: dapr-dashboard
  namespace: monitoring
  labels:
    grafana_dashboard: "1"
data:
  dapr-dashboard.json: |
    {
      "dashboard": {
        "title": "Dapr Services",
        "panels": [
          {
            "title": "Service Invocation Latency",
            "type": "graph",
            "targets": [
              {
                "expr": "histogram_quantile(0.99, rate(dapr_service_invocation_latency_seconds_bucket[5m]))"
              }
            ]
          },
          {
            "title": "Pub/Sub Messages",
            "type": "graph",
            "targets": [
              {
                "expr": "rate(dapr_pubsub_messages_published_total[5m])"
              }
            ]
          },
          {
            "title": "State Store Operations",
            "type": "graph",
            "targets": [
              {
                "expr": "rate(dapr_state_store_operations_total[5m])"
              }
            ]
          }
        ]
      }
    }
EOF
```

## Step 6: Configure Alert Rules
```bash
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: PrometheusRule
metadata:
  name: dapr-alerts
  namespace: monitoring
spec:
  groups:
    - name: dapr
      rules:
        - alert: DaprSidecarDown
          expr: up{job="dapr-sidecar"} == 0
          for: 1m
          labels:
            severity: critical
          annotations:
            summary: "Dapr sidecar is down"
            description: "Dapr sidecar has been down for more than 1 minute"
        
        - alert: HighPubSubLatency
          expr: histogram_quantile(0.99, rate(dapr_pubsub_publish_latency_seconds_bucket[5m])) > 1
          for: 5m
          labels:
            severity: warning
          annotations:
            summary: "High Pub/Sub latency"
            description: "Pub/Sub publish latency is above 1 second"
        
        - alert: HighStateStoreErrors
          expr: rate(dapr_state_store_operations_total{success="false"}[5m]) > 0.1
          for: 5m
          labels:
            severity: warning
          annotations:
            summary: "High State Store error rate"
            description: "State store operations are failing"
        
        - alert: ServiceInvocationErrors
          expr: rate(dapr_service_invocation_total{success="false"}[5m]) > 0.05
          for: 5m
          labels:
            severity: warning
          annotations:
            summary: "High Service Invocation error rate"
            description: "Service invocation errors are increasing"
EOF
```

## Step 7: Configure AlertManager
```bash
kubectl apply -f - <<EOF
apiVersion: monitoring.coreos.com/v1
kind: AlertmanagerConfig
metadata:
  name: slack-alert-config
  namespace: monitoring
spec:
  receivers:
    - name: slack
      slackConfigs:
        - channel: "#alerts"
          sendResolved: true
          apiUrl:
            key: webhook-url
            name: alertmanager-secret
  route:
    groupBy: ['alertname']
    groupWait: 10s
    groupInterval: 10s
    repeatInterval: 1h
    receiver: slack
EOF

# Create secret for Slack webhook
kubectl create secret generic alertmanager-secret \
  --from-literal=webhook-url=<your-slack-webhook-url> \
  -n monitoring
```

## Step 8: Accessing Dashboards
```bash
# Port-forward to Grafana
kubectl port-forward -n monitoring svc/prometheus-grafana 3000:80

# Default credentials: admin / prom-operator

# Access Prometheus
kubectl port-forward -n monitoring svc/prometheus-prometheus 9090:9090
```

## Step 9: Application Metrics
Add to your application code:
```python
from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

app = FastAPI()

Instrumentator().instrument(app).expose(app)

# Custom metrics
from prometheus_client import Counter

task_operations = Counter('task_operations_total', 'Total task operations', ['operation', 'status'])
```

## Step 10: Logging with Loki
```bash
# Install Loki
helm install loki grafana/loki-stack \
  --namespace monitoring \
  --set loki.persistence.enabled=true

# Configure Promtail for application logs
kubectl apply -f - <<EOF
apiVersion: v1
kind: ConfigMap
metadata:
  name: promtail-config
  namespace: monitoring
data:
  promtail.yaml: |
    clients:
      - url: http://loki:3100/loki/api/v1/push
    scrape_configs:
      - job_name: applications
        static_configs:
          - targets:
              - localhost
            labels:
              job: todo-app
              namespace: todo-app-staging
              __path__: /var/log/pods/*/app/*.log
EOF
```

## Verification Commands
```bash
# Check Prometheus targets
kubectl get servicemonitors -n monitoring

# Check Prometheus rules
kubectl get prometheusrules -n monitoring

# Check pods
kubectl get pods -n monitoring

# View logs
kubectl logs -n monitoring -l app.kubernetes.io/name=prometheus
```
