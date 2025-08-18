"""
Domain entities for the SalesforceLogs domain.

Entities are domain objects with a unique identity that persists over time.
They encapsulate business logic and enforce domain invariants.
"""

from .event_log import EventLog
from .api_call import ApiCall
from .processing_run import ProcessingRun, ProcessingMetrics, RunStatus

__all__ = [
    'EventLog',
    'ApiCall',
    'ProcessingRun',
    'ProcessingMetrics',
    'RunStatus'
]