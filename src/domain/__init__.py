"""
Domain Layer for SalesforceLogs Application.

This layer contains the core business logic and domain model following
Domain-Driven Design (DDD) principles and Clean Architecture patterns.

The domain layer is completely independent of external concerns:
- No framework dependencies
- No database dependencies  
- No external service dependencies
- Pure Python implementation

Structure:
- entities/: Core domain entities with business logic
- value_objects/: Immutable value objects
- repositories/: Abstract repository interfaces
- exceptions/: Domain-specific exceptions

Key Principles:
1. The domain layer expresses business rules and logic
2. All entities maintain their own invariants
3. Value objects are immutable and compared by value
4. Repository interfaces define contracts without implementation
5. Domain exceptions communicate business rule violations

This layer forms the heart of the application and should be the most
stable layer, changing only when business rules change.
"""

# Import main components for convenient access
from .entities import (
    EventLog,
    ApiCall,
    ProcessingRun,
    ProcessingMetrics,
    RunStatus
)

from .value_objects import (
    EventType,
    ProcessingStatus
)

from .repositories import (
    IEventLogRepository,
    IApiCallRepository,
    IProcessingRunRepository
)

from .exceptions import (
    DomainException,
    EntityValidationError,
    InvalidStateTransitionError,
    BusinessRuleViolationError,
    InvalidValueObjectError,
    EntityNotFoundError,
    ConcurrencyConflictError,
    DuplicateEntityError,
    InvariantViolationError,
    ProcessingNotAllowedError
)

__version__ = '1.0.0'

__all__ = [
    # Entities
    'EventLog',
    'ApiCall',
    'ProcessingRun',
    'ProcessingMetrics',
    'RunStatus',
    
    # Value Objects
    'EventType',
    'ProcessingStatus',
    
    # Repository Interfaces
    'IEventLogRepository',
    'IApiCallRepository',
    'IProcessingRunRepository',
    
    # Exceptions
    'DomainException',
    'EntityValidationError',
    'InvalidStateTransitionError',
    'BusinessRuleViolationError',
    'InvalidValueObjectError',
    'EntityNotFoundError',
    'ConcurrencyConflictError',
    'DuplicateEntityError',
    'InvariantViolationError',
    'ProcessingNotAllowedError'
]