# TaskAI Architecture Documentation

## Table of Contents

1. [System Overview](#system-overview)
2. [Architecture Patterns](#architecture-patterns)
3. [Component Diagram](#component-diagram)
4. [Service Descriptions](#service-descriptions)
5. [Data Flow](#data-flow)
6. [Technology Stack](#technology-stack)
7. [Infrastructure](#infrastructure)
8. [Security](#security)
9. [Scalability](#scalability)

---

## System Overview

TaskAI is a modern, multi-user todo application featuring dual interfaces (Conversational and Graphical) built with a microservices architecture using Dapr for distributed application runtime and Kafka for event-driven communication.

### Key Features

- **Dual Interface**: CUI (ChatGPT-style) and GUI (Traditional forms)
- **Multi-User Isolation**: JWT-based authentication with user-scoped data
- **Event-Driven**: Kafka-based pub/sub for loose coupling
- **Cloud-Native**: Kubernetes deployment with Helm
- **Observable**: Prometheus metrics, Grafana dashboards, alerting

---

## Architecture Patterns

### 1. Microservices Architecture

The application is decomposed into four main services:

```
┌─────────────────────────────────────────────────────────────┐
│                     TaskAI Platform                         │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │   Frontend   │  │   Backend    │  │  Notification    │  │
│  │  (Next.js)  │◄─┤  (FastAPI)   │  │    Service       │  │
│  └──────────────┘  └──────┬───────┘  └────────┬─────────┘  │
│                           │                    │             │
│                    ┌──────┴───────┐  ┌────────┴────────┐    │
│                    │  Dapr Sidecar│  │  Dapr Sidecar  │    │
│                    │  (Service    │  │  (Pub/Sub)      │    │
│                    │  Invocation) │  └───────┬────────┘    │
│                    └──────────────┘          │             │
│                                              │             │
│                    ┌──────────────┐  ┌───────┴────────┐    │
│                    │  Recurring   │◄─┤    Kafka      │    │
│                    │   Service    │  │   (Events)    │    │
│                    └──────────────┘  └────────────────┘    │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

### 2. Event-Driven Architecture

Services communicate asynchronously via Kafka topics:

| Topic | Publisher | Subscriber | Purpose |
|-------|-----------|------------|---------|
| `task-events` | Backend | Recurring Service | Task lifecycle events |
| `reminders` | Backend | Notification Service | Reminder notifications |

### 3. Sidecar Pattern

Each service runs with a Dapr sidecar that handles:
- Service discovery
- Pub/sub messaging
- State management
- Secrets retrieval
- Distributed tracing

---

## Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              External Clients                                │
│                   (Web Browser, Mobile App, API Consumers)                  │
└──────────────────────────────┬──────────────────────────────────────────────┘
                               │
                               │ HTTPS
                               ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Kubernetes Ingress                                │
│                    (Azure AGIC / GKE Ingress / NGINX)                      │
└──────────────────────────────┬──────────────────────────────────────────────┘
                               │
               ┌───────────────┼───────────────┐
               │               │               │
               ▼               ▼               ▼
┌──────────────────┐ ┌─────────────────┐ ┌──────────────────────┐
│   Frontend       │ │    Backend      │ │   Supporting         │
│   Service        │ │    Service      │ │   Services          │
│   (Next.js)      │ │    (FastAPI)    │ │                      │
│   Port: 3000     │ │    Port: 8000   │ │  ┌────────────────┐ │
└────────┬─────────┘ └────────┬────────┘ │  │ Notification   │ │
         │                    │          │  │ Service       │ │
         │                    │ Pub/Sub │  │ Port: 8001    │ │
         │                    ▼          │  └───────┬────────┘ │
         │              ┌─────────┐      │          │         │
         │              │  Kafka  │◄─────┼──────────┼─────────┤
         │              │ Cluster │      │          │         │
         │              └────┬────┘      │  ┌───────▼────────┐ │
         │                   │           │  │ Recurring     │ │
         │                   │ Events    │  │ Service       │ │
         │                   ▼           │  │ Port: 8002    │ │
         │              ┌─────────┐      │  └───────────────┘ │
         │              │ Backend │      │                     │
         │              │ Service │──────┘                     │
         │              └────┬────┘                            │
         │                   │                                  │
         ▼                   ▼                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Data Layer                                         │
│  ┌──────────────┐  ┌────────────────┐  ┌──────────────────────────────┐  │
│  │ PostgreSQL    │  │ Dapr State     │  │ Redis Cache                  │  │
│  │ (User Data)   │  │ Store          │  │ (Session/Real-time)          │  │
│  └──────────────┘  └────────────────┘  └──────────────────────────────┘  │
│                                                                             │
│  ┌──────────────────────────────────────────────────────────────────────┐  │
│  │                        Dapr Components                                │  │
│  │  ┌──────────┐  ┌──────────┐  ┌──────────┐  ┌──────────────┐       │  │
│  │  │ Pub/Sub │  │  State   │  │ Secrets  │  │  Bindings    │       │  │
│  │  │ (Kafka) │  │ (PostgreSQL)│ │ (K8s)   │  │  (Cron)      │       │  │
│  │  └──────────┘  └──────────┘  └──────────┘  └──────────────┘       │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## Service Descriptions

### 1. Frontend Service

**Technology**: Next.js 16, TypeScript, Tailwind CSS

**Responsibilities**:
- Serve the web application (CUI and GUI modes)
- Handle user authentication flow
- Make API calls to backend service

**Ports**: 3000 (HTTP), 3443 (HTTPS)

**Dapr Configuration**:
- App ID: `todo-chatbot-frontend`
- No Dapr sidecar (direct HTTP to backend)

### 2. Backend Service

**Technology**: FastAPI, Python 3.11, SQLModel

**Responsibilities**:
- REST API for task management
- User authentication and authorization
- Database operations (PostgreSQL)
- Event publishing to Kafka
- AI agent integration for CUI mode

**Ports**: 8000 (HTTP), 8443 (HTTPS)

**Dapr Configuration**:
- App ID: `todo-chatbot-backend`
- Sidecar port: 3500
- Pub/Sub: `kafka-pubsub`
- State Store: `statestore`

**API Endpoints**:
- `POST /api/auth/register` - User registration
- `POST /api/auth/login` - User login
- `GET /api/tasks` - List tasks with filters
- `POST /api/tasks` - Create task
- `GET/POST /api/chat/chat` - Chat with AI agent

### 3. Notification Service

**Technology**: FastAPI, Python 3.11

**Responsibilities**:
- Receive reminder events from Kafka
- Send notifications (email, SMS, push)
- Handle notification preferences

**Ports**: 8001 (HTTP)

**Dapr Configuration**:
- App ID: `todo-chatbot-notification-service`
- Subscribes to: `reminders` topic
- Pub/Sub: `kafka-pubsub`

### 4. Recurring Service

**Technology**: FastAPI, Python 3.11

**Responsibilities**:
- Process task completion events
- Calculate next due date for recurring tasks
- Create new task instances

**Ports**: 8002 (HTTP)

**Dapr Configuration**:
- App ID: `todo-chatbot-recurring-service`
- Subscribes to: `task-events` topic
- Pub/Sub: `kafka-pubsub`

---

## Data Flow

### 1. Task Creation Flow

```
User → Frontend → Backend API → PostgreSQL → Event Publisher → Kafka → (no subscriber)
```

1. User submits task via CUI or GUI
2. Frontend sends POST to Backend
3. Backend validates and stores in PostgreSQL
4. Backend publishes `task.created` event to Kafka

### 2. Recurring Task Flow

```
User → Frontend → Backend → Kafka → Recurring Service → Backend API → PostgreSQL
```

1. User creates recurring task (daily/weekly/monthly)
2. Task stored with recurrence pattern
3. User completes task
4. Backend publishes `task.completed` event
5. Recurring Service receives event
6. Service calculates next due date
7. Service calls Backend API to create next occurrence

### 3. Reminder Flow

```
User → Frontend → Backend → Cron Job → Kafka → Notification Service → External Service
```

1. User sets reminder on task
2. Backend stores reminder time
3. Cron job (Dapr binding) triggers every minute
4. Backend checks for due reminders
5. Backend publishes `reminder.due` event
6. Notification Service receives event
7. Service sends notification (email/SMS/push)

---

## Technology Stack

### Application Layer

| Component | Technology | Version |
|-----------|------------|---------|
| Frontend Framework | Next.js | 16.x |
| UI Components | shadcn/ui | latest |
| Styling | Tailwind CSS | 4.x |
| Backend Framework | FastAPI | 0.125+ |
| ORM | SQLModel | 0.0.14+ |
| Authentication | JWT (python-jose) | latest |
| AI | OpenAI Agents SDK | latest |

### Infrastructure Layer

| Component | Technology | Version |
|-----------|------------|---------|
| Container Runtime | Docker | 24.x |
| Orchestration | Kubernetes | 1.28+ |
| Package Manager | Helm | 3.13+ |
| Service Mesh | Dapr | 1.12+ |
| Message Queue | Kafka (Strimzi/Redpanda) | latest |
| Database | PostgreSQL | 15+ |
| Cache | Redis | 7.x |

### Observability

| Component | Technology | Purpose |
|-----------|------------|---------|
| Metrics | Prometheus | Time-series data |
| Dashboards | Grafana | Visualization |
| Alerting | AlertManager | Notification |
| Logging | Loki / ELK | Log aggregation |
| Tracing | Jaeger | Distributed tracing |

---

## Infrastructure

### Kubernetes Deployment

The application can be deployed to:
- **Minikube**: Local development
- **AKS**: Azure Kubernetes Service
- **GKE**: Google Kubernetes Engine
- **EKS**: Amazon Elastic Kubernetes Service

### Dapr Components

| Component | Type | Purpose |
|-----------|------|---------|
| `kafka-pubsub` | Pub/Sub | Event-driven messaging |
| `statestore` | State | Distributed state storage |
| `kubernetes-secrets` | Secret Store | Secrets management |
| `reminder-cron-binding` | Cron Binding | Scheduled reminder checks |
| `recurring-task-cron-binding` | Cron Binding | Scheduled recurring task checks |

---

## Security

### Authentication
- JWT-based authentication with 24-hour expiration
- Bcrypt password hashing (cost factor 12)
- Token refresh mechanism

### Authorization
- User-scoped data isolation at database level
- API-level authorization checks

### Secrets Management
- Kubernetes secrets for local deployment
- Azure Key Vault / GCP Secret Manager for cloud
- Dapr secret store integration

### Network Security
- TLS/SSL for all external traffic
- Internal service communication via Dapr mTLS
- Network policies for pod-to-pod communication

---

## Scalability

### Horizontal Scaling
- Kubernetes HPA (Horizontal Pod Autoscaler) for all services
- Scale based on CPU/memory metrics
- Kafka consumer group scaling

### Vertical Scaling
- Configurable resource limits/requests
- Database connection pooling

### Data Scaling
- Read replicas for PostgreSQL
- Redis caching for frequent queries
- Kafka topic partitioning

---

## Deployment Configurations

### Development
- Single-node Kubernetes (Minikube)
- In-cluster PostgreSQL and Kafka
- Debug logging

### Staging
- Multi-node Kubernetes
- Cloud-managed Kafka (Redpanda Cloud)
- Production-like configuration

### Production
- High-availability Kubernetes cluster
- Managed database services
- Monitoring and alerting enabled
- Auto-scaling configured
