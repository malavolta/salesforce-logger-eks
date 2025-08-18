"""
ApiCall entity for the SalesforceLogs domain.

This module defines the ApiCall entity following DDD patterns.
No external dependencies - pure Python domain logic.
"""

from datetime import datetime
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
import re

from ..exceptions.domain_exceptions import (
    EntityValidationError,
    InvariantViolationError
)


@dataclass
class ApiCall:
    """
    ApiCall entity representing a single API call from Salesforce Event Logs.
    
    This entity encapsulates business logic related to API call analysis,
    performance monitoring, and error tracking.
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
    db_cpu_time_ms: Optional[int] = None
    
    # API details
    api_type: Optional[str] = None  # SOAP, REST, Bulk, etc.
    api_version: Optional[str] = None
    entity_name: Optional[str] = None  # Salesforce object accessed
    operation: Optional[str] = None  # CRUD operation
    
    # User context
    user_type: Optional[str] = None
    session_key: Optional[str] = None
    client_ip: Optional[str] = None
    user_agent: Optional[str] = None
    
    # Processing metrics
    rows_processed: Optional[int] = None
    number_fields: Optional[int] = None
    
    # Error information
    error_message: Optional[str] = None
    error_code: Optional[str] = None
    
    # Metadata
    processed_at: datetime = field(default_factory=datetime.utcnow)
    processing_run_id: Optional[str] = None
    
    # Configuration thresholds
    slow_request_threshold_ms: int = 5000  # 5 seconds
    very_slow_request_threshold_ms: int = 30000  # 30 seconds
    large_response_threshold_bytes: int = 10_485_760  # 10 MB
    
    def __post_init__(self):
        """Validate entity after initialization."""
        self._validate_invariants()
    
    def _validate_invariants(self):
        """
        Validate domain invariants for ApiCall.
        
        Raises:
            InvariantViolationError: If any invariant is violated
        """
        # Identity must be present
        if not self.request_id:
            raise InvariantViolationError("ApiCall must have a request_id")
        
        if not self.event_log_id:
            raise InvariantViolationError("ApiCall must have an event_log_id")
        
        # Endpoint and method must be present
        if not self.endpoint:
            raise InvariantViolationError("ApiCall must have an endpoint")
        
        if not self.method:
            raise InvariantViolationError("ApiCall must have a method")
        
        # Status code must be valid HTTP status
        if not (100 <= self.status_code <= 599):
            raise InvariantViolationError(
                f"Invalid HTTP status code: {self.status_code}"
            )
        
        # Response time must be non-negative
        if self.response_time_ms < 0:
            raise InvariantViolationError("Response time cannot be negative")
        
        # Sizes must be non-negative if present
        if self.request_size is not None and self.request_size < 0:
            raise InvariantViolationError("Request size cannot be negative")
        
        if self.response_size is not None and self.response_size < 0:
            raise InvariantViolationError("Response size cannot be negative")
        
        # CPU times must be non-negative if present
        if self.cpu_time_ms is not None and self.cpu_time_ms < 0:
            raise InvariantViolationError("CPU time cannot be negative")
        
        # DB times must be non-negative if present
        if self.db_time_ms is not None and self.db_time_ms < 0:
            raise InvariantViolationError("Database time cannot be negative")
        
        # Rows processed must be non-negative if present
        if self.rows_processed is not None and self.rows_processed < 0:
            raise InvariantViolationError("Rows processed cannot be negative")
    
    def is_successful(self) -> bool:
        """
        Check if the API call was successful.
        
        Returns:
            True if the call succeeded (2xx status code)
        """
        return 200 <= self.status_code < 300
    
    def is_client_error(self) -> bool:
        """
        Check if the API call failed due to client error.
        
        Returns:
            True if client error (4xx status code)
        """
        return 400 <= self.status_code < 500
    
    def is_server_error(self) -> bool:
        """
        Check if the API call failed due to server error.
        
        Returns:
            True if server error (5xx status code)
        """
        return 500 <= self.status_code < 600
    
    def is_slow_request(self) -> bool:
        """
        Check if this request is considered slow.
        
        Returns:
            True if response time exceeds slow threshold
        """
        return self.response_time_ms > self.slow_request_threshold_ms
    
    def is_very_slow_request(self) -> bool:
        """
        Check if this request is considered very slow.
        
        Returns:
            True if response time exceeds very slow threshold
        """
        return self.response_time_ms > self.very_slow_request_threshold_ms
    
    def is_large_response(self) -> bool:
        """
        Check if the response size is considered large.
        
        Returns:
            True if response size exceeds threshold
        """
        if self.response_size is None:
            return False
        return self.response_size > self.large_response_threshold_bytes
    
    def get_performance_category(self) -> str:
        """
        Categorize the request performance.
        
        Returns:
            Performance category: 'fast', 'normal', 'slow', or 'very_slow'
        """
        if self.response_time_ms < 1000:
            return 'fast'
        elif self.response_time_ms < self.slow_request_threshold_ms:
            return 'normal'
        elif self.response_time_ms < self.very_slow_request_threshold_ms:
            return 'slow'
        else:
            return 'very_slow'
    
    def get_error_category(self) -> Optional[str]:
        """
        Categorize the error type if the request failed.
        
        Returns:
            Error category or None if successful
        """
        if self.is_successful():
            return None
        
        # Common Salesforce API error categories
        if self.status_code == 400:
            return 'bad_request'
        elif self.status_code == 401:
            return 'unauthorized'
        elif self.status_code == 403:
            return 'forbidden'
        elif self.status_code == 404:
            return 'not_found'
        elif self.status_code == 429:
            return 'rate_limited'
        elif self.status_code == 500:
            return 'internal_server_error'
        elif self.status_code == 503:
            return 'service_unavailable'
        else:
            return 'other_error'
    
    def get_normalized_endpoint(self) -> str:
        """
        Get normalized endpoint for grouping and metrics.
        
        Removes IDs and variable parts from the endpoint path.
        
        Returns:
            Normalized endpoint string
        """
        endpoint = self.endpoint
        
        # Remove query parameters
        if '?' in endpoint:
            endpoint = endpoint.split('?')[0]
        
        # Normalize Salesforce-specific patterns
        patterns = [
            # Salesforce record IDs (15 or 18 character)
            (r'/[a-zA-Z0-9]{15,18}(?=/|$)', '/{id}'),
            # API versions
            (r'/v\d+\.\d+/', '/vX.X/'),
            # Object names in paths
            (r'/sobjects/[^/]+/', '/sobjects/{object}/'),
            # Composite request IDs
            (r'/composite/subrequest/[^/]+', '/composite/subrequest/{id}'),
            # Batch IDs
            (r'/batch/[^/]+', '/batch/{id}'),
            # Job IDs
            (r'/job/[^/]+', '/job/{id}'),
        ]
        
        for pattern, replacement in patterns:
            endpoint = re.sub(pattern, replacement, endpoint)
        
        return endpoint
    
    def get_operation_type(self) -> str:
        """
        Determine the CRUD operation type from method and endpoint.
        
        Returns:
            Operation type: 'create', 'read', 'update', 'delete', or 'other'
        """
        method_upper = self.method.upper()
        
        # Standard REST mappings
        if method_upper == 'POST':
            return 'create'
        elif method_upper == 'GET':
            return 'read'
        elif method_upper in ('PUT', 'PATCH'):
            return 'update'
        elif method_upper == 'DELETE':
            return 'delete'
        
        # Check SOAP operations if present
        if self.operation:
            operation_lower = self.operation.lower()
            if 'create' in operation_lower or 'insert' in operation_lower:
                return 'create'
            elif 'query' in operation_lower or 'retrieve' in operation_lower or 'describe' in operation_lower:
                return 'read'
            elif 'update' in operation_lower or 'upsert' in operation_lower:
                return 'update'
            elif 'delete' in operation_lower:
                return 'delete'
        
        return 'other'
    
    def calculate_efficiency_score(self) -> float:
        """
        Calculate an efficiency score for the API call.
        
        Score is based on response time, CPU usage, and database time.
        Lower scores are better.
        
        Returns:
            Efficiency score (0-100)
        """
        score = 0.0
        
        # Response time component (0-40 points)
        if self.response_time_ms < 100:
            response_score = 0
        elif self.response_time_ms < 1000:
            response_score = 10
        elif self.response_time_ms < 5000:
            response_score = 20
        elif self.response_time_ms < 10000:
            response_score = 30
        else:
            response_score = 40
        
        score += response_score
        
        # CPU efficiency component (0-30 points)
        if self.cpu_time_ms is not None and self.response_time_ms > 0:
            cpu_ratio = self.cpu_time_ms / self.response_time_ms
            if cpu_ratio < 0.3:
                cpu_score = 0
            elif cpu_ratio < 0.5:
                cpu_score = 10
            elif cpu_ratio < 0.7:
                cpu_score = 20
            else:
                cpu_score = 30
            score += cpu_score
        
        # Database efficiency component (0-30 points)
        if self.db_time_ms is not None and self.response_time_ms > 0:
            # Convert microseconds to milliseconds for comparison
            db_time_ms = self.db_time_ms / 1000
            db_ratio = db_time_ms / self.response_time_ms
            if db_ratio < 0.3:
                db_score = 0
            elif db_ratio < 0.5:
                db_score = 10
            elif db_ratio < 0.7:
                db_score = 20
            else:
                db_score = 30
            score += db_score
        
        return min(score, 100.0)
    
    def get_performance_issues(self) -> List[str]:
        """
        Identify performance issues with this API call.
        
        Returns:
            List of identified performance issues
        """
        issues = []
        
        if self.is_very_slow_request():
            issues.append(f"Very slow response time: {self.response_time_ms}ms")
        elif self.is_slow_request():
            issues.append(f"Slow response time: {self.response_time_ms}ms")
        
        if self.cpu_time_ms and self.response_time_ms > 0:
            cpu_ratio = self.cpu_time_ms / self.response_time_ms
            if cpu_ratio > 0.8:
                issues.append(f"High CPU usage: {cpu_ratio:.1%} of response time")
        
        if self.db_time_ms and self.response_time_ms > 0:
            db_time_ms = self.db_time_ms / 1000
            db_ratio = db_time_ms / self.response_time_ms
            if db_ratio > 0.7:
                issues.append(f"High database time: {db_ratio:.1%} of response time")
        
        if self.is_large_response():
            size_mb = self.response_size / 1_048_576
            issues.append(f"Large response size: {size_mb:.1f} MB")
        
        if self.rows_processed and self.rows_processed > 10000:
            issues.append(f"Large dataset: {self.rows_processed} rows processed")
        
        if not self.is_successful():
            error_cat = self.get_error_category()
            issues.append(f"Request failed: {self.status_code} ({error_cat})")
        
        return issues
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert entity to dictionary representation.
        
        Returns:
            Dictionary containing entity data
        """
        return {
            'request_id': self.request_id,
            'event_log_id': self.event_log_id,
            'endpoint': self.endpoint,
            'method': self.method,
            'timestamp': self.timestamp.isoformat(),
            'organization_id': self.organization_id,
            'user_id': self.user_id,
            'status_code': self.status_code,
            'response_time_ms': self.response_time_ms,
            'request_size': self.request_size,
            'response_size': self.response_size,
            'cpu_time_ms': self.cpu_time_ms,
            'db_time_ms': self.db_time_ms,
            'db_cpu_time_ms': self.db_cpu_time_ms,
            'api_type': self.api_type,
            'api_version': self.api_version,
            'entity_name': self.entity_name,
            'operation': self.operation,
            'user_type': self.user_type,
            'session_key': self.session_key,
            'client_ip': self.client_ip,
            'user_agent': self.user_agent,
            'rows_processed': self.rows_processed,
            'number_fields': self.number_fields,
            'error_message': self.error_message,
            'error_code': self.error_code,
            'processed_at': self.processed_at.isoformat(),
            'processing_run_id': self.processing_run_id,
            'is_successful': self.is_successful(),
            'is_slow': self.is_slow_request(),
            'performance_category': self.get_performance_category(),
            'normalized_endpoint': self.get_normalized_endpoint()
        }
    
    def __str__(self) -> str:
        """String representation of the API call."""
        return (
            f"ApiCall({self.method} {self.get_normalized_endpoint()}, "
            f"status={self.status_code}, time={self.response_time_ms}ms)"
        )
    
    def __repr__(self) -> str:
        """Developer-friendly representation."""
        return (
            f"ApiCall(request_id='{self.request_id}', endpoint='{self.endpoint}', "
            f"method='{self.method}', status_code={self.status_code})"
        )