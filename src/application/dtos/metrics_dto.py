"""
Metrics DTOs for the Application Layer.

This module defines Data Transfer Objects for metrics data,
used to transfer metrics information between layers.
"""

from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict
from enum import Enum


class AggregationPeriod(Enum):
    """Time periods for metric aggregation."""
    MINUTE = "minute"
    HOUR = "hour"
    DAY = "day"
    WEEK = "week"
    MONTH = "month"


@dataclass
class MetricDataPointDTO:
    """
    DTO for a single metric data point.
    
    Represents a metric value at a specific point in time.
    """
    
    timestamp: datetime
    value: float
    labels: Optional[Dict[str, str]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'timestamp': self.timestamp.isoformat(),
            'value': self.value,
            'labels': self.labels or {}
        }


@dataclass
class MetricTimeSeriesDTO:
    """
    DTO for time series metric data.
    
    Represents a series of metric values over time.
    """
    
    metric_name: str
    start_time: datetime
    end_time: datetime
    data_points: List[MetricDataPointDTO]
    labels: Optional[Dict[str, str]] = None
    
    # Statistics
    min_value: Optional[float] = None
    max_value: Optional[float] = None
    avg_value: Optional[float] = None
    sum_value: Optional[float] = None
    count: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            'metric_name': self.metric_name,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat(),
            'data_points': [dp.to_dict() for dp in self.data_points],
            'labels': self.labels or {},
            'min_value': self.min_value,
            'max_value': self.max_value,
            'avg_value': self.avg_value,
            'sum_value': self.sum_value,
            'count': self.count
        }


@dataclass
class SystemMetricsDTO:
    """
    DTO for system-wide metrics.
    
    Aggregates various system metrics for monitoring.
    """
    
    timestamp: datetime
    
    # Processing metrics
    events_processed_total: int
    events_processing_rate: float  # events per second
    events_pending: int
    events_failed: int
    
    # API call metrics
    api_calls_total: int
    api_calls_rate: float  # calls per second
    api_success_rate: float  # percentage
    api_avg_response_time_ms: float
    
    # Performance metrics
    cpu_usage_percent: Optional[float] = None
    memory_usage_mb: Optional[float] = None
    disk_usage_percent: Optional[float] = None
    
    # Database metrics
    db_connections_active: Optional[int] = None
    db_queries_per_second: Optional[float] = None
    db_avg_query_time_ms: Optional[float] = None
    
    # Error metrics
    error_rate: float  # errors per minute
    last_error_timestamp: Optional[datetime] = None
    
    # Throughput metrics
    data_processed_mb: Optional[float] = None
    throughput_mbps: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        data = asdict(self)
        
        # Convert datetime objects
        data['timestamp'] = data['timestamp'].isoformat()
        if data.get('last_error_timestamp'):
            data['last_error_timestamp'] = data['last_error_timestamp'].isoformat()
        
        return data


@dataclass
class ProcessingMetricsDTO:
    """
    DTO for processing-specific metrics.
    
    Detailed metrics about event log processing.
    """
    
    processing_run_id: str
    start_time: datetime
    end_time: Optional[datetime] = None
    
    # Volume metrics
    total_logs: int
    processed_logs: int
    failed_logs: int
    skipped_logs: int
    
    # Record metrics
    total_records: int
    processed_records: int
    failed_records: int
    
    # Performance metrics
    avg_processing_time_seconds: float
    max_processing_time_seconds: float
    min_processing_time_seconds: float
    
    # Resource metrics
    peak_memory_usage_mb: Optional[float] = None
    avg_cpu_usage_percent: Optional[float] = None
    
    # Error metrics
    error_count: int
    unique_errors: int
    retry_count: int
    
    # Throughput
    records_per_second: float
    mb_per_second: float
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        data = asdict(self)
        
        # Convert datetime objects
        data['start_time'] = data['start_time'].isoformat()
        if data['end_time']:
            data['end_time'] = data['end_time'].isoformat()
        
        return data


@dataclass
class HealthMetricsDTO:
    """
    DTO for system health metrics.
    
    Used for health checks and monitoring.
    """
    
    timestamp: datetime
    is_healthy: bool
    
    # Component health
    database_healthy: bool
    salesforce_connection_healthy: bool
    metrics_system_healthy: bool
    notification_system_healthy: bool
    
    # Performance health
    response_time_healthy: bool  # avg response time within threshold
    error_rate_healthy: bool  # error rate within threshold
    processing_queue_healthy: bool  # queue size within threshold
    
    # Resource health
    cpu_healthy: bool  # CPU usage within threshold
    memory_healthy: bool  # Memory usage within threshold
    disk_healthy: bool  # Disk usage within threshold
    
    # Recent issues
    recent_errors: List[str] = None
    warnings: List[str] = None
    
    # Uptime
    uptime_seconds: Optional[int] = None
    last_restart: Optional[datetime] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        data = asdict(self)
        
        # Convert datetime objects
        data['timestamp'] = data['timestamp'].isoformat()
        if data.get('last_restart'):
            data['last_restart'] = data['last_restart'].isoformat()
        
        # Ensure lists are not None
        data['recent_errors'] = data.get('recent_errors') or []
        data['warnings'] = data.get('warnings') or []
        
        return data
    
    def get_health_score(self) -> float:
        """
        Calculate overall health score (0-100).
        
        Returns:
            Health score as percentage
        """
        health_checks = [
            self.database_healthy,
            self.salesforce_connection_healthy,
            self.metrics_system_healthy,
            self.notification_system_healthy,
            self.response_time_healthy,
            self.error_rate_healthy,
            self.processing_queue_healthy,
            self.cpu_healthy,
            self.memory_healthy,
            self.disk_healthy
        ]
        
        healthy_count = sum(1 for check in health_checks if check)
        total_checks = len(health_checks)
        
        return (healthy_count / total_checks) * 100


@dataclass
class MetricsQueryDTO:
    """
    DTO for querying metrics.
    
    Used to specify metrics query parameters.
    """
    
    metric_names: List[str]
    start_time: datetime
    end_time: datetime
    
    # Aggregation
    aggregation_period: Optional[AggregationPeriod] = None
    aggregation_function: Optional[str] = None  # 'avg', 'sum', 'min', 'max', 'count'
    
    # Filtering
    labels: Optional[Dict[str, str]] = None
    
    # Grouping
    group_by: Optional[List[str]] = None
    
    # Limit
    limit: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        data = {
            'metric_names': self.metric_names,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat()
        }
        
        if self.aggregation_period:
            data['aggregation_period'] = self.aggregation_period.value
        if self.aggregation_function:
            data['aggregation_function'] = self.aggregation_function
        if self.labels:
            data['labels'] = self.labels
        if self.group_by:
            data['group_by'] = self.group_by
        if self.limit:
            data['limit'] = self.limit
        
        return data