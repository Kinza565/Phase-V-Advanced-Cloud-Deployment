"""
Phase V Backend API - FastAPI application entry point.
Hugging Face Docker Space deployment.
"""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
import os

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    Handles startup and shutdown events.
    """
    # Startup
    logger.info("Starting Phase V Backend...")
    
    yield
    
    # Shutdown
    logger.info("Shutting down Phase V Backend...")


# Initialize FastAPI application
app = FastAPI(
    title="Phase V Backend",
    version="1.0.0",
    description="Advanced Cloud Deployment Backend",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
)


# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Root endpoint - returns {"Hello": "World!"}
@app.get("/", tags=["Health"])
async def root():
    """Root endpoint for health checks."""
    return {"Hello": "World!"}


@app.get("/health", tags=["Health"])
async def health_check():
    """Detailed health check endpoint."""
    return {
        "status": "healthy",
        "app": "Phase V Backend",
        "version": "1.0.0"
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 7860))
    uvicorn.run(
        "app:app",
        host="0.0.0.0",
        port=port,
        reload=False
    )
