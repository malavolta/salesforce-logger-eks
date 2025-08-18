"""
ProcessingRun entity for the SalesforceLogs domain.

This module defines the ProcessingRun aggregate that tracks batch processing operations.
No external dependencies - pure Python domain logic.
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, Any, List
from dataclasses import dataclass, field
from enum import Enum
import uuid

from ..exceptions.domain_exceptions import (
    EntityValidationError,
    InvalidStateTransitionError,
    InvariantViolationError
)


class RunStatus(Enum):
    """Status of a processing run."""
    
    INITIALIZING = "INITIALIZING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    PARTIALLY_COMPLETED = "PARTIALLY_COMPLETED"
    
    def is_terminal(self) -> bool:
        """Check if this is a terminal status."""
        return self in {self.COMPLETED, self.FAILED, self.CANCELLED}
    
    def is_active(self) -> bool:
        """Check if this is an active status."""
        return self in {self.INITIALIZING, self.RUNNING}


@dataclass
class ProcessingMetrics:
    """Metrics for a processing run."""
    
    total_logs: int = 0
    processed_logs: int = 0
    failed_logs: int = 0
    skipped_logs: int = 0
    
    total_records: int = 0
    processed_records: int = 0
    failed_records: int = 0
    
    total_bytes: int = 0
    processing_time_seconds: float = 0.0
    
    def get_success_rate(self) -> float:
        """Calculate success rate as percentage."""
        if self.total_logs == 0:
            return 0.0
        return (self.processed_logs / self.total_logs) * 100
    
    def get_throughput_records_per_second(self) -> float:
        """Calculate records processing throughput."""
        if self.processing_time_seconds <= 0:
            return 0.0
        return self.processed_records / self.processing_time_seconds
    
    def get_throughput_mb_per_second(self) -> float:
        """Calculate data processing throughput in MB/s."""
        if self.processing_time_seconds <= 0:
            return 0.0
        mb_processed = self.total_bytes / (1024 * 1024)
        return mb_processed / self.processing_time_seconds


@dataclass
class ProcessingRun:
    """
    ProcessingRun aggregate tracking a batch processing operation.
    
    This entity manages the lifecycle of batch processing runs,
    tracking progress, metrics, and handling state transitions.
    """
    
    # Identity
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    
    # Configuration
    batch_size: int = 100
    parallel_workers: int = 1
    timeout_minutes: int = 120
    
    # State
    status: RunStatus = RunStatus.INITIALIZING
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    
    # Scope
    event_types: List[str] = field(default_factory=list)
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    organization_id: Optional[str] = None
    
    # Metrics
    metrics: ProcessingMetrics = field(default_factory=ProcessingMetrics)
    
    # Error tracking
    errors: List[Dict[str, Any]] = field(default_factory=list)
    last_error: Optional[str] = None
    
    # Checkpointing
    last_checkpoint: Optional[datetime] = None
    checkpoint_data: Dict[str, Any] = field(default_factory=dict)
    
    # Metadata
    created_by: Optional[str] = None
    tags: Dict[str, str] = field(default_factory=dict)
    version: int = 1
    
    def __post_init__(self):
        """Validate entity after initialization."""
        self._validate_invariants()
    
    def _validate_invariants(self):
        """
        Validate domain invariants for ProcessingRun.
        
        Raises:
            InvariantViolationError: If any invariant is violated
        """
        # ID must be present
        if not self.id:
            raise InvariantViolationError("ProcessingRun must have an ID")
        
        # Batch size must be positive
        if self.batch_size <= 0:
            raise InvariantViolationError("Batch size must be positive")
        
        # Workers must be positive
        if self.parallel_workers <= 0:
            raise InvariantViolationError("Parallel workers must be positive")
        
        # Timeout must be positive
        if self.timeout_minutes <= 0:
            raise InvariantViolationError("Timeout must be positive")
        
        # Date range must be valid if specified
        if self.date_from and self.date_to:
            if self.date_from > self.date_to:
                raise InvariantViolationError("Date range is invalid: from > to")
        
        # Metrics must be consistent
        if self.metrics.processed_logs > self.metrics.total_logs:
            raise InvariantViolationError(
                "Processed logs cannot exceed total logs"
            )
        
        if self.metrics.processed_records > self.metrics.total_records:
            raise InvariantViolationError(
                "Processed records cannot exceed total records"
            )
        
        # Timing must be consistent
        if self.started_at and self.completed_at:
            if self.completed_at < self.started_at:
                raise InvariantViolationError(
                    "Completion time cannot be before start time"
                )
    
    def start(self) -> None:
        """
        Start the processing run.
        
        Raises:
            InvalidStateTransitionError: If already started or completed
        """
        if self.status != RunStatus.INITIALIZING:
            raise InvalidStateTransitionError(
                "ProcessingRun",
                self.status.value,
                RunStatus.RUNNING.value
            )
        
        self.status = RunStatus.RUNNING
        self.started_at = datetime.utcnow()
        self.version += 1
        
        self._validate_invariants()
    
    def complete(self) -> None:
        """
        Mark the processing run as completed.
        
        Raises:
            InvalidStateTransitionError: If not in running state
        """
        if self.status != RunStatus.RUNNING:
            raise InvalidStateTransitionError(
                "ProcessingRun",
                self.status.value,
                RunStatus.COMPLETED.value
            )
        
        # Determine final status based on results
        if self.metrics.failed_logs > 0 and self.metrics.processed_logs == 0:
            self.status = RunStatus.FAILED
        elif self.metrics.failed_logs > 0:
            self.status = RunStatus.PARTIALLY_COMPLETED
        else:
            self.status = RunStatus.COMPLETED
        
        self.completed_at = datetime.utcnow()
        
        # Update processing time
        if self.started_at:
            duration = self.completed_at - self.started_at
            self.metrics.processing_time_seconds = duration.total_seconds()
        
        self.version += 1
        self._validate_invariants()
    
    def fail(self, error_message: str) -> None:
        """
        Mark the processing run as failed.
        
        Args:
            error_message: Description of the failure
            
        Raises:
            InvalidStateTransitionError: If already in terminal state
        """
        if self.status.is_terminal():
            raise InvalidStateTransitionError(
                "ProcessingRun",
                self.status.value,
                RunStatus.FAILED.value
            )
        
        self.status = RunStatus.FAILED
        self.completed_at = datetime.utcnow()
        self.last_error = error_message[:1000]
        
        # Record error
        self.add_error(
            error_type="RunFailure",
            message=error_message,
            details={"final_error": True}
        )
        
        # Update processing time
        if self.started_at:
            duration = self.completed_at - self.started_at
            self.metrics.processing_time_seconds = duration.total_seconds()
        
        self.version += 1
        self._validate_invariants()
    
    def cancel(self, reason: str) -> None:
        """
        Cancel the processing run.
        
        Args:
            reason: Reason for cancellation
            
        Raises:
            InvalidStateTransitionError: If already completed
        """
        if self.status.is_terminal():
            raise InvalidStateTransitionError(
                "ProcessingRun",
                self.status.value,
                RunStatus.CANCELLED.value
            )
        
        self.status = RunStatus.CANCELLED
        self.completed_at = datetime.utcnow()
        self.last_error = f"Cancelled: {reason}"
        
        # Update processing time
        if self.started_at:
            duration = self.completed_at - self.started_at
            self.metrics.processing_time_seconds = duration.total_seconds()
        
        self.version += 1
        self._validate_invariants()
    
    def update_progress(
        self,
        logs_processed: int = 0,
        logs_failed: int = 0,
        logs_skipped: int = 0,
        records_processed: int = 0,
        records_failed: int = 0,
        bytes_processed: int = 0
    ) -> None:
        """
        Update processing progress metrics.
        
        Args:
            logs_processed: Additional logs processed
            logs_failed: Additional logs that failed
            logs_skipped: Additional logs skipped
            records_processed: Additional records processed
            records_failed: Additional records that failed
            bytes_processed: Additional bytes processed
            
        Raises:
            EntityValidationError: If updates are invalid
        """
        if self.status != RunStatus.RUNNING:
            raise EntityValidationError(
                "Cannot update progress for run that is not running"
            )
        
        # Validate non-negative increments
        if any(x < 0 for x in [logs_processed, logs_failed, logs_skipped,
                               records_processed, records_failed, bytes_processed]):
            raise EntityValidationError("Progress increments must be non-negative")
        
        # Update metrics
        self.metrics.processed_logs += logs_processed
        self.metrics.failed_logs += logs_failed
        self.metrics.skipped_logs += logs_skipped
        self.metrics.processed_records += records_processed
        self.metrics.failed_records += records_failed
        self.metrics.total_bytes += bytes_processed
        
        # Update checkpoint
        self.last_checkpoint = datetime.utcnow()
        
        self.version += 1
        self._validate_invariants()
    
    def set_total_logs(self, total: int) -> None:
        """
        Set the total number of logs to process.
        
        Args:
            total: Total number of logs
            
        Raises:
            EntityValidationError: If total is invalid
        """
        if total < 0:
            raise EntityValidationError("Total logs must be non-negative")
        
        if self.status.is_terminal():
            raise EntityValidationError(
                "Cannot update totals for completed run"
            )
        
        self.metrics.total_logs = total
        self.version += 1
        self._validate_invariants()
    
    def add_error(
        self,
        error_type: str,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        Record an error that occurred during processing.
        
        Args:
            error_type: Type/category of error
            message: Error message
            details: Additional error details
        """
        error_entry = {
            'timestamp': datetime.utcnow().isoformat(),
            'type': error_type,
            'message': message[:500],  # Limit message length
            'details': details or {}
        }
        
        self.errors.append(error_entry)
        self.last_error = message[:1000]
        
        # Keep error list bounded
        if len(self.errors) > 100:
            self.errors = self.errors[-100:]  # Keep last 100 errors
        
        self.version += 1
    
    def save_checkpoint(self, data: Dict[str, Any]) -> None:
        """
        Save checkpoint data for recovery.
        
        Args:
            data: Checkpoint data to save
        """
        self.checkpoint_data = data.copy()
        self.last_checkpoint = datetime.utcnow()
        self.version += 1
    
    def is_timeout(self) -> bool:
        """
        Check if the run has exceeded its timeout.
        
        Returns:
            True if timeout exceeded
        """
        if not self.started_at:
            return False
        
        if self.status.is_terminal():
            return False
        
        elapsed = datetime.utcnow() - self.started_at
        timeout = timedelta(minutes=self.timeout_minutes)
        
        return elapsed > timeout
    
    def get_duration(self) -> Optional[timedelta]:
        """
        Get the duration of the processing run.
        
        Returns:
            Duration as timedelta, or None if not started
        """
        if not self.started_at:
            return None
        
        end_time = self.completed_at or datetime.utcnow()
        return end_time - self.started_at
    
    def get_progress_percentage(self) -> float:
        """
        Get the completion percentage.
        
        Returns:
            Percentage complete (0-100)
        """
        if self.metrics.total_logs == 0:
            return 0.0
        
        completed = (
            self.metrics.processed_logs +
            self.metrics.failed_logs +
            self.metrics.skipped_logs
        )
        
        return (completed / self.metrics.total_logs) * 100
    
    def get_estimated_completion_time(self) -> Optional[datetime]:
        """
        Estimate when processing will complete.
        
        Returns:
            Estimated completion datetime, or None if cannot estimate
        """
        if not self.started_at or self.metrics.total_logs == 0:
            return None
        
        progress = self.get_progress_percentage()
        if progress <= 0:
            return None
        
        elapsed = datetime.utcnow() - self.started_at
        total_estimated = elapsed * (100 / progress)
        remaining = total_estimated - elapsed
        
        return datetime.utcnow() + remaining
    
    def should_checkpoint(self, checkpoint_interval_minutes: int = 5) -> bool:
        """
        Check if a checkpoint should be saved.
        
        Args:
            checkpoint_interval_minutes: Interval between checkpoints
            
        Returns:
            True if checkpoint is due
        """
        if not self.last_checkpoint:
            return True
        
        elapsed = datetime.utcnow() - self.last_checkpoint
        interval = timedelta(minutes=checkpoint_interval_minutes)
        
        return elapsed >= interval
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert entity to dictionary representation.
        
        Returns:
            Dictionary containing entity data
        """
        return {
            'id': self.id,
            'status': self.status.value,
            'started_at': self.started_at.isoformat() if self.started_at else None,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None,
            'batch_size': self.batch_size,
            'parallel_workers': self.parallel_workers,
            'timeout_minutes': self.timeout_minutes,
            'event_types': self.event_types,
            'date_from': self.date_from.isoformat() if self.date_from else None,
            'date_to': self.date_to.isoformat() if self.date_to else None,
            'organization_id': self.organization_id,
            'metrics': {
                'total_logs': self.metrics.total_logs,
                'processed_logs': self.metrics.processed_logs,
                'failed_logs': self.metrics.failed_logs,
                'skipped_logs': self.metrics.skipped_logs,
                'total_records': self.metrics.total_records,
                'processed_records': self.metrics.processed_records,
                'failed_records': self.metrics.failed_records,
                'total_bytes': self.metrics.total_bytes,
                'processing_time_seconds': self.metrics.processing_time_seconds,
                'success_rate': self.metrics.get_success_rate(),
                'throughput_records_per_second': self.metrics.get_throughput_records_per_second(),
                'throughput_mb_per_second': self.metrics.get_throughput_mb_per_second()
            },
            'progress_percentage': self.get_progress_percentage(),
            'errors_count': len(self.errors),
            'last_error': self.last_error,
            'last_checkpoint': self.last_checkpoint.isoformat() if self.last_checkpoint else None,
            'created_by': self.created_by,
            'tags': self.tags,
            'version': self.version
        }
    
    def __str__(self) -> str:
        """String representation of the processing run."""
        progress = self.get_progress_percentage()
        return (
            f"ProcessingRun(id={self.id[:8]}..., status={self.status.value}, "
            f"progress={progress:.1f}%)"
        )
    
    def __repr__(self) -> str:
        """Developer-friendly representation."""
        return (
            f"ProcessingRun(id='{self.id}', status={self.status!r}, "
            f"metrics={self.metrics!r})"
        )