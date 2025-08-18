"""
ApiCall repository interface for the SalesforceLogs domain.

This module defines the abstract repository interface for ApiCall entities
following DDD patterns. This is a pure interface with no implementation.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional, Dict, Any, Tuple

from ..entities import ApiCall


class IApiCallRepository(ABC):
    """
    Abstract repository interface for ApiCall entity.
    
    This interface defines the contract for persistence operations
    on ApiCall entities. Implementations should handle efficient
    storage and retrieval of potentially large volumes of API call data.
    """
    
    @abstractmethod
    def save(self, api_call: ApiCall) -> ApiCall:
        """
        Save an ApiCall entity.
        
        Args:
            api_call: The ApiCall entity to save
            
        Returns:
            The saved ApiCall
            
        Raises:
            DomainException: If save operation fails
        """
        pass
    
    @abstractmethod
    def batch_save(self, api_calls: List[ApiCall]) -> int:
        """
        Save multiple ApiCall entities in a batch.
        
        Optimized for high-volume inserts during log processing.
        
        Args:
            api_calls: List of ApiCall entities to save
            
        Returns:
            Number of ApiCalls successfully saved
            
        Raises:
            DomainException: If batch save operation fails
        """
        pass
    
    @abstractmethod
    def find_by_request_id(self, request_id: str) -> Optional[ApiCall]:
        """
        Find an ApiCall by its request ID.
        
        Args:
            request_id: The unique request identifier
            
        Returns:
            The ApiCall if found, None otherwise
        """
        pass
    
    @abstractmethod
    def find_by_event_log_id(
        self,
        event_log_id: str,
        limit: Optional[int] = None,
        offset: Optional[int] = None
    ) -> List[ApiCall]:
        """
        Find all ApiCalls from a specific EventLog.
        
        Args:
            event_log_id: The EventLog identifier
            limit: Maximum number of results
            offset: Number of results to skip
            
        Returns:
            List of ApiCalls from the specified EventLog
        """
        pass
    
    @abstractmethod
    def find_by_criteria(
        self,
        organization_id: Optional[str] = None,
        user_id: Optional[str] = None,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        status_code: Optional[int] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        min_response_time_ms: Optional[int] = None,
        max_response_time_ms: Optional[int] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        order_by: Optional[str] = None
    ) -> List[ApiCall]:
        """
        Find ApiCalls matching specified criteria.
        
        Args:
            organization_id: Filter by organization
            user_id: Filter by user
            endpoint: Filter by endpoint (supports wildcards)
            method: Filter by HTTP method
            status_code: Filter by status code
            date_from: Filter by minimum timestamp
            date_to: Filter by maximum timestamp
            min_response_time_ms: Filter by minimum response time
            max_response_time_ms: Filter by maximum response time
            limit: Maximum number of results
            offset: Number of results to skip
            order_by: Sort order (e.g., 'timestamp', '-response_time_ms')
            
        Returns:
            List of ApiCalls matching the criteria
        """
        pass
    
    @abstractmethod
    def find_slow_requests(
        self,
        threshold_ms: int = 5000,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: Optional[int] = None
    ) -> List[ApiCall]:
        """
        Find slow API requests exceeding the threshold.
        
        Args:
            threshold_ms: Response time threshold in milliseconds
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            limit: Maximum number of results
            
        Returns:
            List of slow ApiCalls ordered by response time (slowest first)
        """
        pass
    
    @abstractmethod
    def find_failed_requests(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        error_categories: Optional[List[str]] = None,
        limit: Optional[int] = None
    ) -> List[ApiCall]:
        """
        Find failed API requests.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            error_categories: Optional filter by error categories
            limit: Maximum number of results
            
        Returns:
            List of failed ApiCalls
        """
        pass
    
    @abstractmethod
    def get_endpoint_statistics(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        group_by_method: bool = True
    ) -> List[Dict[str, Any]]:
        """
        Get statistics grouped by endpoint.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            group_by_method: Whether to group by HTTP method as well
            
        Returns:
            List of statistics dictionaries containing:
            - endpoint: The normalized endpoint
            - method: HTTP method (if group_by_method=True)
            - total_calls: Total number of calls
            - successful_calls: Number of successful calls
            - failed_calls: Number of failed calls
            - avg_response_time_ms: Average response time
            - p50_response_time_ms: Median response time
            - p95_response_time_ms: 95th percentile response time
            - p99_response_time_ms: 99th percentile response time
            - total_request_bytes: Total request size
            - total_response_bytes: Total response size
        """
        pass
    
    @abstractmethod
    def get_user_statistics(
        self,
        organization_id: str,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        top_n: int = 100
    ) -> List[Dict[str, Any]]:
        """
        Get API usage statistics by user.
        
        Args:
            organization_id: Organization to analyze
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            top_n: Number of top users to return
            
        Returns:
            List of user statistics containing:
            - user_id: User identifier
            - total_calls: Total API calls
            - unique_endpoints: Number of unique endpoints accessed
            - avg_response_time_ms: Average response time
            - error_rate: Percentage of failed calls
            - total_bytes_transferred: Total data transferred
        """
        pass
    
    @abstractmethod
    def get_time_series_metrics(
        self,
        organization_id: Optional[str] = None,
        date_from: datetime = None,
        date_to: datetime = None,
        interval: str = 'hour',
        metrics: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Get time-series metrics for API calls.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Start of time range
            date_to: End of time range
            interval: Time interval ('minute', 'hour', 'day')
            metrics: Metrics to include (defaults to all)
            
        Returns:
            List of time buckets with metrics:
            - timestamp: Start of time bucket
            - total_calls: Number of calls in bucket
            - successful_calls: Number of successful calls
            - failed_calls: Number of failed calls
            - avg_response_time_ms: Average response time
            - p95_response_time_ms: 95th percentile response time
            - total_bytes: Total bytes transferred
        """
        pass
    
    @abstractmethod
    def get_error_distribution(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[str, int]:
        """
        Get distribution of errors by status code.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            
        Returns:
            Dictionary mapping status codes to counts
        """
        pass
    
    @abstractmethod
    def find_anomalies(
        self,
        organization_id: str,
        date_from: datetime,
        date_to: datetime,
        deviation_threshold: float = 3.0
    ) -> List[ApiCall]:
        """
        Find API calls with anomalous behavior.
        
        Identifies calls with response times significantly deviating
        from the norm for their endpoint.
        
        Args:
            organization_id: Organization to analyze
            date_from: Start of analysis period
            date_to: End of analysis period
            deviation_threshold: Number of standard deviations for anomaly
            
        Returns:
            List of anomalous ApiCalls
        """
        pass
    
    @abstractmethod
    def count(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> int:
        """
        Count total number of ApiCalls.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            
        Returns:
            Total count of ApiCalls matching criteria
        """
        pass
    
    @abstractmethod
    def delete_by_event_log_id(self, event_log_id: str) -> int:
        """
        Delete all ApiCalls associated with an EventLog.
        
        Used for cleanup or reprocessing scenarios.
        
        Args:
            event_log_id: The EventLog identifier
            
        Returns:
            Number of ApiCalls deleted
        """
        pass
    
    @abstractmethod
    def delete_expired(
        self,
        retention_days: int = 90
    ) -> int:
        """
        Delete expired ApiCalls based on retention policy.
        
        Args:
            retention_days: Number of days to retain API calls
            
        Returns:
            Number of ApiCalls deleted
        """
        pass
    
    @abstractmethod
    def get_performance_percentiles(
        self,
        endpoint: str,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        percentiles: Optional[List[float]] = None
    ) -> Dict[float, float]:
        """
        Calculate response time percentiles for an endpoint.
        
        Args:
            endpoint: The endpoint to analyze
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            percentiles: List of percentiles to calculate (default: [50, 75, 90, 95, 99])
            
        Returns:
            Dictionary mapping percentile to response time in ms
        """
        pass