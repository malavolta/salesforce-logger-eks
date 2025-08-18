"""
EventLog DTO for the Application Layer.

This module defines the Data Transfer Object for EventLog entities,
used to transfer data between layers without exposing domain entities.
"""

from datetime import datetime
from typing import Optional, Dict, Any
from dataclasses import dataclass, asdict


@dataclass
class EventLogDTO:
    """
    Data Transfer Object for EventLog information.
    
    This DTO is used to transfer event log data between layers
    without exposing the domain entity directly.
    """
    
    id: str
    event_type: str
    log_date: datetime
    file_size: int
    organization_id: str
    processing_status: str
    
    # Optional fields
    log_file_url: Optional[str] = None
    records_count: Optional[int] = None
    created_date: Optional[datetime] = None
    
    # Processing information
    processing_started_at: Optional[datetime] = None
    processing_completed_at: Optional[datetime] = None
    processing_attempts: int = 0
    last_error: Optional[str] = None
    processed_records: int = 0
    failed_records: int = 0
    processing_run_id: Optional[str] = None
    
    # Calculated fields
    processing_duration_seconds: Optional[float] = None
    success_rate: Optional[float] = None
    is_retriable: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert DTO to dictionary."""
        data = asdict(self)
        
        # Convert datetime objects to ISO format strings
        for key, value in data.items():
            if isinstance(value, datetime):
                data[key] = value.isoformat()
        
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'EventLogDTO':
        """
        Create DTO from dictionary.
        
        Args:
            data: Dictionary containing DTO fields
            
        Returns:
            EventLogDTO instance
        """
        # Convert ISO format strings back to datetime objects
        datetime_fields = [
            'log_date', 'created_date', 'processing_started_at',
            'processing_completed_at'
        ]
        
        for field in datetime_fields:
            if field in data and data[field] is not None:
                if isinstance(data[field], str):
                    data[field] = datetime.fromisoformat(data[field])
        
        return cls(**data)
    
    def is_processable(self) -> bool:
        """Check if the event log can be processed."""
        return self.processing_status in ['PENDING', 'RETRYING']
    
    def is_completed(self) -> bool:
        """Check if processing is completed."""
        return self.processing_status == 'COMPLETED'
    
    def is_failed(self) -> bool:
        """Check if processing has failed."""
        return self.processing_status == 'FAILED'
    
    def get_retry_count(self) -> int:
        """Get the number of retry attempts."""
        return max(0, self.processing_attempts - 1)


@dataclass
class EventLogSummaryDTO:
    """
    Summary DTO for EventLog statistics.
    
    Used for dashboard and reporting purposes.
    """
    
    total_logs: int
    pending_logs: int
    processing_logs: int
    completed_logs: int
    failed_logs: int
    skipped_logs: int
    
    total_records: int
    processed_records: int
    failed_records: int
    
    total_size_bytes: int
    average_processing_time_seconds: Optional[float] = None
    success_rate_percentage: Optional[float] = None
    
    # Time range
    earliest_log_date: Optional[datetime] = None
    latest_log_date: Optional[datetime] = None
    
    # By event type breakdown
    logs_by_type: Optional[Dict[str, int]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert DTO to dictionary."""
        data = asdict(self)
        
        # Convert datetime objects to ISO format strings
        if data['earliest_log_date']:
            data['earliest_log_date'] = data['earliest_log_date'].isoformat()
        if data['latest_log_date']:
            data['latest_log_date'] = data['latest_log_date'].isoformat()
        
        return data


@dataclass
class EventLogFilterDTO:
    """
    DTO for filtering EventLog queries.
    
    Used to pass filter criteria to query use cases.
    """
    
    organization_id: Optional[str] = None
    event_types: Optional[list[str]] = None
    processing_status: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    
    # Pagination
    limit: Optional[int] = None
    offset: Optional[int] = None
    
    # Sorting
    sort_by: Optional[str] = None  # field name
    sort_order: str = 'asc'  # 'asc' or 'desc'
    
    # Additional filters
    min_file_size: Optional[int] = None
    max_file_size: Optional[int] = None
    has_errors: Optional[bool] = None
    is_retriable: Optional[bool] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert filter to dictionary for query building."""
        data = {}
        
        for key, value in asdict(self).items():
            if value is not None:
                if isinstance(value, datetime):
                    data[key] = value.isoformat()
                else:
                    data[key] = value
        
        return data