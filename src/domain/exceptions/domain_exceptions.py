"""
Domain exceptions for the SalesforceLogs domain layer.

This module contains all domain-specific exceptions following DDD patterns.
No external dependencies - pure Python domain logic.
"""


class DomainException(Exception):
    """Base exception for all domain-specific errors."""
    
    def __init__(self, message: str, code: str = None):
        self.message = message
        self.code = code or self.__class__.__name__
        super().__init__(self.message)


class EntityValidationError(DomainException):
    """Raised when entity validation fails."""
    pass


class InvalidStateTransitionError(DomainException):
    """Raised when an invalid state transition is attempted."""
    
    def __init__(self, entity_type: str, current_state: str, target_state: str):
        message = (
            f"Invalid state transition for {entity_type}: "
            f"cannot transition from '{current_state}' to '{target_state}'"
        )
        super().__init__(message)
        self.entity_type = entity_type
        self.current_state = current_state
        self.target_state = target_state


class BusinessRuleViolationError(DomainException):
    """Raised when a business rule is violated."""
    pass


class InvalidValueObjectError(DomainException):
    """Raised when attempting to create an invalid value object."""
    pass


class EntityNotFoundError(DomainException):
    """Raised when an entity cannot be found."""
    
    def __init__(self, entity_type: str, entity_id: str):
        message = f"{entity_type} with ID '{entity_id}' not found"
        super().__init__(message)
        self.entity_type = entity_type
        self.entity_id = entity_id


class ConcurrencyConflictError(DomainException):
    """Raised when a concurrency conflict occurs during entity update."""
    
    def __init__(self, entity_type: str, entity_id: str):
        message = (
            f"Concurrency conflict detected for {entity_type} with ID '{entity_id}'. "
            "The entity has been modified by another process."
        )
        super().__init__(message)
        self.entity_type = entity_type
        self.entity_id = entity_id


class DuplicateEntityError(DomainException):
    """Raised when attempting to create a duplicate entity."""
    
    def __init__(self, entity_type: str, identifier: str):
        message = f"{entity_type} with identifier '{identifier}' already exists"
        super().__init__(message)
        self.entity_type = entity_type
        self.identifier = identifier


class InvariantViolationError(DomainException):
    """Raised when a domain invariant is violated."""
    pass


class ProcessingNotAllowedError(BusinessRuleViolationError):
    """Raised when processing is not allowed for an entity."""
    
    def __init__(self, reason: str):
        message = f"Processing not allowed: {reason}"
        super().__init__(message)
        self.reason = reason