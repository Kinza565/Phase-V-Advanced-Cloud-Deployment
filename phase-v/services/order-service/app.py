"""
Order Service - Microservice for managing orders
Uses Dapr for pub/sub and service-to-service communication
Kafka for event streaming
Includes Prometheus metrics for monitoring
"""

import os
import json
import uuid
import logging
from datetime import datetime
from typing import Optional, Dict, Any, List
from time import time

# FastAPI for REST endpoints
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, Field

# Prometheus metrics
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST

# Dapr SDK for service-to-service communication
from dapr import DaprClient
from dapr.clients.grpc.client import DaprClient as DaprGrpcClient

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ============================================
# Prometheus Metrics
# ============================================

# Request counters
http_requests_total = Counter(
    'http_requests_total',
    'Total HTTP requests',
    ['method', 'endpoint', 'status']
)

# Request latency histogram
http_request_duration_seconds = Histogram(
    'http_request_duration_seconds',
    'HTTP request latency in seconds',
    ['method', 'endpoint'],
    buckets=(0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
)

# Custom business metrics
orders_created_total = Counter(
    'orders_created_total',
    'Total orders created',
    ['status']
)

payments_received_total = Counter(
    'payments_received_total',
    'Total payments received from topic',
    ['status']
)

# Gauges for current state
active_orders = Gauge(
    'active_orders',
    'Number of active orders'
)

order_total_amount = Gauge(
    'order_total_amount',
    'Total amount of all orders',
    ['currency']
)

# Kafka/Dapr metrics
kafka_events_published = Counter(
    'kafka_events_published_total',
    'Total Kafka events published',
    ['topic', 'status']
)

dapr_state_operations = Counter(
    'dapr_state_operations_total',
    'Total Dapr state store operations',
    ['operation', 'status']
)

# Initialize FastAPI app
app = FastAPI(
    title="Order Service",
    description="Order management microservice with Dapr integration",
    version="1.0.0"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ==================== MODELS ====================

class OrderItem(BaseModel):
    """Order item model"""
    product_id: str
    product_name: str
    quantity: int = Field(gt=0)
    unit_price: float = Field(gt=0)


class OrderCreate(BaseModel):
    """Order creation request model"""
    customer_id: str
    customer_email: str
    items: List[OrderItem]
    notes: Optional[str] = None


class Order(BaseModel):
    """Order model"""
    order_id: str
    customer_id: str
    customer_email: str
    items: List[OrderItem]
    total_amount: float
    status: str = "pending"
    notes: Optional[str] = None
    created_at: str
    updated_at: str


class OrderEvent(BaseModel):
    """Order event for Kafka/Dapr pub/sub"""
    event_type: str
    order_id: str
    customer_id: str
    data: Dict[str, Any]
    timestamp: str


# ==================== CONFIGURATION ====================

DAPR_PUBSUB_NAME = os.getenv("DAPR_PUBSUB_NAME", "kafka-pubsub")
DAPR_STATE_STORE = os.getenv("DAPR_STATE_STORE", "statestore")
KAFKA_BOOTSTRAP_SERVERS = os.getenv("KAFKA_BOOTSTRAP_SERVERS", "kafka-service.default.svc.cluster.local:9092")
KAFKA_TOPIC_ORDERS = os.getenv("KAFKA_TOPIC_ORDERS", "orders")

# In-memory storage for demo
orders_db: Dict[str, Order] = {}

# ==================== DAPR HELPERS ====================

def publish_order_event(event_type: str, order: Order) -> bool:
    """Publish order event to Dapr pub/sub (Kafka backend)"""
    try:
        event = OrderEvent(
            event_type=event_type,
            order_id=order.order_id,
            customer_id=order.customer_id,
            data=order.model_dump(),
            timestamp=datetime.utcnow().isoformat()
        )
        
        with DaprClient() as dapr_client:
            dapr_client.publish_event(
                pubsub_name=DAPR_PUBSUB_NAME,
                topic_name=KAFKA_TOPIC_ORDERS,
                data=event.model_dump_json(),
                data_type='json'
            )
        
        logger.info(f"Published {event_type} event for order {order.order_id}")
        kafka_events_published.labels(topic=KAFKA_TOPIC_ORDERS, status='success').inc()
        return True
    except Exception as e:
        logger.error(f"Failed to publish order event: {e}")
        kafka_events_published.labels(topic=KAFKA_TOPIC_ORDERS, status='error').inc()
        return False


async def save_order_state(order_id: str, order: Order) -> bool:
    """Save order to Dapr state store"""
    try:
        with DaprClient() as dapr_client:
            dapr_client.save_state(
                store_name=DAPR_STATE_STORE,
                key=f"order/{order_id}",
                value=order.model_dump_json()
            )
        logger.info(f"Saved order {order_id} to state store")
        dapr_state_operations.labels(operation='save', status='success').inc()
        return True
    except Exception as e:
        logger.error(f"Failed to save order to state store: {e}")
        dapr_state_operations.labels(operation='save', status='error').inc()
        orders_db[order_id] = order
        return False


async def get_order_state(order_id: str) -> Optional[Order]:
    """Get order from Dapr state store"""
    try:
        with DaprClient() as dapr_client:
            result = dapr_client.get_state(
                store_name=DAPR_STATE_STORE,
                key=f"order/{order_id}"
            )
            if result and result.data:
                data = json.loads(result.data)
                dapr_state_operations.labels(operation='get', status='success').inc()
                return Order(**data)
    except Exception as e:
        logger.error(f"Failed to get order from state store: {e}")
        dapr_state_operations.labels(operation='get', status='error').inc()
    return orders_db.get(order_id)


# ==================== MIDDLEWARE FOR METRICS ====================

@app.middleware("http")
async def prometheus_metrics(request: Request, call_next):
    """Middleware to track request metrics"""
    start_time = time()
    
    response = await call_next(request)
    
    # Record request duration
    duration = time() - start_time
    http_request_duration_seconds.labels(
        method=request.method,
        endpoint=request.url.path
    ).observe(duration)
    
    # Record request count
    http_requests_total.labels(
        method=request.method,
        endpoint=request.url.path,
        status=str(response.status_code)
    ).inc()
    
    return response


# ==================== REST ENDPOINTS ====================

@app.get("/health")
async def health_check():
    """Health check endpoint"""
    return {
        "status": "healthy",
        "service": "order-service",
        "version": "1.0.0"
    }


@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint"""
    return Response(
        content=generate_latest(),
        media_type=CONTENT_TYPE_LATEST
    )


@app.get("/")
async def root():
    """Root endpoint"""
    return {
        "service": "Order Service",
        "description": "Order management microservice with Dapr and Kafka integration",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "metrics": "/metrics",
            "orders": "/orders",
            "create_order": "POST /orders"
        }
    }


@app.post("/orders", response_model=Order)
async def create_order(order_create: OrderCreate):
    """Create a new order and publish event to Kafka via Dapr"""
    order_id = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    total_amount = sum(item.quantity * item.unit_price for item in order_create.items)
    
    order = Order(
        order_id=order_id,
        customer_id=order_create.customer_id,
        customer_email=order_create.customer_email,
        items=order_create.items,
        total_amount=total_amount,
        status="pending",
        notes=order_create.notes,
        created_at=datetime.utcnow().isoformat(),
        updated_at=datetime.utcnow().isoformat()
    )
    
    # Save to state store
    await save_order_state(order_id, order)
    
    # Publish order created event to Kafka
    publish_order_event("order_created", order)
    
    # Update metrics
    orders_created_total.labels(status='created').inc()
    active_orders.set(len(orders_db))
    order_total_amount.labels(currency='USD').set(sum(o.total_amount for o in orders_db.values()))
    
    logger.info(f"Created order {order_id} for customer {order_create.customer_id}")
    return order


@app.get("/orders", response_model=List[Order])
async def list_orders():
    """List all orders"""
    return list(orders_db.values())


@app.get("/orders/{order_id}", response_model=Order)
async def get_order(order_id: str):
    """Get order by ID"""
    order = await get_order_state(order_id)
    if not order:
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found")
    return order


@app.put("/orders/{order_id}/status")
async def update_order_status(order_id: str, status: str):
    """Update order status"""
    valid_statuses = ["pending", "confirmed", "processing", "shipped", "delivered", "cancelled"]
    
    if status not in valid_statuses:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
        )
    
    order = await get_order_state(order_id)
    if not order:
        raise HTTPException(status_code=404, detail=f"Order {order_id} not found")
    
    order.status = status
    order.updated_at = datetime.utcnow().isoformat()
    
    await save_order_state(order_id, order)
    publish_order_event("order_updated", order)
    
    # Update metrics
    active_orders.set(len(orders_db))
    
    return {"order_id": order_id, "status": status}


# ==================== DAPR SUBSCRIPTION ====================

@app.post("/dapr/subscribe")
async def dapr_subscribe():
    """Dapr subscription endpoint"""
    return [
        {
            "pubsubname": DAPR_PUBSUB_NAME,
            "topic": "orders",
            "route": "/orders/receive"
        }
    ]


@app.post("/orders/receive")
async def receive_order_event(request: Request):
    """Endpoint to receive order events from other services"""
    try:
        body = await request.json()
        logger.info(f"Received event: {body}")
        
        event_type = body.get("event_type")
        
        if event_type == "payment_completed":
            order_id = body.get("order_id")
            logger.info(f"Payment completed for order {order_id}")
            payments_received_total.labels(status='completed').inc()
        
        return {"status": "received"}
    except Exception as e:
        logger.error(f"Failed to process event: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== MAIN ====================

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8001"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
