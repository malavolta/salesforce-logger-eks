"""
ProcessingRun repository interface for the SalesforceLogs domain.

This module defines the abstract repository interface for ProcessingRun aggregate
following DDD patterns. This is a pure interface with no implementation.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Optional, Dict, Any

from ..entities import ProcessingRun, RunStatus


class IProcessingRunRepository(ABC):
    """
    Abstract repository interface for ProcessingRun aggregate.
    
    This interface defines the contract for persistence operations
    on ProcessingRun entities, managing batch processing state and metrics.
    """
    
    @abstractmethod
    def save(self, processing_run: ProcessingRun) -> ProcessingRun:
        """
        Save a ProcessingRun entity.
        
        Creates a new record or updates an existing one.
        Should handle optimistic concurrency control using the version field.
        
        Args:
            processing_run: The ProcessingRun entity to save
            
        Returns:
            The saved ProcessingRun with updated metadata
            
        Raises:
            ConcurrencyConflictError: If version conflict detected
            DomainException: If save operation fails
        """
        pass
    
    @abstractmethod
    def find_by_id(self, run_id: str) -> Optional[ProcessingRun]:
        """
        Find a ProcessingRun by its ID.
        
        Args:
            run_id: The unique identifier of the ProcessingRun
            
        Returns:
            The ProcessingRun if found, None otherwise
        """
        pass
    
    @abstractmethod
    def find_active_runs(
        self,
        organization_id: Optional[str] = None
    ) -> List[ProcessingRun]:
        """
        Find all active (running or initializing) ProcessingRuns.
        
        Args:
            organization_id: Optional filter by organization
            
        Returns:
            List of active ProcessingRuns
        """
        pass
    
    @abstractmethod
    def find_by_status(
        self,
        status: RunStatus,
        organization_id: Optional[str] = None,
        limit: Optional[int] = None
    ) -> List[ProcessingRun]:
        """
        Find ProcessingRuns by status.
        
        Args:
            status: The run status to filter by
            organization_id: Optional filter by organization
            limit: Maximum number of results to return
            
        Returns:
            List of ProcessingRuns matching the status
        """
        pass
    
    @abstractmethod
    def find_recent_runs(
        self,
        organization_id: Optional[str] = None,
        limit: int = 10,
        include_active: bool = True
    ) -> List[ProcessingRun]:
        """
        Find recent ProcessingRuns.
        
        Args:
            organization_id: Optional filter by organization
            limit: Maximum number of results to return
            include_active: Whether to include currently active runs
            
        Returns:
            List of recent ProcessingRuns ordered by start time (newest first)
        """
        pass
    
    @abstractmethod
    def find_by_date_range(
        self,
        date_from: datetime,
        date_to: datetime,
        organization_id: Optional[str] = None,
        status: Optional[RunStatus] = None
    ) -> List[ProcessingRun]:
        """
        Find ProcessingRuns within a date range.
        
        Args:
            date_from: Start date (inclusive)
            date_to: End date (inclusive)
            organization_id: Optional filter by organization
            status: Optional filter by status
            
        Returns:
            List of ProcessingRuns within the date range
        """
        pass
    
    @abstractmethod
    def find_stale_runs(
        self,
        timeout_hours: int = 2
    ) -> List[ProcessingRun]:
        """
        Find ProcessingRuns that appear to be stale/stuck.
        
        Identifies runs that have been running longer than expected
        without updates.
        
        Args:
            timeout_hours: Hours after which a run is considered stale
            
        Returns:
            List of potentially stale ProcessingRuns
        """
        pass
    
    @abstractmethod
    def get_run_statistics(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Get aggregate statistics for ProcessingRuns.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Optional filter by minimum date
            date_to: Optional filter by maximum date
            
        Returns:
            Dictionary containing statistics:
            - total_runs: Total number of runs
            - successful_runs: Number of successful runs
            - failed_runs: Number of failed runs
            - partial_runs: Number of partially completed runs
            - cancelled_runs: Number of cancelled runs
            - avg_duration_seconds: Average run duration
            - avg_logs_processed: Average logs processed per run
            - avg_records_processed: Average records processed per run
            - total_records_processed: Total records across all runs
            - avg_success_rate: Average success rate
            - avg_throughput_records_per_second: Average processing throughput
        """
        pass
    
    @abstractmethod
    def get_performance_trends(
        self,
        organization_id: Optional[str] = None,
        date_from: datetime = None,
        date_to: datetime = None,
        interval: str = 'day'
    ) -> List[Dict[str, Any]]:
        """
        Get performance trends over time.
        
        Args:
            organization_id: Optional filter by organization
            date_from: Start of trend period
            date_to: End of trend period
            interval: Aggregation interval ('hour', 'day', 'week')
            
        Returns:
            List of trend data points containing:
            - timestamp: Start of interval
            - runs_count: Number of runs in interval
            - avg_duration_seconds: Average duration
            - total_logs_processed: Total logs processed
            - total_records_processed: Total records processed
            - avg_success_rate: Average success rate
            - avg_throughput: Average throughput
        """
        pass
    
    @abstractmethod
    def exists_concurrent_run(
        self,
        organization_id: str,
        event_types: List[str],
        exclude_run_id: Optional[str] = None
    ) -> bool:
        """
        Check if a concurrent run exists for the same scope.
        
        Used to prevent overlapping processing runs.
        
        Args:
            organization_id: Organization to check
            event_types: Event types being processed
            exclude_run_id: Run ID to exclude from check
            
        Returns:
            True if a concurrent run exists, False otherwise
        """
        pass
    
    @abstractmethod
    def acquire_run_lock(
        self,
        organization_id: str,
        lock_key: str,
        run_id: str,
        timeout_seconds: int = 300
    ) -> bool:
        """
        Acquire a distributed lock for processing.
        
        Prevents concurrent runs from processing the same data.
        
        Args:
            organization_id: Organization context
            lock_key: Unique key for the lock
            run_id: ID of the run acquiring the lock
            timeout_seconds: Lock timeout in seconds
            
        Returns:
            True if lock acquired, False if already locked
        """
        pass
    
    @abstractmethod
    def release_run_lock(
        self,
        organization_id: str,
        lock_key: str,
        run_id: str
    ) -> bool:
        """
        Release a distributed lock.
        
        Args:
            organization_id: Organization context
            lock_key: Unique key for the lock
            run_id: ID of the run releasing the lock
            
        Returns:
            True if lock released, False if not held by this run
        """
        pass
    
    @abstractmethod
    def save_checkpoint(
        self,
        run_id: str,
        checkpoint_data: Dict[str, Any]
    ) -> bool:
        """
        Save checkpoint data for a run.
        
        Allows resuming from a known state after failure.
        
        Args:
            run_id: The ProcessingRun ID
            checkpoint_data: State data to save
            
        Returns:
            True if checkpoint saved successfully
        """
        pass
    
    @abstractmethod
    def load_checkpoint(
        self,
        run_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Load checkpoint data for a run.
        
        Args:
            run_id: The ProcessingRun ID
            
        Returns:
            Checkpoint data if available, None otherwise
        """
        pass
    
    @abstractmethod
    def cleanup_old_runs(
        self,
        retention_days: int = 30
    ) -> int:
        """
        Clean up old completed ProcessingRuns.
        
        Args:
            retention_days: Number of days to retain completed runs
            
        Returns:
            Number of runs deleted
        """
        pass
    
    @abstractmethod
    def get_resource_usage(
        self,
        run_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get resource usage metrics for a run.
        
        Args:
            run_id: The ProcessingRun ID
            
        Returns:
            Dictionary containing resource metrics:
            - cpu_seconds: Total CPU time used
            - memory_mb_peak: Peak memory usage
            - io_read_bytes: Total bytes read
            - io_write_bytes: Total bytes written
            - network_bytes: Total network transfer
        """
        pass