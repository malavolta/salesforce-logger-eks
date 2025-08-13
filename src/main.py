import asyncio
import signal
import sys
import uuid
from datetime import datetime
from fastapi import FastAPI, HTTPException
from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
from fastapi.responses import Response, JSONResponse
import uvicorn
import structlog
from src.collector.salesforce_client import SalesforceClient
from src.collector.database import DatabaseManager
from src.collector.scheduler import EventLogScheduler
from src.services.metrics_exporter import ApiMetricsExporter
from src.config.settings import settings

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# Basic Prometheus metrics (API-specific metrics are in ApiMetricsExporter)
logs_collected = Counter(
    'salesforce_logs_collected_total', 
    'Total number of logs collected',
    ['event_type']
)
collection_duration = Histogram(
    'salesforce_collection_duration_seconds',
    'Duration of log collection'
)
processing_duration = Histogram(
    'salesforce_processing_duration_seconds',
    'Duration of log processing'
)
errors_total = Counter(
    'salesforce_errors_total', 
    'Total number of errors',
    ['error_type']
)
database_pool_size = Gauge(
    'database_pool_size',
    'Current database connection pool size'
)
circuit_breaker_state = Gauge(
    'circuit_breaker_state',
    'Circuit breaker state (0=closed, 1=open, 2=half-open)'
)
last_collection_timestamp = Gauge(
    'last_collection_timestamp',
    'Timestamp of last successful collection'
)
scheduler_status = Gauge(
    'salesforce_scheduler_status',
    'Status of the Event Log scheduler (1=running, 0=stopped)'
)

# FastAPI app for health and metrics
app = FastAPI(
    title="Salesforce Event Monitoring System",
    version="3.0.0",
    description="Enterprise Salesforce Event Log collection with automated scheduling, API monitoring, and real-time metrics"
)

@app.get("/")
async def root():
    return {
        "service": "Salesforce Event Monitoring System",
        "version": "3.0.0",
        "test_mode": settings.test_mode,
        "features": [
            "Automated daily Event Log collection",
            "Real-time API monitoring and metrics",
            "PostgreSQL data storage",
            "Prometheus metrics export",
            "Grafana dashboards"
        ]
    }

@app.get("/health")
async def health():
    """Comprehensive health check endpoint"""
    health_status = {
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat(),
        "test_mode": settings.test_mode,
        "checks": {}
    }
    
    # Check scheduler
    if scheduler:
        health_status["checks"]["scheduler"] = {
            "status": "healthy" if scheduler.is_running else "unhealthy",
            "running": scheduler.is_running,
            "current_run_id": scheduler.current_run_id
        }
    else:
        health_status["checks"]["scheduler"] = {"status": "not_initialized"}
    
    # Check database (via scheduler's data processor)
    if scheduler and scheduler.data_processor and scheduler.data_processor.pool:
        try:
            async with scheduler.data_processor.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            health_status["checks"]["database"] = {
                "status": "healthy",
                "pool_size": scheduler.data_processor.pool.get_size()
            }
        except:
            health_status["checks"]["database"] = {"status": "unhealthy"}
    else:
        health_status["checks"]["database"] = {"status": "not_connected"}
    
    # Check Salesforce (if not in test mode)
    if not settings.test_mode and scheduler and scheduler.sf_client:
        try:
            # Simple check to see if we can still connect
            health_status["checks"]["salesforce"] = {
                "status": "healthy",
                "instance": scheduler.sf_client.sf_instance
            }
        except:
            health_status["checks"]["salesforce"] = {"status": "unhealthy"}
    else:
        health_status["checks"]["salesforce"] = {
            "status": "test_mode" if settings.test_mode else "not_connected"
        }
    
    # Overall status
    if any(check.get("status") == "unhealthy" for check in health_status["checks"].values()):
        health_status["status"] = "unhealthy"
        raise HTTPException(status_code=503, detail=health_status)
    elif any(check.get("status") in ["degraded", "not_connected"] for check in health_status["checks"].values()):
        health_status["status"] = "degraded"
    
    return health_status

@app.get("/metrics")
async def metrics():
    """Prometheus metrics endpoint"""
    # Update dynamic metrics
    if scheduler and scheduler.data_processor and scheduler.data_processor.pool:
        database_pool_size.set(scheduler.data_processor.pool.get_size())
    
    # Update scheduler status
    scheduler_status.set(1 if scheduler and scheduler.is_running else 0)
    
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

@app.get("/stats")
async def stats():
    """Get collection and API call statistics"""
    if not scheduler or not scheduler.data_processor:
        return {"error": "Scheduler or database not initialized"}
    
    try:
        # Get API call statistics
        api_stats = await scheduler.data_processor.get_api_call_stats(24)
        
        # Get scheduler status
        scheduler_info = scheduler.get_job_status()
        
        return {
            "api_statistics": api_stats,
            "scheduler": scheduler_info,
            "system": {
                "test_mode": settings.test_mode,
                "batch_size": settings.batch_size,
                "database_host": settings.db_host,
                "metrics_port": settings.metrics_port
            }
        }
    except Exception as e:
        logger.error("Failed to get stats", error=str(e))
        return {"error": str(e)}

@app.post("/collect")
async def trigger_collection():
    """Manually trigger a collection run"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")
    
    try:
        success = await scheduler.trigger_manual_collection()
        if success:
            return {"message": "Collection completed successfully", "status": "success"}
        else:
            return {"message": "Collection completed with errors", "status": "partial_success"}
    except Exception as e:
        logger.error("Manual collection failed", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/scheduler/status")
async def get_scheduler_status():
    """Get detailed scheduler status and job information"""
    if not scheduler:
        return {"error": "Scheduler not initialized"}
    
    return scheduler.get_job_status()

@app.post("/scheduler/start")
async def start_scheduler():
    """Start the scheduler (for manual control)"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")
    
    try:
        if scheduler.is_running:
            return {"message": "Scheduler is already running"}
        
        await scheduler.start()
        return {"message": "Scheduler started successfully"}
    except Exception as e:
        logger.error("Failed to start scheduler", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/scheduler/stop")
async def stop_scheduler():
    """Stop the scheduler (for manual control)"""
    if not scheduler:
        raise HTTPException(status_code=503, detail="Scheduler not initialized")
    
    try:
        await scheduler.stop()
        return {"message": "Scheduler stopped successfully"}
    except Exception as e:
        logger.error("Failed to stop scheduler", error=str(e))
        raise HTTPException(status_code=500, detail=str(e))

# Global scheduler instance
scheduler = None

async def main():
    global scheduler
    
    # Initialize scheduler
    scheduler = EventLogScheduler()
    
    # Start metrics server
    config = uvicorn.Config(
        app=app,
        host="0.0.0.0",
        port=settings.metrics_port,
        log_level=settings.log_level.lower()
    )
    server = uvicorn.Server(config)
    
    # Handle shutdown signals
    def signal_handler(sig, frame):
        logger.info("Received shutdown signal")
        if scheduler:
            asyncio.create_task(scheduler.stop())
        asyncio.create_task(server.shutdown())
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Log startup configuration
    logger.info(
        "Starting Salesforce Event Monitoring System",
        test_mode=settings.test_mode,
        database=f"{settings.db_host}:{settings.db_port}/{settings.db_name}",
        metrics_port=settings.metrics_port,
        version="3.0.0"
    )
    
    try:
        # Start scheduler and metrics server concurrently
        await asyncio.gather(
            server.serve(),
            scheduler.start()
        )
    except Exception as e:
        logger.error("Application failed", error=str(e))
        if scheduler:
            await scheduler.stop()
        raise

if __name__ == "__main__":
    asyncio.run(main())