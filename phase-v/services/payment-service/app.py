"""
Payment Service - Microservice for processing payments
Uses Dapr for pub/sub and service-to-service communication
Consumes order events from Kafka and publishes payment events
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
payments_created_total = Counter(
    'payments_created_total',
    'Total payments created',
    ['status']
)

payments_processed_total = Counter(
    'payments_processed_total',
    'Total payments processed',
    ['status', 'result']
)

orders_received_total = Counter(
    'orders_received_total',
    'Total orders received from topic',
    ['status']
)

# Gauges for current state
active_payments = Gauge(
    'active_payments',
    'Number of active payments being processed'
)

payment_total_amount = Gauge(
    'payment_total_amount',
    'Total amount of all payments',
    ['currency', 'status']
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

# Payment processing duration
payment_processing_duration_seconds = Histogram(
    'payment_processing_duration_seconds',
    'Payment processing duration in seconds',
    buckets=(0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0)
)

# Initialize FastAPI app
app = FastAPI(
    title="Payment Service",
    description="Payment processing microservice with Dapr integration",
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

class PaymentMethod(BaseModel):
    """Payment method model"""
    type: str
    last_four: Optional[str] = None
    card_brand: Optional[str] = None


class PaymentCreate(BaseModel):
    """Payment creation request model"""
    order_id: str
    customer_id: str
    amount: float = Field(gt=0)
    currency: str = "USD"
    payment_method: PaymentMethod


class Payment(BaseModel):
    """Payment model"""
    payment_id: str
    order_id: str
    customer_id: str
    amount: float
    currency: str
    status: str = "pending"
    payment_method: PaymentMethod
    transaction_id: Optional[str] = None
    created_at: str
    updated_at: str


class PaymentEvent(BaseModel):
    """Payment event for Kafka/Dapr pub/sub"""
    event_type: str
    payment_id: str
    order_id: str
    customer_id: str
    amount: float
    status: str
    timestamp: str


# ==================== CONFIGURATION ====================

DAPR_PUBSUB_NAME = os.getenv("DAPR_PUBSUB_NAME", "kafka-pubsub")
DAPR_STATE_STORE = os.getenv("DAPR_STATE_STORE", "statestore")
KAFKA_TOPIC_PAYMENTS = os.getenv("KAFKA_TOPIC_PAYMENTS", "payments")

# In-memory storage
payments_db: Dict[str, Payment] = {}

# ==================== DAPR HELPERS ====================

def publish_payment_event(event_type: str, payment: Payment) -> bool:
    """Publish payment event to Dapr pub/sub (Kafka backend)"""
    try:
        event = PaymentEvent(
            event_type=event_type,
            payment_id=payment.payment_id,
            order_id=payment.order_id,
            customer_id=payment.customer_id,
            amount=payment.amount,
            status=payment.status,
            timestamp=datetime.utcnow().isoformat()
        )
        
        with DaprClient() as dapr_client:
            dapr_client.publish_event(
                pubsub_name=DAPR_PUBSUB_NAME,
                topic_name=KAFKA_TOPIC_PAYMENTS,
                data=event.model_dump_json(),
                data_type='json'
            )
        
        logger.info(f"Published {event_type} event for payment {payment.payment_id}")
        kafka_events_published.labels(topic=KAFKA_TOPIC_PAYMENTS, status='success').inc()
        return True
    except Exception as e:
        logger.error(f"Failed to publish payment event: {e}")
        kafka_events_published.labels(topic=KAFKA_TOPIC_PAYMENTS, status='error').inc()
        return False


async def save_payment_state(payment_id: str, payment: Payment) -> bool:
    """Save payment to Dapr state store"""
    try:
        with DaprClient() as dapr_client:
            dapr_client.save_state(
                store_name=DAPR_STATE_STORE,
                key=f"payment/{payment_id}",
                value=payment.model_dump_json()
            )
        logger.info(f"Saved payment {payment_id} to state store")
        dapr_state_operations.labels(operation='save', status='success').inc()
        return True
    except Exception as e:
        logger.error(f"Failed to save payment to state store: {e}")
        dapr_state_operations.labels(operation='save', status='error').inc()
        payments_db[payment_id] = payment
        return False


async def get_payment_state(payment_id: str) -> Optional[Payment]:
    """Get payment from Dapr state store"""
    try:
        with DaprClient() as dapr_client:
            result = dapr_client.get_state(
                store_name=DAPR_STATE_STORE,
                key=f"payment/{payment_id}"
            )
            if result and result.data:
                data = json.loads(result.data)
                dapr_state_operations.labels(operation='get', status='success').inc()
                return Payment(**data)
    except Exception as e:
        logger.error(f"Failed to get payment from state store: {e}")
        dapr_state_operations.labels(operation='get', status='error').inc()
    return payments_db.get(payment_id)


# ==================== PAYMENT PROCESSING ====================

async def process_payment(payment: Payment) -> Payment:
    """Simulate payment processing"""
    import asyncio
    
    logger.info(f"Processing payment {payment.payment_id} for order {payment.order_id}")
    
    # Update metrics
    active_payments.inc()
    start_time = time()
    
    payment.status = "processing"
    payment.updated_at = datetime.utcnow().isoformat()
    
    await save_payment_state(payment.payment_id, payment)
    publish_payment_event("payment_created", payment)
    
    # Simulate payment gateway processing
    await asyncio.sleep(1)
    
    # Simulate successful payment (90% success rate for demo)
    import random
    if random.random() < 0.9:
        payment.status = "completed"
        payment.transaction_id = f"TXN-{uuid.uuid4().hex[:12].upper()}"
        logger.info(f"Payment {payment.payment_id} completed with transaction {payment.transaction_id}")
        payments_processed_total.labels(status='completed', result='success').inc()
    else:
        payment.status = "failed"
        logger.warning(f"Payment {payment.payment_id} failed")
        payments_processed_total.labels(status='failed', result='failure').inc()
    
    payment.updated_at = datetime.utcnow().isoformat()
    
    await save_payment_state(payment.payment_id, payment)
    
    if payment.status == "completed":
        publish_payment_event("payment_completed", payment)
    else:
        publish_payment_event("payment_failed", payment)
    
    # Update metrics
    active_payments.dec()
    payment_processing_duration_seconds.observe(time() - start_time)
    payment_total_amount.labels(currency=payment.currency, status=payment.status).set(
        sum(p.amount for p in payments_db.values() if p.status == payment.status)
    )
    
    return payment


# ==================== MIDDLEWARE FOR METRICS ====================

@app.middleware("http")
async def prometheus_metrics(request: Request, call_next):
    """Middleware to track request metrics"""
    start_time = time()
    
    response = await call_next(request)
    
    duration = time() - start_time
    http_request_duration_seconds.labels(
        method=request.method,
        endpoint=request.url.path
    ).observe(duration)
    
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
        "service": "payment-service",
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
        "service": "Payment Service",
        "description": "Payment processing microservice with Dapr and Kafka integration",
        "version": "1.0.0",
        "endpoints": {
            "health": "/health",
            "metrics": "/metrics",
            "payments": "/payments",
            "create_payment": "POST /payments",
            "webhook": "/dapr/subscribe"
        }
    }


@app.post("/payments", response_model=Payment)
async def create_payment(payment_create: PaymentCreate):
    """Create and process a new payment"""
    payment_id = f"PAY-{uuid.uuid4().hex[:8].upper()}"
    
    payment = Payment(
        payment_id=payment_id,
        order_id=payment_create.order_id,
        customer_id=payment_create.customer_id,
        amount=payment_create.amount,
        currency=payment_create.currency,
        status="pending",
        payment_method=payment_create.payment_method,
        created_at=datetime.utcnow().isoformat(),
        updated_at=datetime.utcnow().isoformat()
    )
    
    # Process payment asynchronously
    import asyncio
    asyncio.create_task(process_payment(payment))
    
    payments_created_total.labels(status='created').inc()
    active_payments.inc()
    
    logger.info(f"Created payment {payment_id} for order {payment_create.order_id}")
    return payment


@app.get("/payments", response_model=List[Payment])
async def list_payments():
    """List all payments"""
    return list(payments_db.values())


@app.get("/payments/{payment_id}", response_model=Payment)
async def get_payment(payment_id: str):
    """Get payment by ID"""
    payment = await get_payment_state(payment_id)
    if not payment:
        raise HTTPException(status_code=404, detail=f"Payment {payment_id} not found")
    return payment


@app.get("/payments/order/{order_id}", response_model=List[Payment])
async def get_payments_by_order(order_id: str):
    """Get all payments for a specific order"""
    all_payments = list(payments_db.values())
    order_payments = [p for p in all_payments if p.order_id == order_id]
    return order_payments


@app.post("/payments/{payment_id}/refund")
async def refund_payment(payment_id: str):
    """Refund a payment"""
    payment = await get_payment_state(payment_id)
    
    if not payment:
        raise HTTPException(status_code=404, detail=f"Payment {payment_id} not found")
    
    if payment.status != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"Cannot refund payment with status {payment.status}"
        )
    
    payment.status = "refunded"
    payment.updated_at = datetime.utcnow().isoformat()
    
    await save_payment_state(payment_id, payment)
    publish_payment_event("payment_refunded", payment)
    
    payments_processed_total.labels(status='refunded', result='success').inc()
    
    return {"payment_id": payment_id, "status": "refunded"}


# ==================== DAPR SUBSCRIPTION ====================

@app.post("/dapr/subscribe")
async def dapr_subscribe():
    """Dapr subscription endpoint - subscribes to order events"""
    return [
        {
            "pubsubname": DAPR_PUBSUB_NAME,
            "topic": "orders",
            "route": "/orders/receive"
        }
    ]


@app.post("/orders/receive")
async def receive_order_event(request: Request):
    """Endpoint to receive order events from order-service via Dapr"""
    try:
        body = await request.json()
        logger.info(f"Received order event: {body}")
        
        event_type = body.get("event_type")
        order_data = body.get("data", {})
        
        if event_type == "order_created":
            order_id = order_data.get("order_id")
            customer_id = order_data.get("customer_id")
            total_amount = order_data.get("total_amount", 0)
            
            if order_id and customer_id and total_amount > 0:
                payment_id = f"PAY-{uuid.uuid4().hex[:8].upper()}"
                
                payment = Payment(
                    payment_id=payment_id,
                    order_id=order_id,
                    customer_id=customer_id,
                    amount=total_amount,
                    currency="USD",
                    status="pending",
                    payment_method=PaymentMethod(type="card"),
                    created_at=datetime.utcnow().isoformat(),
                    updated_at=datetime.utcnow().isoformat()
                )
                
                payments_db[payment_id] = payment
                
                import asyncio
                asyncio.create_task(process_payment(payment))
                
                orders_received_total.labels(status='processed').inc()
                logger.info(f"Auto-created payment {payment_id} for order {order_id}")
        
        return {"status": "received"}
    except Exception as e:
        logger.error(f"Failed to process order event: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== MAIN ====================

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", "8002"))
    uvicorn.run("app:app", host="0.0.0.0", port=port, reload=False)
