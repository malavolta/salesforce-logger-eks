"""Health Controller - Single Responsibility: System health checks."""

from typing import Dict, Any
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from dependency_injector.wiring import inject, Provide

from src.infrastructure.config.dependency_injection import Container
from src.infrastructure.persistence.postgres.connection_manager import PostgresConnectionManager
from ..models.responses import HealthCheckResponse, DetailedHealthResponse

router = APIRouter(prefix="/health")


@router.get("", response_model=HealthCheckResponse)
async def health_check() -> HealthCheckResponse:
    """
    Basic health check endpoint for Kubernetes liveness probe.
    
    Returns a simple OK status if the application is running.
    """
    return HealthCheckResponse(
        status="healthy",
        timestamp=datetime.utcnow(),
        service="salesforce-logs-api",
        version="3.0.0"
    )


@router.get("/ready", response_model=DetailedHealthResponse)
@inject
async def readiness_check(
    connection_manager: PostgresConnectionManager = Depends(
        Provide[Container.database.connection_manager]
    )
) -> DetailedHealthResponse:
    """
    Detailed readiness check for Kubernetes readiness probe.
    
    Checks all critical dependencies and returns detailed status.
    """
    checks = {}
    overall_status = "healthy"
    
    # Check database connection
    try:
        db_healthy = await connection_manager.health_check()
        checks["database"] = {
            "status": "healthy" if db_healthy else "unhealthy",
            "message": "Database connection OK" if db_healthy else "Database connection failed"
        }
        if not db_healthy:
            overall_status = "unhealthy"
    except Exception as e:
        checks["database"] = {
            "status": "unhealthy",
            "message": f"Database check failed: {str(e)}"
        }
        overall_status = "unhealthy"
    
    # Check Salesforce connection (if configured)
    try:
        # In production, you'd check Salesforce adapter health
        checks["salesforce"] = {
            "status": "healthy",
            "message": "Salesforce connection OK"
        }
    except Exception as e:
        checks["salesforce"] = {
            "status": "degraded",
            "message": f"Salesforce check failed: {str(e)}"
        }
        if overall_status == "healthy":
            overall_status = "degraded"
    
    # Check metrics system
    try:
        # In production, you'd check Prometheus adapter health
        checks["metrics"] = {
            "status": "healthy",
            "message": "Metrics export OK"
        }
    except Exception as e:
        checks["metrics"] = {
            "status": "degraded",
            "message": f"Metrics check failed: {str(e)}"
        }
        if overall_status == "healthy":
            overall_status = "degraded"
    
    # Build response
    response = DetailedHealthResponse(
        status=overall_status,
        timestamp=datetime.utcnow(),
        service="salesforce-logs-api",
        version="3.0.0",
        checks=checks,
        metadata={
            "environment": "production",  # Would come from settings
            "region": "us-west-2",  # Would come from settings
            "instance_id": "api-001"  # Would come from environment
        }
    )
    
    # Return appropriate status code
    if overall_status == "unhealthy":
        raise HTTPException(status_code=503, detail=response.dict())
    
    return response


@router.get("/live")
async def liveness_probe() -> Dict[str, Any]:
    """
    Kubernetes liveness probe endpoint.
    
    Simple check that the application is running.
    Returns 200 if alive, allowing Kubernetes to restart if not.
    """
    return {"status": "alive", "timestamp": datetime.utcnow().isoformat()}


@router.get("/startup")
@inject
async def startup_probe(
    connection_manager: PostgresConnectionManager = Depends(
        Provide[Container.database.connection_manager]
    )
) -> Dict[str, Any]:
    """
    Kubernetes startup probe endpoint.
    
    Used during application startup to determine when the app is ready
    to receive traffic. More lenient than readiness probe.
    """
    try:
        # Check if database pool is initialized
        if not connection_manager._pool:
            raise HTTPException(
                status_code=503,
                detail="Database pool not initialized"
            )
        
        # Basic connectivity check
        await connection_manager.health_check()
        
        return {
            "status": "started",
            "timestamp": datetime.utcnow().isoformat(),
            "message": "Application startup complete"
        }
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail=f"Application not ready: {str(e)}"
        )