"""
Get Metrics Use Case - Query Pattern Implementation.

This module implements the query use case for retrieving various metrics,
following Clean Architecture principles with CQRS pattern.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from enum import Enum
import logging

from ....domain.repositories import IEventLogRepository
from ....domain.repositories.api_call_repository import IApiCallRepository
from ...interfaces.metrics_port import IMetricsPort
from ...dtos.metrics_dto import (
    SystemMetricsDTO,
    ProcessingMetricsDTO,
    HealthMetricsDTO,
    MetricTimeSeriesDTO,
    MetricDataPointDTO,
    AggregationPeriod
)


logger = logging.getLogger(__name__)


class MetricType(Enum):
    """Types of metrics that can be queried."""
    SYSTEM = "system"
    PROCESSING = "processing"
    HEALTH = "health"
    API_CALLS = "api_calls"
    TIME_SERIES = "time_series"
    CUSTOM = "custom"


@dataclass
class GetMetricsQuery:
    """
    Query for retrieving metrics.
    
    Encapsulates parameters for querying different types of metrics.
    """
    
    metric_type: MetricType
    
    # Time range
    start_time: datetime
    end_time: datetime
    
    # Filters
    organization_id: Optional[str] = None
    processing_run_id: Optional[str] = None
    
    # Aggregation options
    aggregation_period: Optional[AggregationPeriod] = None
    aggregation_function: Optional[str] = "avg"  # avg, sum, min, max, count
    
    # Specific metric names for custom queries
    metric_names: Optional[List[str]] = None
    
    # Grouping
    group_by: Optional[List[str]] = None
    
    # Options
    include_percentiles: bool = False
    include_breakdown: bool = True
    real_time: bool = False  # Whether to fetch real-time metrics


@dataclass
class GetMetricsResult:
    """
    Result of the get metrics query.
    
    Contains the requested metrics and metadata.
    """
    
    success: bool
    metric_type: MetricType
    
    # Different metric types
    system_metrics: Optional[SystemMetricsDTO] = None
    processing_metrics: Optional[ProcessingMetricsDTO] = None
    health_metrics: Optional[HealthMetricsDTO] = None
    time_series: Optional[List[MetricTimeSeriesDTO]] = None
    custom_metrics: Optional[Dict[str, Any]] = None
    
    # Metadata
    query_time_ms: float
    data_points: int
    
    # Time range
    start_time: datetime
    end_time: datetime
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        data = {
            'success': self.success,
            'metric_type': self.metric_type.value,
            'query_time_ms': self.query_time_ms,
            'data_points': self.data_points,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat()
        }
        
        if self.system_metrics:
            data['system_metrics'] = self.system_metrics.to_dict()
        
        if self.processing_metrics:
            data['processing_metrics'] = self.processing_metrics.to_dict()
        
        if self.health_metrics:
            data['health_metrics'] = self.health_metrics.to_dict()
        
        if self.time_series:
            data['time_series'] = [ts.to_dict() for ts in self.time_series]
        
        if self.custom_metrics:
            data['custom_metrics'] = self.custom_metrics
        
        return data


class GetMetricsUseCase:
    """
    Use case for querying metrics.
    
    This use case handles retrieval of various system and business metrics
    without modifying any data.
    """
    
    def __init__(
        self,
        event_log_repository: IEventLogRepository,
        api_call_repository: IApiCallRepository,
        metrics_port: IMetricsPort
    ):
        """
        Initialize the use case with required dependencies.
        
        Args:
            event_log_repository: Repository for event log data
            api_call_repository: Repository for API call data
            metrics_port: Port for metrics system
        """
        self.event_log_repository = event_log_repository
        self.api_call_repository = api_call_repository
        self.metrics_port = metrics_port
    
    def execute(self, query: GetMetricsQuery) -> GetMetricsResult:
        """
        Execute the get metrics query.
        
        Args:
            query: The query containing metric parameters
            
        Returns:
            Result containing requested metrics
        """
        start_time = datetime.utcnow()
        
        logger.info(f"Executing GetMetricsQuery for {query.metric_type.value}")
        
        # Record query metrics
        self.metrics_port.increment_counter('metrics_query_executed', labels={
            'metric_type': query.metric_type.value,
            'organization_id': query.organization_id or 'all'
        })
        
        try:
            result = None
            data_points = 0
            
            # Route to appropriate metric handler
            if query.metric_type == MetricType.SYSTEM:
                system_metrics = self._get_system_metrics(query)
                data_points = 1
                result = GetMetricsResult(
                    success=True,
                    metric_type=query.metric_type,
                    system_metrics=system_metrics,
                    query_time_ms=self._calculate_query_time(start_time),
                    data_points=data_points,
                    start_time=query.start_time,
                    end_time=query.end_time
                )
                
            elif query.metric_type == MetricType.PROCESSING:
                processing_metrics = self._get_processing_metrics(query)
                data_points = 1
                result = GetMetricsResult(
                    success=True,
                    metric_type=query.metric_type,
                    processing_metrics=processing_metrics,
                    query_time_ms=self._calculate_query_time(start_time),
                    data_points=data_points,
                    start_time=query.start_time,
                    end_time=query.end_time
                )
                
            elif query.metric_type == MetricType.HEALTH:
                health_metrics = self._get_health_metrics(query)
                data_points = 1
                result = GetMetricsResult(
                    success=True,
                    metric_type=query.metric_type,
                    health_metrics=health_metrics,
                    query_time_ms=self._calculate_query_time(start_time),
                    data_points=data_points,
                    start_time=query.start_time,
                    end_time=query.end_time
                )
                
            elif query.metric_type == MetricType.TIME_SERIES:
                time_series = self._get_time_series_metrics(query)
                data_points = sum(len(ts.data_points) for ts in time_series)
                result = GetMetricsResult(
                    success=True,
                    metric_type=query.metric_type,
                    time_series=time_series,
                    query_time_ms=self._calculate_query_time(start_time),
                    data_points=data_points,
                    start_time=query.start_time,
                    end_time=query.end_time
                )
                
            elif query.metric_type == MetricType.API_CALLS:
                api_metrics = self._get_api_call_metrics(query)
                data_points = len(api_metrics.get('data_points', []))
                result = GetMetricsResult(
                    success=True,
                    metric_type=query.metric_type,
                    custom_metrics=api_metrics,
                    query_time_ms=self._calculate_query_time(start_time),
                    data_points=data_points,
                    start_time=query.start_time,
                    end_time=query.end_time
                )
                
            else:  # CUSTOM
                custom_metrics = self._get_custom_metrics(query)
                data_points = len(custom_metrics.get('data_points', []))
                result = GetMetricsResult(
                    success=True,
                    metric_type=query.metric_type,
                    custom_metrics=custom_metrics,
                    query_time_ms=self._calculate_query_time(start_time),
                    data_points=data_points,
                    start_time=query.start_time,
                    end_time=query.end_time
                )
            
            # Record success metrics
            self.metrics_port.observe_histogram(
                'metrics_query_duration_ms',
                result.query_time_ms,
                labels={'metric_type': query.metric_type.value}
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Error executing GetMetricsQuery: {str(e)}")
            
            # Record failure metrics
            self.metrics_port.increment_counter('metrics_query_failed', labels={
                'metric_type': query.metric_type.value
            })
            
            return GetMetricsResult(
                success=False,
                metric_type=query.metric_type,
                query_time_ms=self._calculate_query_time(start_time),
                data_points=0,
                start_time=query.start_time,
                end_time=query.end_time
            )
    
    def _get_system_metrics(self, query: GetMetricsQuery) -> SystemMetricsDTO:
        """Get system-wide metrics."""
        # Get event log statistics
        log_stats = self.event_log_repository.get_processing_statistics(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        # Get API call statistics
        api_stats = self._get_api_statistics(query)
        
        # Get current metrics from metrics port
        current_metrics = self.metrics_port.get_all_metrics()
        
        # Calculate rates
        time_window = (query.end_time - query.start_time).total_seconds()
        events_processing_rate = log_stats.get('processed_logs', 0) / time_window if time_window > 0 else 0
        api_calls_rate = api_stats.get('total_calls', 0) / time_window if time_window > 0 else 0
        
        # Build system metrics
        return SystemMetricsDTO(
            timestamp=datetime.utcnow(),
            events_processed_total=log_stats.get('processed_logs', 0),
            events_processing_rate=events_processing_rate,
            events_pending=log_stats.get('pending_logs', 0),
            events_failed=log_stats.get('failed_logs', 0),
            api_calls_total=api_stats.get('total_calls', 0),
            api_calls_rate=api_calls_rate,
            api_success_rate=api_stats.get('success_rate', 0),
            api_avg_response_time_ms=api_stats.get('avg_response_time_ms', 0),
            error_rate=api_stats.get('error_rate', 0),
            data_processed_mb=log_stats.get('total_bytes', 0) / (1024 * 1024)
        )
    
    def _get_processing_metrics(self, query: GetMetricsQuery) -> ProcessingMetricsDTO:
        """Get processing-specific metrics."""
        # Get event log statistics for the processing run
        log_stats = self.event_log_repository.get_processing_statistics(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        # Get status counts
        status_counts = self.event_log_repository.count_by_status(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        # Calculate processing metrics
        total_logs = sum(status_counts.values())
        duration_seconds = (query.end_time - query.start_time).total_seconds()
        
        return ProcessingMetricsDTO(
            processing_run_id=query.processing_run_id or "aggregate",
            start_time=query.start_time,
            end_time=query.end_time,
            total_logs=total_logs,
            processed_logs=status_counts.get('COMPLETED', 0),
            failed_logs=status_counts.get('FAILED', 0),
            skipped_logs=status_counts.get('SKIPPED', 0),
            total_records=log_stats.get('total_records', 0),
            processed_records=log_stats.get('processed_records', 0),
            failed_records=log_stats.get('failed_records', 0),
            avg_processing_time_seconds=log_stats.get('avg_processing_time', 0),
            max_processing_time_seconds=0,  # Would need specific query
            min_processing_time_seconds=0,  # Would need specific query
            error_count=status_counts.get('FAILED', 0),
            unique_errors=0,  # Would need specific query
            retry_count=0,  # Would need specific query
            records_per_second=log_stats.get('processed_records', 0) / duration_seconds if duration_seconds > 0 else 0,
            mb_per_second=log_stats.get('total_bytes', 0) / (1024 * 1024) / duration_seconds if duration_seconds > 0 else 0
        )
    
    def _get_health_metrics(self, query: GetMetricsQuery) -> HealthMetricsDTO:
        """Get system health metrics."""
        # Check component health
        database_healthy = self._check_database_health()
        salesforce_healthy = self._check_salesforce_health()
        metrics_healthy = self._check_metrics_health()
        notification_healthy = True  # Placeholder
        
        # Check performance health
        api_stats = self._get_api_statistics(query)
        response_time_healthy = api_stats.get('avg_response_time_ms', 0) < 5000
        error_rate_healthy = api_stats.get('error_rate', 0) < 0.05  # 5% threshold
        
        # Check queue health
        log_stats = self.event_log_repository.get_processing_statistics()
        queue_healthy = log_stats.get('pending_logs', 0) < 1000
        
        # Resource health (placeholders - would need actual monitoring)
        cpu_healthy = True
        memory_healthy = True
        disk_healthy = True
        
        # Collect recent errors
        recent_errors = []
        warnings = []
        
        # Calculate overall health
        is_healthy = all([
            database_healthy,
            salesforce_healthy,
            metrics_healthy,
            notification_healthy,
            response_time_healthy,
            error_rate_healthy,
            queue_healthy,
            cpu_healthy,
            memory_healthy,
            disk_healthy
        ])
        
        return HealthMetricsDTO(
            timestamp=datetime.utcnow(),
            is_healthy=is_healthy,
            database_healthy=database_healthy,
            salesforce_connection_healthy=salesforce_healthy,
            metrics_system_healthy=metrics_healthy,
            notification_system_healthy=notification_healthy,
            response_time_healthy=response_time_healthy,
            error_rate_healthy=error_rate_healthy,
            processing_queue_healthy=queue_healthy,
            cpu_healthy=cpu_healthy,
            memory_healthy=memory_healthy,
            disk_healthy=disk_healthy,
            recent_errors=recent_errors,
            warnings=warnings
        )
    
    def _get_time_series_metrics(self, query: GetMetricsQuery) -> List[MetricTimeSeriesDTO]:
        """Get time series metrics."""
        time_series_list = []
        
        # Determine interval based on aggregation period
        if query.aggregation_period:
            interval = query.aggregation_period.value
        else:
            # Auto-determine based on time range
            time_range = query.end_time - query.start_time
            if time_range.days > 7:
                interval = 'day'
            elif time_range.days > 1:
                interval = 'hour'
            else:
                interval = 'minute'
        
        # Get time series data from repositories
        api_time_series = self.api_call_repository.get_time_series_metrics(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time,
            interval=interval
        )
        
        # Convert to DTOs
        for metric_name in query.metric_names or ['api_calls', 'response_time']:
            data_points = []
            
            for bucket in api_time_series:
                value = 0
                if metric_name == 'api_calls':
                    value = bucket['total_calls']
                elif metric_name == 'response_time':
                    value = bucket['avg_response_time_ms']
                elif metric_name == 'error_rate':
                    value = bucket['failed_calls'] / bucket['total_calls'] if bucket['total_calls'] > 0 else 0
                
                data_points.append(MetricDataPointDTO(
                    timestamp=bucket['timestamp'],
                    value=value
                ))
            
            time_series_list.append(MetricTimeSeriesDTO(
                metric_name=metric_name,
                start_time=query.start_time,
                end_time=query.end_time,
                data_points=data_points
            ))
        
        return time_series_list
    
    def _get_api_call_metrics(self, query: GetMetricsQuery) -> Dict[str, Any]:
        """Get API call specific metrics."""
        # Get endpoint statistics
        endpoint_stats = self.api_call_repository.get_endpoint_statistics(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        # Get user statistics
        user_stats = self.api_call_repository.get_user_statistics(
            organization_id=query.organization_id or "",
            date_from=query.start_time,
            date_to=query.end_time,
            top_n=10
        )
        
        # Get error distribution
        error_dist = self.api_call_repository.get_error_distribution(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        # Find slow requests
        slow_requests = self.api_call_repository.find_slow_requests(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time,
            limit=10
        )
        
        return {
            'endpoint_statistics': endpoint_stats,
            'user_statistics': user_stats,
            'error_distribution': error_dist,
            'slow_requests_count': len(slow_requests),
            'slowest_endpoint': endpoint_stats[0]['endpoint'] if endpoint_stats else None,
            'most_active_user': user_stats[0]['user_id'] if user_stats else None
        }
    
    def _get_custom_metrics(self, query: GetMetricsQuery) -> Dict[str, Any]:
        """Get custom metrics based on metric names."""
        custom_metrics = {}
        
        for metric_name in query.metric_names or []:
            # Get metric value from metrics port
            metric_value = self.metrics_port.get_metric_value(metric_name)
            if metric_value:
                custom_metrics[metric_name] = {
                    'value': metric_value.value,
                    'timestamp': metric_value.timestamp.isoformat(),
                    'labels': metric_value.labels
                }
            
            # Get statistics if requested
            if query.include_percentiles:
                stats = self.metrics_port.get_statistics(
                    metric_name,
                    start_time=query.start_time,
                    end_time=query.end_time
                )
                if stats:
                    custom_metrics[f"{metric_name}_stats"] = stats
        
        return custom_metrics
    
    def _get_api_statistics(self, query: GetMetricsQuery) -> Dict[str, Any]:
        """Get API call statistics."""
        # Get total count
        total_calls = self.api_call_repository.count(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        # Get error distribution
        error_dist = self.api_call_repository.get_error_distribution(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        # Calculate success rate
        failed_calls = sum(count for status, count in error_dist.items() if status >= 400)
        success_rate = ((total_calls - failed_calls) / total_calls * 100) if total_calls > 0 else 0
        
        # Get average response time (simplified - would need specific query)
        endpoint_stats = self.api_call_repository.get_endpoint_statistics(
            organization_id=query.organization_id,
            date_from=query.start_time,
            date_to=query.end_time
        )
        
        avg_response_time = 0
        if endpoint_stats:
            total_time = sum(stat['avg_response_time_ms'] * stat['total_calls'] for stat in endpoint_stats)
            total_count = sum(stat['total_calls'] for stat in endpoint_stats)
            avg_response_time = total_time / total_count if total_count > 0 else 0
        
        # Calculate error rate
        time_window_minutes = (query.end_time - query.start_time).total_seconds() / 60
        error_rate = failed_calls / time_window_minutes if time_window_minutes > 0 else 0
        
        return {
            'total_calls': total_calls,
            'failed_calls': failed_calls,
            'success_rate': success_rate,
            'avg_response_time_ms': avg_response_time,
            'error_rate': error_rate
        }
    
    def _check_database_health(self) -> bool:
        """Check database health."""
        try:
            # Try a simple query
            self.event_log_repository.count_by_status()
            return True
        except Exception:
            return False
    
    def _check_salesforce_health(self) -> bool:
        """Check Salesforce connection health."""
        # This would need actual implementation
        # For now, return True as placeholder
        return True
    
    def _check_metrics_health(self) -> bool:
        """Check metrics system health."""
        try:
            # Try to get metrics
            self.metrics_port.get_all_metrics()
            return True
        except Exception:
            return False
    
    def _calculate_query_time(self, start_time: datetime) -> float:
        """Calculate query time in milliseconds."""
        return (datetime.utcnow() - start_time).total_seconds() * 1000