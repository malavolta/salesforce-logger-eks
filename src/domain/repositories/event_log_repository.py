"""
EventLog repository interface for the SalesforceLogs domain.

This module defines the abstract repository interface for EventLog entities
following DDD patterns. This is a pure interface with no implementation.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional, Dict, Any

from ..entities import EventLog
from ..value_objects import EventType, ProcessingStatus


class IEventLogRepository(ABC):
    """
    Abstract repository interface for EventLog aggregate.
    
    This interface defines the contract for persistence operations
    on EventLog entities. Implementations should handle the mapping
    between domain entities and storage mechanisms.
    """
    
    @abstractmethod
    def save(self, event_log: EventLog) -> EventLog:
        """
        Save an EventLog entity.
        
        Creates a new record or updates an existing one.
        Should handle optimistic concurrency control using the version field.
        
        Args:
            event_log: The EventLog entity to save
            
        Returns:
            The saved EventLog with updated metadata
            
        Raises:
            ConcurrencyConflictError: If version conflict detected
            DomainException: If save operation fails
        """
        pass
    
    @abstractmethod
    def find_by_id(self, event_log_id: str) -> Optional[EventLog]:
        """
        Find an EventLog by its ID.
        
        Args:
            event_log_id: The unique identifier of the EventLog
            
        Returns:
            The EventLog if found, None otherwise
        """
        pass
    
    @abstractmethod
    def find_by_status(
        self,
        status: ProcessingStatus,
        limit: Optional[int] = None
    ) -> List[EventLog]:
        """
        Find EventLogs by processing status.
        
        Args:
            status: The processing status to filter by
            limit: Maximum number of results to return
            
        Returns:
            List of EventLogs matching the status
        """
        pass
    
    @abstractmethod
    def find_pending_for_processing(
        self,
        event_types: Optional[List[EventType]] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: Optional[int] = None
    ) -> List[EventLog]:
        """
        Find EventLogs that are pending processing.
        
        This method should return logs in priority order for processing,
        considering factors like retry status, age, and event type.
        
        Args:
            event_types: Filter by specific event types
            date_from: Filter by minimum log date
            date_to: Filter by maximum log date
            limit: Maximum number of results to return
            
        Returns:
            List of EventLogs ready for processing
        """
        pass
    
    @abstractmethod
    def find_by_organization_and_date_range(
        self,
        organization_id: str,
        date_from: datetime,
        date_to: datetime,
        event_types: Optional[List[EventType]] = None
    ) -> List[EventLog]:
        """
        Find EventLogs for an organization within a date range.
        
        Args:
            organization_id: The Salesforce organization ID
            date_from: Start date (inclusive)
            date_to: End date (inclusive)
            event_types: Optional filter by event types
            
        Returns:
            List of EventLogs matching the criteria
        """
        pass
    
    @abstractmethod
    def find_failed_for_retry(
        self,
        max_attempts: int = 3,
        limit: Optional[int] = None
    ) -> List[EventLog]:
        """
        Find failed EventLogs eligible for retry.
        
        Args:
            max_attempts: Maximum retry attempts threshold
            limit: Maximum number of results to return
            
        Returns:
            List of EventLogs that can be retried
        """
        pass
    
    @abstractmethod
    def exists(
        self,
        organization_id: str,
        event_type: EventType,
        log_date: datetime
    ) -> bool:
        """
        Check if an EventLog exists for the given criteria.
        
        Useful for preventing duplicate processing.
        
        Args:
            organization_id: The Salesforce organization ID
            event_type: The type of event
            log_date: The date of the log
            
        Returns:
            True if an EventLog exists, False otherwise
        """
        pass
    
    @abstractmethod
    def count_by_status(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[ProcessingStatus, int]:
        """
        Count EventLogs grouped by processing status.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            
        Returns:
            Dictionary mapping ProcessingStatus to count
        """
        pass
    
    @abstractmethod
    def get_processing_statistics(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Get processing statistics for EventLogs.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            
        Returns:
            Dictionary containing statistics like:
            - total_logs: Total number of logs
            - processed_logs: Number of processed logs
            - failed_logs: Number of failed logs
            - total_records: Total records across all logs
            - total_bytes: Total file size in bytes
            - avg_processing_time: Average processing duration
            - success_rate: Percentage of successful processing
        """
        pass
    
    @abstractmethod
    def delete_expired(
        self,
        retention_days: Optional[int] = None
    ) -> int:
        """
        Delete expired EventLogs based on retention policy.
        
        If retention_days is not specified, uses the retention
        period from each event type's configuration.
        
        Args:
            retention_days: Override retention period in days
            
        Returns:
            Number of EventLogs deleted
        """
        pass
    
    @abstractmethod
    def lock_for_processing(
        self,
        event_log_id: str,
        processing_run_id: str,
        timeout_seconds: int = 300
    ) -> bool:
        """
        Acquire a lock for processing an EventLog.
        
        Implements distributed locking to prevent concurrent processing
        of the same log by multiple workers.
        
        Args:
            event_log_id: The EventLog to lock
            processing_run_id: The processing run acquiring the lock
            timeout_seconds: Lock timeout in seconds
            
        Returns:
            True if lock acquired, False if already locked
        """
        pass
    
    @abstractmethod
    def release_lock(
        self,
        event_log_id: str,
        processing_run_id: str
    ) -> bool:
        """
        Release a processing lock on an EventLog.
        
        Args:
            event_log_id: The EventLog to unlock
            processing_run_id: The processing run releasing the lock
            
        Returns:
            True if lock released, False if not held by this run
        """
        pass
    
    @abstractmethod
    def batch_save(self, event_logs: List[EventLog]) -> List[EventLog]:
        """
        Save multiple EventLog entities in a batch.
        
        Optimized for bulk operations during initial discovery
        or batch updates.
        
        Args:
            event_logs: List of EventLog entities to save
            
        Returns:
            List of saved EventLogs with updated metadata
            
        Raises:
            DomainException: If batch save operation fails
        """
        pass
    
    @abstractmethod
    def find_stale_processing(
        self,
        timeout_hours: int = 2
    ) -> List[EventLog]:
        """
        Find EventLogs stuck in processing state.
        
        Identifies logs that have been processing for too long
        and may need intervention.
        
        Args:
            timeout_hours: Hours after which processing is considered stale
            
        Returns:
            List of EventLogs with stale processing status
        """
        pass