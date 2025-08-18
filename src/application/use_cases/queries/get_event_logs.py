"""
Get Event Logs Use Case - Query Pattern Implementation.

This module implements the query use case for retrieving event logs,
following Clean Architecture principles with CQRS pattern.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Dict, Any
from enum import Enum
import logging

from ....domain.entities import EventLog
from ....domain.value_objects import EventType, ProcessingStatus
from ....domain.repositories import IEventLogRepository
from ...interfaces.metrics_port import IMetricsPort
from ...dtos.event_log_dto import EventLogDTO, EventLogSummaryDTO, EventLogFilterDTO
from ...dtos.mappers import EventLogMapper


logger = logging.getLogger(__name__)


class SortField(Enum):
    """Fields available for sorting."""
    LOG_DATE = "log_date"
    FILE_SIZE = "file_size"
    PROCESSING_STATUS = "processing_status"
    CREATED_DATE = "created_date"
    PROCESSING_ATTEMPTS = "processing_attempts"
    PROCESSED_RECORDS = "processed_records"


class SortOrder(Enum):
    """Sort order options."""
    ASC = "asc"
    DESC = "desc"


@dataclass
class GetEventLogsQuery:
    """
    Query for retrieving event logs.
    
    Encapsulates all parameters for querying event logs.
    """
    
    # Filter criteria
    organization_id: Optional[str] = None
    event_types: Optional[List[str]] = None
    processing_status: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    
    # Additional filters
    min_file_size: Optional[int] = None
    max_file_size: Optional[int] = None
    has_errors: Optional[bool] = None
    is_retriable: Optional[bool] = None
    processing_run_id: Optional[str] = None
    
    # Pagination
    limit: int = 100
    offset: int = 0
    
    # Sorting
    sort_by: SortField = SortField.LOG_DATE
    sort_order: SortOrder = SortOrder.DESC
    
    # Options
    include_summary: bool = False
    include_metrics: bool = False


@dataclass
class GetEventLogsResult:
    """
    Result of the get event logs query.
    
    Contains the requested event logs and optional metadata.
    """
    
    success: bool
    event_logs: List[EventLogDTO]
    
    # Pagination info
    total_count: int
    limit: int
    offset: int
    has_more: bool
    
    # Optional summary
    summary: Optional[EventLogSummaryDTO] = None
    
    # Optional metrics
    metrics: Optional[Dict[str, Any]] = None
    
    # Query metadata
    query_time_ms: Optional[float] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        data = {
            'success': self.success,
            'event_logs': [log.to_dict() for log in self.event_logs],
            'total_count': self.total_count,
            'limit': self.limit,
            'offset': self.offset,
            'has_more': self.has_more
        }
        
        if self.summary:
            data['summary'] = self.summary.to_dict()
        
        if self.metrics:
            data['metrics'] = self.metrics
        
        if self.query_time_ms:
            data['query_time_ms'] = self.query_time_ms
        
        return data


class GetEventLogsUseCase:
    """
    Use case for querying event logs.
    
    This use case handles retrieval of event logs based on various
    filter criteria, without modifying any data.
    """
    
    def __init__(
        self,
        event_log_repository: IEventLogRepository,
        metrics_port: IMetricsPort
    ):
        """
        Initialize the use case with required dependencies.
        
        Args:
            event_log_repository: Repository for event log queries
            metrics_port: Port for metrics collection
        """
        self.event_log_repository = event_log_repository
        self.metrics_port = metrics_port
    
    def execute(self, query: GetEventLogsQuery) -> GetEventLogsResult:
        """
        Execute the get event logs query.
        
        Args:
            query: The query containing filter parameters
            
        Returns:
            Result containing filtered event logs
        """
        start_time = datetime.utcnow()
        
        logger.info(f"Executing GetEventLogsQuery with filters: {query}")
        
        # Record query metrics
        self.metrics_port.increment_counter('event_logs_query_executed', labels={
            'organization_id': query.organization_id or 'all',
            'has_filters': str(self._has_filters(query))
        })
        
        try:
            # Build filter criteria
            filter_criteria = self._build_filter_criteria(query)
            
            # Query event logs from repository
            event_logs = self._query_event_logs(filter_criteria, query)
            
            # Get total count for pagination
            total_count = self._get_total_count(filter_criteria)
            
            # Convert entities to DTOs
            event_log_dtos = EventLogMapper.to_dto_list(event_logs)
            
            # Apply additional filtering on DTOs if needed
            event_log_dtos = self._apply_dto_filters(event_log_dtos, query)
            
            # Calculate pagination info
            has_more = (query.offset + len(event_log_dtos)) < total_count
            
            # Generate summary if requested
            summary = None
            if query.include_summary:
                summary = self._generate_summary(event_logs)
            
            # Collect metrics if requested
            metrics = None
            if query.include_metrics:
                metrics = self._collect_metrics(event_logs)
            
            # Calculate query time
            query_time = (datetime.utcnow() - start_time).total_seconds() * 1000
            
            # Record success metrics
            self.metrics_port.observe_histogram(
                'event_logs_query_duration_ms',
                query_time,
                labels={'result_count': str(len(event_log_dtos))}
            )
            
            return GetEventLogsResult(
                success=True,
                event_logs=event_log_dtos,
                total_count=total_count,
                limit=query.limit,
                offset=query.offset,
                has_more=has_more,
                summary=summary,
                metrics=metrics,
                query_time_ms=query_time
            )
            
        except Exception as e:
            logger.error(f"Error executing GetEventLogsQuery: {str(e)}")
            
            # Record failure metrics
            self.metrics_port.increment_counter('event_logs_query_failed')
            
            return GetEventLogsResult(
                success=False,
                event_logs=[],
                total_count=0,
                limit=query.limit,
                offset=query.offset,
                has_more=False,
                query_time_ms=(datetime.utcnow() - start_time).total_seconds() * 1000
            )
    
    def _has_filters(self, query: GetEventLogsQuery) -> bool:
        """Check if query has any filters applied."""
        return any([
            query.organization_id,
            query.event_types,
            query.processing_status,
            query.date_from,
            query.date_to,
            query.min_file_size,
            query.max_file_size,
            query.has_errors,
            query.is_retriable,
            query.processing_run_id
        ])
    
    def _build_filter_criteria(self, query: GetEventLogsQuery) -> Dict[str, Any]:
        """Build filter criteria for repository query."""
        criteria = {}
        
        if query.organization_id:
            criteria['organization_id'] = query.organization_id
        
        if query.event_types:
            criteria['event_types'] = [
                EventType.from_string(et) for et in query.event_types
            ]
        
        if query.processing_status:
            criteria['status'] = ProcessingStatus.from_string(query.processing_status)
        
        if query.date_from:
            criteria['date_from'] = query.date_from
        
        if query.date_to:
            criteria['date_to'] = query.date_to
        
        if query.processing_run_id:
            criteria['processing_run_id'] = query.processing_run_id
        
        return criteria
    
    def _query_event_logs(
        self,
        filter_criteria: Dict[str, Any],
        query: GetEventLogsQuery
    ) -> List[EventLog]:
        """Query event logs from repository."""
        # Determine which repository method to use based on filters
        
        if 'status' in filter_criteria:
            # Query by status
            logs = self.event_log_repository.find_by_status(
                status=filter_criteria['status'],
                limit=query.limit
            )
        elif 'organization_id' in filter_criteria and ('date_from' in filter_criteria or 'date_to' in filter_criteria):
            # Query by organization and date range
            logs = self.event_log_repository.find_by_organization_and_date_range(
                organization_id=filter_criteria['organization_id'],
                date_from=filter_criteria.get('date_from'),
                date_to=filter_criteria.get('date_to'),
                event_types=filter_criteria.get('event_types')
            )
        elif filter_criteria.get('event_types'):
            # Query pending for specific event types
            logs = self.event_log_repository.find_pending_for_processing(
                event_types=filter_criteria['event_types'],
                date_from=filter_criteria.get('date_from'),
                date_to=filter_criteria.get('date_to'),
                limit=query.limit
            )
        else:
            # Default: find pending for processing
            logs = self.event_log_repository.find_pending_for_processing(
                date_from=filter_criteria.get('date_from'),
                date_to=filter_criteria.get('date_to'),
                limit=query.limit
            )
        
        # Apply sorting
        logs = self._sort_logs(logs, query.sort_by, query.sort_order)
        
        # Apply pagination
        if query.offset > 0:
            logs = logs[query.offset:]
        if query.limit > 0:
            logs = logs[:query.limit]
        
        return logs
    
    def _get_total_count(self, filter_criteria: Dict[str, Any]) -> int:
        """Get total count of logs matching criteria."""
        # This is simplified - in production you'd have a count method
        # that doesn't load all entities
        if 'status' in filter_criteria:
            status_counts = self.event_log_repository.count_by_status(
                organization_id=filter_criteria.get('organization_id'),
                date_from=filter_criteria.get('date_from'),
                date_to=filter_criteria.get('date_to')
            )
            return status_counts.get(filter_criteria['status'], 0)
        
        # Default: return a count based on all matching criteria
        # In production, implement a proper count method in repository
        return 100  # Placeholder
    
    def _apply_dto_filters(
        self,
        dtos: List[EventLogDTO],
        query: GetEventLogsQuery
    ) -> List[EventLogDTO]:
        """Apply additional filters at DTO level."""
        filtered = dtos
        
        # Filter by file size
        if query.min_file_size is not None:
            filtered = [d for d in filtered if d.file_size >= query.min_file_size]
        
        if query.max_file_size is not None:
            filtered = [d for d in filtered if d.file_size <= query.max_file_size]
        
        # Filter by error status
        if query.has_errors is not None:
            if query.has_errors:
                filtered = [d for d in filtered if d.last_error is not None]
            else:
                filtered = [d for d in filtered if d.last_error is None]
        
        # Filter by retriability
        if query.is_retriable is not None:
            if query.is_retriable:
                filtered = [d for d in filtered if d.is_retriable]
            else:
                filtered = [d for d in filtered if not d.is_retriable]
        
        return filtered
    
    def _sort_logs(
        self,
        logs: List[EventLog],
        sort_by: SortField,
        sort_order: SortOrder
    ) -> List[EventLog]:
        """Sort event logs."""
        reverse = (sort_order == SortOrder.DESC)
        
        if sort_by == SortField.LOG_DATE:
            return sorted(logs, key=lambda x: x.log_date, reverse=reverse)
        elif sort_by == SortField.FILE_SIZE:
            return sorted(logs, key=lambda x: x.file_size, reverse=reverse)
        elif sort_by == SortField.PROCESSING_STATUS:
            return sorted(logs, key=lambda x: x.processing_status.value, reverse=reverse)
        elif sort_by == SortField.CREATED_DATE:
            return sorted(logs, key=lambda x: x.created_date or datetime.min, reverse=reverse)
        elif sort_by == SortField.PROCESSING_ATTEMPTS:
            return sorted(logs, key=lambda x: x.processing_attempts, reverse=reverse)
        elif sort_by == SortField.PROCESSED_RECORDS:
            return sorted(logs, key=lambda x: x.processed_records, reverse=reverse)
        
        return logs
    
    def _generate_summary(self, event_logs: List[EventLog]) -> EventLogSummaryDTO:
        """Generate summary statistics from event logs."""
        return EventLogMapper.to_summary_dto(event_logs)
    
    def _collect_metrics(self, event_logs: List[EventLog]) -> Dict[str, Any]:
        """Collect metrics from event logs."""
        metrics = {
            'total_logs': len(event_logs),
            'by_status': {},
            'by_event_type': {},
            'total_file_size_mb': sum(log.file_size for log in event_logs) / (1024 * 1024),
            'avg_file_size_mb': (sum(log.file_size for log in event_logs) / len(event_logs) / (1024 * 1024)) if event_logs else 0,
            'total_records': sum(log.records_count or 0 for log in event_logs),
            'total_processed_records': sum(log.processed_records for log in event_logs),
            'total_failed_records': sum(log.failed_records for log in event_logs),
            'avg_processing_attempts': (sum(log.processing_attempts for log in event_logs) / len(event_logs)) if event_logs else 0
        }
        
        # Count by status
        for log in event_logs:
            status = log.processing_status.value
            metrics['by_status'][status] = metrics['by_status'].get(status, 0) + 1
            
            event_type = log.event_type.value
            metrics['by_event_type'][event_type] = metrics['by_event_type'].get(event_type, 0) + 1
        
        # Calculate success rate
        if metrics['total_records'] > 0:
            metrics['success_rate'] = (metrics['total_processed_records'] / metrics['total_records']) * 100
        else:
            metrics['success_rate'] = 0
        
        return metrics