"""
Repository interfaces for the SalesforceLogs domain.

These are abstract interfaces following the Repository pattern from DDD.
They define contracts for persistence operations without implementation details,
maintaining separation between the domain layer and infrastructure concerns.
"""

from .event_log_repository import IEventLogRepository
from .api_call_repository import IApiCallRepository
from .processing_run_repository import IProcessingRunRepository

__all__ = [
    'IEventLogRepository',
    'IApiCallRepository',
    'IProcessingRunRepository'
]