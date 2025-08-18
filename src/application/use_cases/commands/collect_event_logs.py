"""
Collect Event Logs Use Case - Command Pattern Implementation.

This module implements the use case for collecting event logs from Salesforce,
following Clean Architecture principles with Command pattern.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional, Dict, Any
from enum import Enum
import asyncio
import logging
from uuid import uuid4

from ....domain.entities import EventLog
from ....domain.value_objects import EventType, ProcessingStatus
from ....domain.repositories import IEventLogRepository
from ....domain.exceptions import DomainException
from ...interfaces.salesforce_port import ISalesforcePort, SalesforceCredentials, SalesforceSession
from ...interfaces.metrics_port import IMetricsPort
from ...interfaces.notification_port import INotificationPort, NotificationPriority
from ...dtos.event_log_dto import EventLogDTO
from ...dtos.mappers import EventLogMapper


logger = logging.getLogger(__name__)


class CollectionStrategy(Enum):
    """Strategy for collecting event logs."""
    ALL = "all"  # Collect all available logs
    NEW_ONLY = "new_only"  # Only collect logs not already in system
    RETRY_FAILED = "retry_failed"  # Retry previously failed logs
    SPECIFIC_TYPES = "specific_types"  # Collect specific event types


@dataclass
class CollectEventLogsCommand:
    """
    Command for collecting event logs.
    
    This command encapsulates all parameters needed to collect
    event logs from Salesforce.
    """
    
    organization_id: str
    credentials: SalesforceCredentials
    
    # Collection parameters
    strategy: CollectionStrategy = CollectionStrategy.NEW_ONLY
    event_types: Optional[List[str]] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    
    # Processing options
    batch_size: int = 100
    max_concurrent: int = 5
    auto_start_processing: bool = False
    
    # Notification options
    notify_on_completion: bool = True
    notify_on_error: bool = True
    
    # Metadata
    initiated_by: Optional[str] = None
    correlation_id: Optional[str] = None
    
    def __post_init__(self):
        """Generate correlation ID if not provided."""
        if not self.correlation_id:
            self.correlation_id = str(uuid4())


@dataclass
class CollectEventLogsResult:
    """
    Result of the collect event logs operation.
    
    Contains the outcome and details of the collection process.
    """
    
    success: bool
    correlation_id: str
    
    # Collection results
    total_discovered: int
    total_collected: int
    total_skipped: int
    total_failed: int
    
    # Collected logs
    collected_logs: List[EventLogDTO]
    skipped_logs: List[EventLogDTO]
    failed_logs: List[Dict[str, Any]]
    
    # Timing
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    
    # Errors
    errors: List[str]
    warnings: List[str]
    
    # Metadata
    session_info: Optional[Dict[str, Any]] = None
    api_limits: Optional[Dict[str, Any]] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return {
            'success': self.success,
            'correlation_id': self.correlation_id,
            'total_discovered': self.total_discovered,
            'total_collected': self.total_collected,
            'total_skipped': self.total_skipped,
            'total_failed': self.total_failed,
            'collected_count': len(self.collected_logs),
            'skipped_count': len(self.skipped_logs),
            'failed_count': len(self.failed_logs),
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat(),
            'duration_seconds': self.duration_seconds,
            'errors': self.errors,
            'warnings': self.warnings,
            'session_info': self.session_info,
            'api_limits': self.api_limits
        }


class CollectEventLogsUseCase:
    """
    Use case for collecting event logs from Salesforce.
    
    This use case orchestrates the process of discovering and collecting
    event logs, without containing business logic itself.
    """
    
    def __init__(
        self,
        event_log_repository: IEventLogRepository,
        salesforce_port: ISalesforcePort,
        metrics_port: IMetricsPort,
        notification_port: INotificationPort
    ):
        """
        Initialize the use case with required dependencies.
        
        Args:
            event_log_repository: Repository for event log persistence
            salesforce_port: Port for Salesforce operations
            metrics_port: Port for metrics collection
            notification_port: Port for sending notifications
        """
        self.event_log_repository = event_log_repository
        self.salesforce_port = salesforce_port
        self.metrics_port = metrics_port
        self.notification_port = notification_port
    
    async def execute(self, command: CollectEventLogsCommand) -> CollectEventLogsResult:
        """
        Execute the collect event logs command.
        
        Args:
            command: The command containing collection parameters
            
        Returns:
            Result of the collection operation
        """
        start_time = datetime.utcnow()
        errors = []
        warnings = []
        collected_logs = []
        skipped_logs = []
        failed_logs = []
        
        logger.info(
            f"Starting event log collection for organization {command.organization_id} "
            f"with correlation ID {command.correlation_id}"
        )
        
        # Record metrics
        self.metrics_port.increment_counter('event_log_collection_started', labels={
            'organization_id': command.organization_id,
            'strategy': command.strategy.value
        })
        
        try:
            # Authenticate with Salesforce
            session = await self._authenticate(command.credentials)
            
            # Get organization info
            org_info = await self.salesforce_port.get_organization_info(session)
            
            # Discover available event logs
            discovered_logs = await self._discover_event_logs(
                session,
                command,
                errors,
                warnings
            )
            
            logger.info(f"Discovered {len(discovered_logs)} event logs")
            
            # Process discovered logs based on strategy
            logs_to_collect = await self._filter_logs_by_strategy(
                discovered_logs,
                command,
                skipped_logs
            )
            
            logger.info(f"Will collect {len(logs_to_collect)} event logs")
            
            # Collect logs in batches
            if logs_to_collect:
                await self._collect_logs_batch(
                    logs_to_collect,
                    session,
                    command,
                    collected_logs,
                    failed_logs,
                    errors
                )
            
            # Get API limits after collection
            api_limits = await self.salesforce_port.get_api_limits(session)
            
            # Auto-start processing if requested
            if command.auto_start_processing and collected_logs:
                await self._initiate_processing(collected_logs, command)
            
            # Create result
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            result = CollectEventLogsResult(
                success=len(errors) == 0,
                correlation_id=command.correlation_id,
                total_discovered=len(discovered_logs),
                total_collected=len(collected_logs),
                total_skipped=len(skipped_logs),
                total_failed=len(failed_logs),
                collected_logs=collected_logs,
                skipped_logs=skipped_logs,
                failed_logs=failed_logs,
                start_time=start_time,
                end_time=end_time,
                duration_seconds=duration,
                errors=errors,
                warnings=warnings,
                session_info={'organization_id': org_info.get('Id'), 'name': org_info.get('Name')},
                api_limits=api_limits
            )
            
            # Send notifications if requested
            if command.notify_on_completion:
                await self._send_completion_notification(result, command)
            
            # Record success metrics
            self.metrics_port.increment_counter('event_log_collection_completed', labels={
                'organization_id': command.organization_id,
                'success': 'true'
            })
            self.metrics_port.observe_histogram(
                'event_log_collection_duration_seconds',
                duration,
                labels={'organization_id': command.organization_id}
            )
            
            return result
            
        except Exception as e:
            logger.error(f"Error during event log collection: {str(e)}")
            errors.append(str(e))
            
            # Record failure metrics
            self.metrics_port.increment_counter('event_log_collection_completed', labels={
                'organization_id': command.organization_id,
                'success': 'false'
            })
            
            # Send error notification if requested
            if command.notify_on_error:
                await self._send_error_notification(str(e), command)
            
            # Create failure result
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            return CollectEventLogsResult(
                success=False,
                correlation_id=command.correlation_id,
                total_discovered=0,
                total_collected=len(collected_logs),
                total_skipped=len(skipped_logs),
                total_failed=len(failed_logs),
                collected_logs=collected_logs,
                skipped_logs=skipped_logs,
                failed_logs=failed_logs,
                start_time=start_time,
                end_time=end_time,
                duration_seconds=duration,
                errors=errors,
                warnings=warnings
            )
    
    async def _authenticate(self, credentials: SalesforceCredentials) -> SalesforceSession:
        """Authenticate with Salesforce."""
        logger.debug("Authenticating with Salesforce")
        return await self.salesforce_port.authenticate(credentials)
    
    async def _discover_event_logs(
        self,
        session: SalesforceSession,
        command: CollectEventLogsCommand,
        errors: List[str],
        warnings: List[str]
    ) -> List[Any]:
        """Discover available event logs from Salesforce."""
        try:
            # Build event type filter
            event_types = command.event_types
            if command.strategy == CollectionStrategy.SPECIFIC_TYPES and not event_types:
                warnings.append("SPECIFIC_TYPES strategy selected but no event types specified")
                return []
            
            # Discover logs
            logs = await self.salesforce_port.list_event_logs(
                session=session,
                event_types=event_types,
                date_from=command.date_from,
                date_to=command.date_to
            )
            
            return logs
            
        except Exception as e:
            error_msg = f"Failed to discover event logs: {str(e)}"
            logger.error(error_msg)
            errors.append(error_msg)
            return []
    
    async def _filter_logs_by_strategy(
        self,
        discovered_logs: List[Any],
        command: CollectEventLogsCommand,
        skipped_logs: List[EventLogDTO]
    ) -> List[Any]:
        """Filter discovered logs based on collection strategy."""
        logs_to_collect = []
        
        for log_info in discovered_logs:
            should_collect = False
            skip_reason = None
            
            if command.strategy == CollectionStrategy.ALL:
                should_collect = True
                
            elif command.strategy == CollectionStrategy.NEW_ONLY:
                # Check if log already exists
                exists = self.event_log_repository.exists(
                    organization_id=command.organization_id,
                    event_type=EventType.from_string(log_info.event_type),
                    log_date=log_info.log_date
                )
                if not exists:
                    should_collect = True
                else:
                    skip_reason = "Already exists in system"
                    
            elif command.strategy == CollectionStrategy.RETRY_FAILED:
                # Check if log exists and is failed
                existing = self._find_existing_log(
                    command.organization_id,
                    log_info.event_type,
                    log_info.log_date
                )
                if existing and existing.processing_status == ProcessingStatus.FAILED:
                    should_collect = True
                else:
                    skip_reason = "Not a failed log"
                    
            elif command.strategy == CollectionStrategy.SPECIFIC_TYPES:
                # Already filtered by event types in discovery
                should_collect = True
            
            if should_collect:
                logs_to_collect.append(log_info)
            elif skip_reason:
                # Create a minimal DTO for skipped logs
                skipped_dto = EventLogDTO(
                    id=log_info.id,
                    event_type=log_info.event_type,
                    log_date=log_info.log_date,
                    file_size=log_info.log_file_length,
                    organization_id=command.organization_id,
                    processing_status='SKIPPED'
                )
                skipped_logs.append(skipped_dto)
        
        return logs_to_collect
    
    async def _collect_logs_batch(
        self,
        logs_to_collect: List[Any],
        session: SalesforceSession,
        command: CollectEventLogsCommand,
        collected_logs: List[EventLogDTO],
        failed_logs: List[Dict[str, Any]],
        errors: List[str]
    ):
        """Collect logs in batches with concurrency control."""
        semaphore = asyncio.Semaphore(command.max_concurrent)
        
        async def collect_single_log(log_info):
            async with semaphore:
                try:
                    # Create or update EventLog entity
                    event_log = self._create_event_log_entity(
                        log_info,
                        command.organization_id
                    )
                    
                    # Save to repository
                    saved_log = self.event_log_repository.save(event_log)
                    
                    # Convert to DTO
                    dto = EventLogMapper.to_dto(saved_log)
                    collected_logs.append(dto)
                    
                    # Record metric
                    self.metrics_port.increment_counter('event_logs_collected', labels={
                        'organization_id': command.organization_id,
                        'event_type': log_info.event_type
                    })
                    
                except Exception as e:
                    error_msg = f"Failed to collect log {log_info.id}: {str(e)}"
                    logger.error(error_msg)
                    failed_logs.append({
                        'log_id': log_info.id,
                        'event_type': log_info.event_type,
                        'error': str(e)
                    })
                    errors.append(error_msg)
        
        # Process logs in batches
        for i in range(0, len(logs_to_collect), command.batch_size):
            batch = logs_to_collect[i:i + command.batch_size]
            tasks = [collect_single_log(log_info) for log_info in batch]
            await asyncio.gather(*tasks, return_exceptions=True)
    
    def _create_event_log_entity(self, log_info: Any, organization_id: str) -> EventLog:
        """Create EventLog entity from Salesforce log info."""
        return EventLog(
            id=log_info.id,
            event_type=EventType.from_string(log_info.event_type),
            log_date=log_info.log_date,
            file_size=log_info.log_file_length,
            organization_id=organization_id,
            processing_status=ProcessingStatus.PENDING,
            log_file_url=log_info.log_file,
            created_date=log_info.created_date
        )
    
    def _find_existing_log(
        self,
        organization_id: str,
        event_type: str,
        log_date: datetime
    ) -> Optional[EventLog]:
        """Find existing log in repository."""
        # This is a simplified version - in production, you might want
        # a specific repository method for this
        logs = self.event_log_repository.find_by_organization_and_date_range(
            organization_id=organization_id,
            date_from=log_date,
            date_to=log_date,
            event_types=[EventType.from_string(event_type)]
        )
        return logs[0] if logs else None
    
    async def _initiate_processing(
        self,
        collected_logs: List[EventLogDTO],
        command: CollectEventLogsCommand
    ):
        """Initiate processing for collected logs."""
        logger.info(f"Initiating processing for {len(collected_logs)} logs")
        
        for dto in collected_logs:
            try:
                # Convert DTO back to entity
                entity = EventLogMapper.to_entity(dto)
                
                # Start processing
                entity.start_processing(processing_run_id=command.correlation_id)
                
                # Save updated entity
                self.event_log_repository.save(entity)
                
                # Update DTO status
                dto.processing_status = entity.processing_status.value
                
            except Exception as e:
                logger.error(f"Failed to initiate processing for log {dto.id}: {str(e)}")
    
    async def _send_completion_notification(
        self,
        result: CollectEventLogsResult,
        command: CollectEventLogsCommand
    ):
        """Send completion notification."""
        try:
            message = (
                f"Event log collection completed\n"
                f"Organization: {command.organization_id}\n"
                f"Total collected: {result.total_collected}\n"
                f"Total skipped: {result.total_skipped}\n"
                f"Total failed: {result.total_failed}\n"
                f"Duration: {result.duration_seconds:.2f} seconds"
            )
            
            await self.notification_port.send_alert(
                title="Event Log Collection Completed",
                message=message,
                priority=NotificationPriority.LOW,
                metadata={'correlation_id': command.correlation_id}
            )
        except Exception as e:
            logger.error(f"Failed to send completion notification: {str(e)}")
    
    async def _send_error_notification(
        self,
        error: str,
        command: CollectEventLogsCommand
    ):
        """Send error notification."""
        try:
            message = (
                f"Event log collection failed\n"
                f"Organization: {command.organization_id}\n"
                f"Error: {error}"
            )
            
            await self.notification_port.send_alert(
                title="Event Log Collection Failed",
                message=message,
                priority=NotificationPriority.HIGH,
                metadata={'correlation_id': command.correlation_id}
            )
        except Exception as e:
            logger.error(f"Failed to send error notification: {str(e)}")