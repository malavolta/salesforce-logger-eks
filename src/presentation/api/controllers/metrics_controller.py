"""Metrics Controller - Single Responsibility: Metrics and analytics operations."""

from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from dependency_injector.wiring import inject, Provide

from src.application.use_cases.queries.get_metrics import (
    GetMetricsQuery,
    GetMetricsUseCase,
    MetricType,
    AggregationPeriod
)
from src.infrastructure.config.dependency_injection import Container
from ..models.responses import (
    MetricsResponse,
    SystemMetricsResponse,
    ProcessingMetricsResponse
)

router = APIRouter(prefix="/metrics")


@router.get("/system", response_model=SystemMetricsResponse)
@inject
async def get_system_metrics(
    period_hours: int = Query(24, description="Time period in hours"),
    use_case: GetMetricsUseCase = Depends(
        Provide[Container.application.get_metrics_use_case]
    )
) -> SystemMetricsResponse:
    """
    Get system-level metrics.
    
    Returns performance metrics, resource usage, and system health indicators.
    """
    try:
        # Create query for system metrics
        query = GetMetricsQuery(
            metric_type=MetricType.SYSTEM,
            start_date=datetime.utcnow() - timedelta(hours=period_hours),
            end_date=datetime.utcnow(),
            include_breakdown=True
        )
        
        # Execute query
        result = await use_case.execute(query)
        
        # Map to response
        return SystemMetricsResponse(
            period_hours=period_hours,
            timestamp=datetime.utcnow(),
            metrics=result.metrics,
            performance={
                "avg_response_time_ms": result.metrics.get("avg_response_time", 0),
                "p95_response_time_ms": result.metrics.get("p95_response_time", 0),
                "p99_response_time_ms": result.metrics.get("p99_response_time", 0),
                "throughput_per_second": result.metrics.get("throughput", 0),
                "error_rate": result.metrics.get("error_rate", 0)
            },
            resources={
                "cpu_usage_percent": result.metrics.get("cpu_usage", 0),
                "memory_usage_mb": result.metrics.get("memory_usage", 0),
                "disk_usage_gb": result.metrics.get("disk_usage", 0),
                "connection_pool_usage": result.metrics.get("db_pool_usage", 0)
            }
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get system metrics: {str(e)}")


@router.get("/processing", response_model=ProcessingMetricsResponse)
@inject
async def get_processing_metrics(
    period_hours: int = Query(24, description="Time period in hours"),
    event_types: Optional[List[str]] = Query(None, description="Filter by event types"),
    use_case: GetMetricsUseCase = Depends(
        Provide[Container.application.get_metrics_use_case]
    )
) -> ProcessingMetricsResponse:
    """
    Get processing-specific metrics.
    
    Returns metrics about event log processing, success rates, and throughput.
    """
    try:
        # Create query for processing metrics
        query = GetMetricsQuery(
            metric_type=MetricType.PROCESSING,
            start_date=datetime.utcnow() - timedelta(hours=period_hours),
            end_date=datetime.utcnow(),
            event_types=event_types,
            include_breakdown=True
        )
        
        # Execute query
        result = await use_case.execute(query)
        
        # Map to response
        return ProcessingMetricsResponse(
            period_hours=period_hours,
            timestamp=datetime.utcnow(),
            total_processed=result.metrics.get("total_processed", 0),
            success_count=result.metrics.get("success_count", 0),
            failed_count=result.metrics.get("failed_count", 0),
            retry_count=result.metrics.get("retry_count", 0),
            success_rate=result.metrics.get("success_rate", 0),
            avg_processing_time_ms=result.metrics.get("avg_processing_time", 0),
            throughput_per_hour=result.metrics.get("throughput_per_hour", 0),
            by_event_type=result.breakdown.get("by_event_type", {}),
            by_status=result.breakdown.get("by_status", {}),
            error_breakdown=result.breakdown.get("errors", {})
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get processing metrics: {str(e)}")


@router.get("/timeseries")
@inject
async def get_timeseries_metrics(
    metric_name: str = Query(..., description="Metric name to retrieve"),
    period_hours: int = Query(24, description="Time period in hours"),
    aggregation: str = Query("1h", description="Aggregation period (1m, 5m, 1h, 1d)"),
    use_case: GetMetricsUseCase = Depends(
        Provide[Container.application.get_metrics_use_case]
    )
) -> Dict[str, Any]:
    """
    Get time-series data for a specific metric.
    
    Returns data points over time for charting and analysis.
    """
    try:
        # Parse aggregation period
        aggregation_map = {
            "1m": AggregationPeriod.MINUTE,
            "5m": AggregationPeriod.FIVE_MINUTES,
            "1h": AggregationPeriod.HOUR,
            "1d": AggregationPeriod.DAY
        }
        
        if aggregation not in aggregation_map:
            raise ValueError(f"Invalid aggregation period: {aggregation}")
        
        # Create query for time series
        query = GetMetricsQuery(
            metric_type=MetricType.TIME_SERIES,
            metric_names=[metric_name],
            start_date=datetime.utcnow() - timedelta(hours=period_hours),
            end_date=datetime.utcnow(),
            aggregation_period=aggregation_map[aggregation]
        )
        
        # Execute query
        result = await use_case.execute(query)
        
        # Return time series data
        return {
            "metric": metric_name,
            "period_hours": period_hours,
            "aggregation": aggregation,
            "data_points": result.time_series.get(metric_name, []),
            "summary": {
                "min": min(result.time_series.get(metric_name, [0])),
                "max": max(result.time_series.get(metric_name, [0])),
                "avg": sum(result.time_series.get(metric_name, [0])) / len(result.time_series.get(metric_name, [1]))
                if result.time_series.get(metric_name) else 0
            }
        }
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get time series: {str(e)}")


@router.get("/dashboard")
@inject
async def get_dashboard_metrics(
    use_case: GetMetricsUseCase = Depends(
        Provide[Container.application.get_metrics_use_case]
    )
) -> Dict[str, Any]:
    """
    Get comprehensive metrics for dashboard display.
    
    Returns a curated set of metrics optimized for dashboard visualization.
    """
    try:
        # Get multiple metric types for dashboard
        now = datetime.utcnow()
        
        # Last 24 hours metrics
        daily_query = GetMetricsQuery(
            metric_type=MetricType.PROCESSING,
            start_date=now - timedelta(hours=24),
            end_date=now,
            include_breakdown=True
        )
        
        # Last hour metrics for real-time view
        hourly_query = GetMetricsQuery(
            metric_type=MetricType.SYSTEM,
            start_date=now - timedelta(hours=1),
            end_date=now
        )
        
        # Execute queries
        daily_result = await use_case.execute(daily_query)
        hourly_result = await use_case.execute(hourly_query)
        
        # Build dashboard response
        return {
            "timestamp": now.isoformat(),
            "summary": {
                "total_events_24h": daily_result.metrics.get("total_processed", 0),
                "success_rate_24h": daily_result.metrics.get("success_rate", 0),
                "active_processing": daily_result.metrics.get("active_processing", 0),
                "queue_size": daily_result.metrics.get("queue_size", 0)
            },
            "real_time": {
                "events_per_minute": hourly_result.metrics.get("throughput", 0) * 60,
                "current_error_rate": hourly_result.metrics.get("error_rate", 0),
                "avg_response_time": hourly_result.metrics.get("avg_response_time", 0)
            },
            "trends": {
                "processing_trend": daily_result.breakdown.get("hourly_trend", []),
                "error_trend": daily_result.breakdown.get("error_trend", [])
            },
            "top_metrics": {
                "top_event_types": daily_result.breakdown.get("top_event_types", []),
                "top_errors": daily_result.breakdown.get("top_errors", []),
                "slowest_operations": daily_result.breakdown.get("slowest_operations", [])
            }
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get dashboard metrics: {str(e)}")


@router.post("/export")
async def export_metrics(
    format: str = Query("csv", description="Export format (csv, json, prometheus)"),
    period_hours: int = Query(24, description="Time period to export")
) -> Dict[str, Any]:
    """
    Export metrics in various formats.
    
    Supports CSV for analysis, JSON for integration, and Prometheus format.
    """
    # This would typically generate and return a file
    # For now, returning a placeholder response
    return {
        "message": f"Metrics export initiated",
        "format": format,
        "period_hours": period_hours,
        "export_url": f"/downloads/metrics_{datetime.utcnow().isoformat()}.{format}"
    }