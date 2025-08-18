"""API response models."""

from typing import List, Optional, Dict, Any
from datetime import datetime
from pydantic import BaseModel, Field

from src.application.dtos.event_log_dto import EventLogDTO
from src.application.dtos.api_call_dto import ApiCallDTO


class CollectEventLogsResponse(BaseModel):
    """Response model for event log collection."""
    
    success: bool
    processing_run_id: str
    collected_count: int
    failed_count: int
    skipped_count: int
    duration_ms: int
    errors: List[str] = []
    warnings: List[str] = []


class EventLogListResponse(BaseModel):
    """Response model for event log list."""
    
    items: List[EventLogDTO]
    total: int
    page: int
    page_size: int
    total_pages: int
    summary: Optional[Dict[str, Any]] = None


class EventLogDetailResponse(BaseModel):
    """Response model for detailed event log."""
    
    event_log: EventLogDTO
    api_calls: Optional[List[ApiCallDTO]] = None
    processing_history: List[Dict[str, Any]] = []


class HealthCheckResponse(BaseModel):
    """Response model for health check."""
    
    status: str
    timestamp: datetime
    service: str
    version: str


class DetailedHealthResponse(BaseModel):
    """Response model for detailed health check."""
    
    status: str
    timestamp: datetime
    service: str
    version: str
    checks: Dict[str, Dict[str, Any]]
    metadata: Dict[str, Any] = {}


class MetricsResponse(BaseModel):
    """Base response model for metrics."""
    
    timestamp: datetime
    period_hours: int
    metrics: Dict[str, Any]


class SystemMetricsResponse(MetricsResponse):
    """Response model for system metrics."""
    
    performance: Dict[str, float]
    resources: Dict[str, float]


class ProcessingMetricsResponse(BaseModel):
    """Response model for processing metrics."""
    
    timestamp: datetime
    period_hours: int
    total_processed: int
    success_count: int
    failed_count: int
    retry_count: int
    success_rate: float
    avg_processing_time_ms: float
    throughput_per_hour: float
    by_event_type: Dict[str, int]
    by_status: Dict[str, int]
    error_breakdown: Dict[str, int]