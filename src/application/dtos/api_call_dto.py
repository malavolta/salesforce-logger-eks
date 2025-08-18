"""
ApiCall DTO for the Application Layer.

This module defines the Data Transfer Object for ApiCall entities,
used to transfer API call data between layers.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, asdict


@dataclass
class ApiCallDTO:
    """
    Data Transfer Object for ApiCall information.
    
    This DTO is used to transfer API call data between layers
    without exposing the domain entity directly.
    """
    
    # Identity
    request_id: str
    event_log_id: str
    
    # Core attributes
    endpoint: str
    method: str
    timestamp: datetime
    organization_id: str
    user_id: str
    
    # Response information
    status_code: int
    response_time_ms: int
    
    # Optional attributes
    request_size: Optional[int] = None
    response_size: Optional[int] = None
    cpu_time_ms: Optional[int] = None
    db_time_ms: Optional[int] = None
    
    # API details
    api_type: Optional[str] = None
    api_version: Optional[str] = None
    entity_name: Optional[str] = None
    operation: Optional[str] = None
    
    # User context
    user_type: Optional[str] = None
    client_ip: Optional[str] = None
    user_agent: Optional[str] = None
    
    # Processing metrics
    rows_processed: Optional[int] = None
    
    # Error information
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    
    # Calculated fields
    is_successful: bool = False
    is_slow: bool = False
    performance_category: Optional[str] = None
    normalized_endpoint: Optional[str] = None
    operation_type: Optional[str] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert DTO to dictionary."""
        data = asdict(self)
        
        # Convert datetime to ISO format string
        if data['timestamp']:
            data['timestamp'] = data['timestamp'].isoformat()
        
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'ApiCallDTO':
        """
        Create DTO from dictionary.
        
        Args:
            data: Dictionary containing DTO fields
            
        Returns:
            ApiCallDTO instance
        """
        # Convert ISO format string back to datetime
        if 'timestamp' in data and isinstance(data['timestamp'], str):
            data['timestamp'] = datetime.fromisoformat(data['timestamp'])
        
        return cls(**data)
    
    def get_error_category(self) -> Optional[str]:
        """Get the category of error if the call failed."""
        if self.is_successful:
            return None
        
        if 400 <= self.status_code < 500:
            return 'client_error'
        elif 500 <= self.status_code < 600:
            return 'server_error'
        else:
            return 'unknown_error'


@dataclass
class ApiCallBatchDTO:
    """
    DTO for a batch of API calls.
    
    Used when processing multiple API calls together.
    """
    
    event_log_id: str
    api_calls: List[ApiCallDTO]
    batch_size: int
    processing_run_id: str
    processed_at: datetime
    
    # Statistics
    total_calls: int
    successful_calls: int
    failed_calls: int
    slow_calls: int
    
    # Performance metrics
    avg_response_time_ms: Optional[float] = None
    max_response_time_ms: Optional[int] = None
    min_response_time_ms: Optional[int] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert batch DTO to dictionary."""
        return {
            'event_log_id': self.event_log_id,
            'batch_size': self.batch_size,
            'processing_run_id': self.processing_run_id,
            'processed_at': self.processed_at.isoformat(),
            'total_calls': self.total_calls,
            'successful_calls': self.successful_calls,
            'failed_calls': self.failed_calls,
            'slow_calls': self.slow_calls,
            'avg_response_time_ms': self.avg_response_time_ms,
            'max_response_time_ms': self.max_response_time_ms,
            'min_response_time_ms': self.min_response_time_ms,
            'api_calls': [call.to_dict() for call in self.api_calls]
        }


@dataclass
class ApiCallStatisticsDTO:
    """
    DTO for API call statistics.
    
    Used for analytics and reporting.
    """
    
    # Time range
    start_time: datetime
    end_time: datetime
    
    # Volume metrics
    total_calls: int
    unique_endpoints: int
    unique_users: int
    
    # Success metrics
    successful_calls: int
    failed_calls: int
    success_rate: float
    
    # Performance metrics
    avg_response_time_ms: float
    median_response_time_ms: float
    p95_response_time_ms: float
    p99_response_time_ms: float
    
    # Error breakdown
    client_errors: int  # 4xx
    server_errors: int  # 5xx
    timeout_errors: int
    
    # Top lists
    top_endpoints: List[Dict[str, Any]]  # endpoint, count, avg_time
    top_users: List[Dict[str, Any]]  # user_id, count, avg_time
    top_errors: List[Dict[str, Any]]  # error_code, count, endpoint
    slowest_endpoints: List[Dict[str, Any]]  # endpoint, avg_time, count
    
    # Breakdown by API type
    calls_by_api_type: Optional[Dict[str, int]] = None
    
    # Breakdown by operation type
    calls_by_operation: Optional[Dict[str, int]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert statistics to dictionary."""
        data = asdict(self)
        
        # Convert datetime objects to ISO format
        data['start_time'] = data['start_time'].isoformat()
        data['end_time'] = data['end_time'].isoformat()
        
        return data


@dataclass
class ApiCallFilterDTO:
    """
    DTO for filtering API call queries.
    
    Used to pass filter criteria to query use cases.
    """
    
    # Basic filters
    organization_id: Optional[str] = None
    event_log_id: Optional[str] = None
    user_id: Optional[str] = None
    
    # Time filters
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    
    # Endpoint filters
    endpoint: Optional[str] = None
    endpoint_pattern: Optional[str] = None  # regex pattern
    method: Optional[str] = None
    
    # Status filters
    status_code: Optional[int] = None
    status_category: Optional[str] = None  # 'success', 'client_error', 'server_error'
    
    # Performance filters
    min_response_time_ms: Optional[int] = None
    max_response_time_ms: Optional[int] = None
    is_slow: Optional[bool] = None
    
    # API type filters
    api_type: Optional[str] = None
    api_version: Optional[str] = None
    entity_name: Optional[str] = None
    operation: Optional[str] = None
    
    # Pagination
    limit: Optional[int] = None
    offset: Optional[int] = None
    
    # Sorting
    sort_by: Optional[str] = None
    sort_order: str = 'asc'
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert filter to dictionary."""
        data = {}
        
        for key, value in asdict(self).items():
            if value is not None:
                if isinstance(value, datetime):
                    data[key] = value.isoformat()
                else:
                    data[key] = value
        
        return data