"""
ProcessingStatus value object for the SalesforceLogs domain.

This module defines the ProcessingStatus enumeration and related logic
following DDD patterns. No external dependencies - pure Python domain logic.
"""

from enum import Enum
from typing import Set, Optional


class ProcessingStatus(Enum):
    """
    Enumeration of processing statuses for event logs.
    
    Represents the lifecycle states of event log processing,
    ensuring valid state transitions and business rules.
    """
    
    PENDING = "PENDING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    RETRYING = "RETRYING"
    SKIPPED = "SKIPPED"
    PARTIALLY_PROCESSED = "PARTIALLY_PROCESSED"
    
    @classmethod
    def from_string(cls, value: str) -> 'ProcessingStatus':
        """
        Create ProcessingStatus from string value.
        
        Args:
            value: String representation of the status
            
        Returns:
            ProcessingStatus enum value
            
        Raises:
            ValueError: If the value is not a valid status
        """
        if not value:
            raise ValueError("Processing status cannot be empty")
        
        # Normalize the input
        normalized_value = value.upper().strip()
        
        # Try exact match
        for status in cls:
            if status.value == normalized_value:
                return status
        
        # Handle common variations
        status_mapping = {
            "IN_PROGRESS": cls.PROCESSING,
            "IN-PROGRESS": cls.PROCESSING,
            "SUCCESS": cls.COMPLETED,
            "DONE": cls.COMPLETED,
            "ERROR": cls.FAILED,
            "FAILURE": cls.FAILED,
            "RETRY": cls.RETRYING,
            "PARTIAL": cls.PARTIALLY_PROCESSED,
        }
        
        if normalized_value in status_mapping:
            return status_mapping[normalized_value]
        
        raise ValueError(f"'{value}' is not a valid processing status")
    
    @classmethod
    def get_initial_status(cls) -> 'ProcessingStatus':
        """
        Get the initial status for a new event log.
        
        Returns:
            The initial ProcessingStatus (PENDING)
        """
        return cls.PENDING
    
    @classmethod
    def get_terminal_statuses(cls) -> Set['ProcessingStatus']:
        """
        Get all terminal (final) statuses.
        
        Terminal statuses are those from which no further
        automatic transitions should occur.
        
        Returns:
            Set of terminal ProcessingStatus values
        """
        return {cls.COMPLETED, cls.FAILED, cls.SKIPPED}
    
    @classmethod
    def get_active_statuses(cls) -> Set['ProcessingStatus']:
        """
        Get all active (in-progress) statuses.
        
        Active statuses indicate that processing is currently ongoing.
        
        Returns:
            Set of active ProcessingStatus values
        """
        return {cls.PROCESSING, cls.RETRYING}
    
    @classmethod
    def get_retriable_statuses(cls) -> Set['ProcessingStatus']:
        """
        Get all statuses that can be retried.
        
        Returns:
            Set of ProcessingStatus values that allow retry
        """
        return {cls.FAILED, cls.PARTIALLY_PROCESSED}
    
    def is_terminal(self) -> bool:
        """Check if this is a terminal status."""
        return self in self.get_terminal_statuses()
    
    def is_active(self) -> bool:
        """Check if this is an active status."""
        return self in self.get_active_statuses()
    
    def is_retriable(self) -> bool:
        """Check if this status allows retry."""
        return self in self.get_retriable_statuses()
    
    def is_successful(self) -> bool:
        """Check if this represents a successful completion."""
        return self == self.COMPLETED
    
    def can_transition_to(self, target: 'ProcessingStatus') -> bool:
        """
        Check if transition to target status is allowed.
        
        Implements the state machine for processing status transitions.
        
        Args:
            target: The target ProcessingStatus
            
        Returns:
            True if the transition is valid, False otherwise
        """
        # Define valid transitions
        valid_transitions = {
            self.PENDING: {
                self.PROCESSING,
                self.SKIPPED
            },
            self.PROCESSING: {
                self.COMPLETED,
                self.FAILED,
                self.PARTIALLY_PROCESSED
            },
            self.FAILED: {
                self.RETRYING,
                self.SKIPPED
            },
            self.RETRYING: {
                self.PROCESSING,
                self.FAILED,
                self.SKIPPED
            },
            self.PARTIALLY_PROCESSED: {
                self.RETRYING,
                self.COMPLETED,
                self.FAILED,
                self.SKIPPED
            },
            self.COMPLETED: set(),  # Terminal state
            self.SKIPPED: set()  # Terminal state
        }
        
        return target in valid_transitions.get(self, set())
    
    def get_valid_transitions(self) -> Set['ProcessingStatus']:
        """
        Get all valid transition targets from this status.
        
        Returns:
            Set of ProcessingStatus values that are valid transitions
        """
        transitions_map = {
            self.PENDING: {self.PROCESSING, self.SKIPPED},
            self.PROCESSING: {self.COMPLETED, self.FAILED, self.PARTIALLY_PROCESSED},
            self.FAILED: {self.RETRYING, self.SKIPPED},
            self.RETRYING: {self.PROCESSING, self.FAILED, self.SKIPPED},
            self.PARTIALLY_PROCESSED: {self.RETRYING, self.COMPLETED, self.FAILED, self.SKIPPED},
            self.COMPLETED: set(),
            self.SKIPPED: set()
        }
        
        return transitions_map.get(self, set())
    
    def get_next_retry_status(self) -> Optional['ProcessingStatus']:
        """
        Get the next status for retry attempt.
        
        Returns:
            The next ProcessingStatus for retry, or None if not retriable
        """
        if self.is_retriable():
            return self.RETRYING
        return None
    
    def should_alert(self) -> bool:
        """
        Check if this status should trigger an alert.
        
        Returns:
            True if an alert should be sent for this status
        """
        # Alert on failures and partial processing
        return self in {self.FAILED, self.PARTIALLY_PROCESSED}
    
    def get_priority(self) -> int:
        """
        Get the processing priority for this status.
        
        Lower numbers indicate higher priority.
        
        Returns:
            Priority value (1-7)
        """
        priority_map = {
            self.RETRYING: 1,  # Highest priority - retry in progress
            self.PROCESSING: 2,  # Currently processing
            self.PENDING: 3,  # Waiting to be processed
            self.PARTIALLY_PROCESSED: 4,  # Needs attention
            self.FAILED: 5,  # Failed but could be retried
            self.COMPLETED: 6,  # Successfully completed
            self.SKIPPED: 7  # Lowest priority - intentionally skipped
        }
        
        return priority_map.get(self, 99)
    
    def __str__(self) -> str:
        """String representation of the status."""
        return self.value
    
    def __repr__(self) -> str:
        """Developer-friendly representation."""
        return f"ProcessingStatus.{self.name}"
    
    def __lt__(self, other: 'ProcessingStatus') -> bool:
        """Compare by priority for sorting."""
        if not isinstance(other, ProcessingStatus):
            return NotImplemented
        return self.get_priority() < other.get_priority()