"""FastAPI application factory following Clean Architecture."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
from starlette.responses import Response
import structlog

from src.infrastructure.config.dependency_injection import Container
from .controllers import event_log_controller, metrics_controller, health_controller
from .middleware.error_handler import ErrorHandlerMiddleware
from .middleware.logging import LoggingMiddleware
from .middleware.metrics import MetricsMiddleware

logger = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    """Application lifespan manager for startup and shutdown."""
    # Startup
    logger.info("Starting SalesforceLogs API")
    
    # Initialize DI container
    container = Container()
    container.config.from_env()
    await container.init_resources()
    
    # Store container in app state
    app.state.container = container
    
    # Wire dependencies
    container.wire(modules=[
        event_log_controller,
        metrics_controller,
        health_controller
    ])
    
    logger.info("API startup complete")
    
    yield
    
    # Shutdown
    logger.info("Shutting down SalesforceLogs API")
    await container.shutdown_resources()
    logger.info("API shutdown complete")


def create_app(
    title: str = "SalesforceLogs API",
    version: str = "3.0.0",
    environment: str = "development"
) -> FastAPI:
    """
    Create and configure FastAPI application.
    
    Args:
        title: API title
        version: API version
        environment: Environment name
        
    Returns:
        Configured FastAPI application
    """
    app = FastAPI(
        title=title,
        version=version,
        description="Clean Architecture implementation of SalesforceLogs processing system",
        lifespan=lifespan,
        docs_url="/api/docs" if environment != "production" else None,
        redoc_url="/api/redoc" if environment != "production" else None,
        openapi_url="/api/openapi.json" if environment != "production" else None
    )
    
    # Add CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if environment == "development" else ["https://salesforce.com"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    
    # Add custom middleware
    app.add_middleware(ErrorHandlerMiddleware)
    app.add_middleware(LoggingMiddleware)
    app.add_middleware(MetricsMiddleware)
    
    # Include routers
    app.include_router(
        health_controller.router,
        prefix="/api/v1",
        tags=["health"]
    )
    app.include_router(
        event_log_controller.router,
        prefix="/api/v1",
        tags=["event-logs"]
    )
    app.include_router(
        metrics_controller.router,
        prefix="/api/v1",
        tags=["metrics"]
    )
    
    # Prometheus metrics endpoint
    @app.get("/metrics", include_in_schema=False)
    async def prometheus_metrics():
        """Export metrics in Prometheus format."""
        return Response(
            content=generate_latest(),
            media_type=CONTENT_TYPE_LATEST
        )
    
    return app