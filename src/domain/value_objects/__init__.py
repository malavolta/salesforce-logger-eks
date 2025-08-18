"""
Value Objects for the SalesforceLogs domain.

Value objects are immutable objects that are defined by their attributes
rather than a unique identity. They follow DDD patterns and contain
domain logic related to their values.
"""

from .event_type import EventType
from .processing_status import ProcessingStatus

__all__ = [
    'EventType',
    'ProcessingStatus'
]