"""
Application Layer for SalesforceLogs system.

This layer orchestrates the flow of data between the domain layer and the infrastructure layer.
It contains use cases, DTOs, application services, and port interfaces.

The Application Layer follows these principles:
- Orchestrates domain logic without containing business rules
- Handles transaction boundaries
- Converts between domain entities and DTOs
- Defines port interfaces for external services
- Implements the Command and Query patterns
"""

from .use_cases.commands.collect_event_logs import CollectEventLogsCommand, CollectEventLogsUseCase
from .use_cases.commands.process_api_calls import ProcessApiCallsCommand, ProcessApiCallsUseCase
from .use_cases.queries.get_event_logs import GetEventLogsQuery, GetEventLogsUseCase
from .use_cases.queries.get_metrics import GetMetricsQuery, GetMetricsUseCase
from .services.event_orchestrator import EventOrchestrator
from .services.notification_service import NotificationService

__all__ = [
    # Commands
    'CollectEventLogsCommand',
    'CollectEventLogsUseCase',
    'ProcessApiCallsCommand',
    'ProcessApiCallsUseCase',
    
    # Queries
    'GetEventLogsQuery',
    'GetEventLogsUseCase',
    'GetMetricsQuery',
    'GetMetricsUseCase',
    
    # Services
    'EventOrchestrator',
    'NotificationService',
]