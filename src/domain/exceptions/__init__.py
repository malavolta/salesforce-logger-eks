"""
Domain exceptions for the SalesforceLogs domain.

These exceptions represent domain-specific error conditions and
business rule violations. They are part of the ubiquitous language
and help communicate domain concepts clearly.
"""

from .domain_exceptions import (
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

__all__ = [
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