"""
EventLog entity for the SalesforceLogs domain.

This module defines the EventLog aggregate root following DDD patterns.
No external dependencies - pure Python domain logic with rich business rules.
"""

from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
import uuid

from ..value_objects import EventType, ProcessingStatus
from ..exceptions.domain_exceptions import (
    EntityValidationError,
    InvalidStateTransitionError,
    ProcessingNotAllowedError,
    InvariantViolationError
)


@dataclass
class EventLog:
    """
    EventLog aggregate root representing a Salesforce Event Log file.
    
    This entity encapsulates all business logic related to event log processing,
    including state transitions, validation, and business rules.
    """
    
    # Identity
    id: str
    event_type: EventType
    
    # Core attributes
    log_date: datetime
    file_size: int
    organization_id: str
    
    # Processing state
    processing_status: ProcessingStatus = field(default_factory=ProcessingStatus.get_initial_status)
    
    # Optional attributes
    log_file_url: Optional[str] = None
    records_count: Optional[int] = None
    created_date: Optional[datetime] = None
    
    # Processing metadata
    processing_started_at: Optional[datetime] = None
    processing_completed_at: Optional[datetime] = None
    processing_attempts: int = 0
    last_error: Optional[str] = None
    processed_records: int = 0
    failed_records: int = 0
    
    # Tracking
    processing_run_id: Optional[str] = None
    version: int = 1  # For optimistic concurrency control
    
    # Configuration
    max_retry_attempts: int = 3
    processing_timeout_hours: int = 2
    
    def __post_init__(self):
        """Validate entity after initialization."""
        self._validate_invariants()
    
    def _validate_invariants(self):
        """
        Validate domain invariants.
        
        Invariants are business rules that must always be true
        for the entity to be in a valid state.
        
        Raises:
            InvariantViolationError: If any invariant is violated
        """
        # ID must be present and valid
        if not self.id or not isinstance(self.id, str):
            raise InvariantViolationError("EventLog must have a valid ID")
        
        # Event type must be valid
        if not isinstance(self.event_type, EventType):
            raise InvariantViolationError("EventLog must have a valid EventType")
        
        # File size must be non-negative
        if self.file_size < 0:
            raise InvariantViolationError("File size cannot be negative")
        
        # Records count must be non-negative if present
        if self.records_count is not None and self.records_count < 0:
            raise InvariantViolationError("Records count cannot be negative")
        
        # Processing attempts must be non-negative
        if self.processing_attempts < 0:
            raise InvariantViolationError("Processing attempts cannot be negative")
        
        # Processed records cannot exceed total records
        if self.records_count is not None and self.processed_records > self.records_count:
            raise InvariantViolationError(
                f"Processed records ({self.processed_records}) cannot exceed "
                f"total records ({self.records_count})"
            )
        
        # Processing dates must be consistent
        if self.processing_started_at and self.processing_completed_at:
            if self.processing_completed_at < self.processing_started_at:
                raise InvariantViolationError(
                    "Processing completion time cannot be before start time"
                )
        
        # Status must be valid
        if not isinstance(self.processing_status, ProcessingStatus):
            raise InvariantViolationError("EventLog must have a valid ProcessingStatus")
    
    def start_processing(self, processing_run_id: Optional[str] = None) -> None:
        """
        Start processing this event log.
        
        Transitions the status to PROCESSING and records metadata.
        
        Args:
            processing_run_id: Optional ID of the processing run
            
        Raises:
            InvalidStateTransitionError: If the transition is not allowed
            ProcessingNotAllowedError: If processing is not allowed due to business rules
        """
        # Check if processing is allowed
        if not self.can_be_processed():
            reasons = self._get_processing_blocked_reasons()
            raise ProcessingNotAllowedError(", ".join(reasons))
        
        # Validate state transition
        if not self.processing_status.can_transition_to(ProcessingStatus.PROCESSING):
            raise InvalidStateTransitionError(
                "EventLog",
                self.processing_status.value,
                ProcessingStatus.PROCESSING.value
            )
        
        # Update state
        self.processing_status = ProcessingStatus.PROCESSING
        self.processing_started_at = datetime.utcnow()
        self.processing_completed_at = None
        self.processing_attempts += 1
        self.last_error = None
        
        if processing_run_id:
            self.processing_run_id = processing_run_id
        else:
            self.processing_run_id = str(uuid.uuid4())
        
        self.version += 1
        self._validate_invariants()
    
    def complete_processing(self, processed_records: int = 0, failed_records: int = 0) -> None:
        """
        Mark processing as completed.
        
        Args:
            processed_records: Number of successfully processed records
            failed_records: Number of failed records
            
        Raises:
            InvalidStateTransitionError: If the transition is not allowed
            EntityValidationError: If the completion data is invalid
        """
        # Validate we're in a processing state
        if self.processing_status != ProcessingStatus.PROCESSING:
            raise InvalidStateTransitionError(
                "EventLog",
                self.processing_status.value,
                ProcessingStatus.COMPLETED.value
            )
        
        # Validate record counts
        if processed_records < 0 or failed_records < 0:
            raise EntityValidationError("Record counts cannot be negative")
        
        total_processed = processed_records + failed_records
        if self.records_count is not None and total_processed > self.records_count:
            raise EntityValidationError(
                f"Total processed records ({total_processed}) exceeds "
                f"available records ({self.records_count})"
            )
        
        # Determine final status based on results
        if failed_records > 0 and processed_records == 0:
            # All records failed
            final_status = ProcessingStatus.FAILED
        elif failed_records > 0:
            # Some records failed
            final_status = ProcessingStatus.PARTIALLY_PROCESSED
        else:
            # All records succeeded (or no records)
            final_status = ProcessingStatus.COMPLETED
        
        # Update state
        self.processing_status = final_status
        self.processing_completed_at = datetime.utcnow()
        self.processed_records = processed_records
        self.failed_records = failed_records
        self.version += 1
        
        self._validate_invariants()
    
    def fail_processing(self, error_message: str) -> None:
        """
        Mark processing as failed.
        
        Args:
            error_message: Description of the failure
            
        Raises:
            InvalidStateTransitionError: If the transition is not allowed
        """
        # Can fail from PROCESSING or RETRYING states
        if self.processing_status not in {ProcessingStatus.PROCESSING, ProcessingStatus.RETRYING}:
            raise InvalidStateTransitionError(
                "EventLog",
                self.processing_status.value,
                ProcessingStatus.FAILED.value
            )
        
        # Update state
        self.processing_status = ProcessingStatus.FAILED
        self.processing_completed_at = datetime.utcnow()
        self.last_error = error_message[:1000] if error_message else "Unknown error"
        self.version += 1
        
        self._validate_invariants()
    
    def retry_processing(self) -> None:
        """
        Initiate a retry of failed processing.
        
        Raises:
            InvalidStateTransitionError: If retry is not allowed
            ProcessingNotAllowedError: If retry limit exceeded
        """
        # Check if retry is allowed
        if not self.can_be_reprocessed():
            raise ProcessingNotAllowedError("Retry is not allowed for this event log")
        
        # Validate state transition
        if not self.processing_status.can_transition_to(ProcessingStatus.RETRYING):
            raise InvalidStateTransitionError(
                "EventLog",
                self.processing_status.value,
                ProcessingStatus.RETRYING.value
            )
        
        # Update state
        self.processing_status = ProcessingStatus.RETRYING
        self.version += 1
        
        self._validate_invariants()
    
    def skip_processing(self, reason: str) -> None:
        """
        Skip processing this event log.
        
        Args:
            reason: Reason for skipping
            
        Raises:
            InvalidStateTransitionError: If skipping is not allowed
        """
        # Can skip from PENDING, FAILED, or RETRYING states
        if not self.processing_status.can_transition_to(ProcessingStatus.SKIPPED):
            raise InvalidStateTransitionError(
                "EventLog",
                self.processing_status.value,
                ProcessingStatus.SKIPPED.value
            )
        
        # Update state
        self.processing_status = ProcessingStatus.SKIPPED
        self.last_error = f"Skipped: {reason}"
        self.version += 1
        
        self._validate_invariants()
    
    def can_be_processed(self) -> bool:
        """
        Check if this event log can be processed.
        
        Returns:
            True if processing is allowed
        """
        # Must be in a state that allows processing
        if self.processing_status not in {ProcessingStatus.PENDING, ProcessingStatus.RETRYING}:
            return False
        
        # Check for timeout if currently processing
        if self.processing_status == ProcessingStatus.PROCESSING:
            if self._is_processing_timeout():
                return True  # Can restart timed-out processing
            return False  # Still processing
        
        # Check retry limit
        if self.processing_status == ProcessingStatus.FAILED:
            if self.processing_attempts >= self.max_retry_attempts:
                return False
        
        # Check if log is too old (optional business rule)
        if self._is_expired():
            return False
        
        return True
    
    def can_be_reprocessed(self) -> bool:
        """
        Check if this event log can be reprocessed/retried.
        
        Returns:
            True if reprocessing is allowed
        """
        # Must be in a retriable state
        if not self.processing_status.is_retriable():
            return False
        
        # Check retry limit
        if self.processing_attempts >= self.max_retry_attempts:
            return False
        
        # Check if log is expired
        if self._is_expired():
            return False
        
        return True
    
    def _is_processing_timeout(self) -> bool:
        """
        Check if processing has timed out.
        
        Returns:
            True if processing has exceeded the timeout threshold
        """
        if not self.processing_started_at:
            return False
        
        if self.processing_status != ProcessingStatus.PROCESSING:
            return False
        
        timeout_threshold = timedelta(hours=self.processing_timeout_hours)
        elapsed = datetime.utcnow() - self.processing_started_at
        
        return elapsed > timeout_threshold
    
    def _is_expired(self) -> bool:
        """
        Check if this event log is expired based on retention policy.
        
        Returns:
            True if the log is expired
        """
        retention_days = self.event_type.get_retention_days()
        expiry_date = self.log_date + timedelta(days=retention_days)
        
        return datetime.utcnow() > expiry_date
    
    def _get_processing_blocked_reasons(self) -> list[str]:
        """
        Get reasons why processing is blocked.
        
        Returns:
            List of reasons why processing cannot proceed
        """
        reasons = []
        
        if self.processing_status.is_terminal():
            reasons.append(f"Status is terminal: {self.processing_status.value}")
        
        if self.processing_status == ProcessingStatus.PROCESSING and not self._is_processing_timeout():
            reasons.append("Already being processed")
        
        if self.processing_attempts >= self.max_retry_attempts:
            reasons.append(f"Retry limit exceeded ({self.max_retry_attempts})")
        
        if self._is_expired():
            retention_days = self.event_type.get_retention_days()
            reasons.append(f"Log expired (older than {retention_days} days)")
        
        return reasons
    
    def get_processing_duration(self) -> Optional[timedelta]:
        """
        Get the duration of the last processing attempt.
        
        Returns:
            Duration as timedelta, or None if not applicable
        """
        if not self.processing_started_at:
            return None
        
        end_time = self.processing_completed_at or datetime.utcnow()
        return end_time - self.processing_started_at
    
    def get_success_rate(self) -> Optional[float]:
        """
        Calculate the success rate of processed records.
        
        Returns:
            Success rate as a percentage (0-100), or None if no records processed
        """
        total = self.processed_records + self.failed_records
        if total == 0:
            return None
        
        return (self.processed_records / total) * 100
    
    def to_dict(self) -> Dict[str, Any]:
        """
        Convert entity to dictionary representation.
        
        Returns:
            Dictionary containing entity data
        """
        return {
            'id': self.id,
            'event_type': self.event_type.value,
            'log_date': self.log_date.isoformat(),
            'file_size': self.file_size,
            'organization_id': self.organization_id,
            'processing_status': self.processing_status.value,
            'log_file_url': self.log_file_url,
            'records_count': self.records_count,
            'created_date': self.created_date.isoformat() if self.created_date else None,
            'processing_started_at': self.processing_started_at.isoformat() if self.processing_started_at else None,
            'processing_completed_at': self.processing_completed_at.isoformat() if self.processing_completed_at else None,
            'processing_attempts': self.processing_attempts,
            'last_error': self.last_error,
            'processed_records': self.processed_records,
            'failed_records': self.failed_records,
            'processing_run_id': self.processing_run_id,
            'version': self.version
        }
    
    def __str__(self) -> str:
        """String representation of the event log."""
        return (
            f"EventLog(id={self.id}, type={self.event_type.value}, "
            f"date={self.log_date.date()}, status={self.processing_status.value})"
        )
    
    def __repr__(self) -> str:
        """Developer-friendly representation."""
        return (
            f"EventLog(id='{self.id}', event_type={self.event_type!r}, "
            f"log_date={self.log_date!r}, processing_status={self.processing_status!r})"
        )