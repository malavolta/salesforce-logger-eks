"""
Event Orchestrator Service for the Application Layer.

This module implements complex workflow orchestration for event log processing,
coordinating multiple use cases and managing the overall processing pipeline.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, Tuple
from enum import Enum
import asyncio
import logging
from uuid import uuid4

from ..use_cases.commands.collect_event_logs import (
    CollectEventLogsCommand,
    CollectEventLogsUseCase,
    CollectionStrategy
)
from ..use_cases.commands.process_api_calls import (
    ProcessApiCallsCommand,
    ProcessApiCallsUseCase,
    ProcessingMode,
    ErrorHandlingStrategy
)
from ..use_cases.queries.get_event_logs import (
    GetEventLogsQuery,
    GetEventLogsUseCase,
    SortField,
    SortOrder
)
from ..use_cases.queries.get_metrics import (
    GetMetricsQuery,
    GetMetricsUseCase,
    MetricType
)
from ..interfaces.salesforce_port import SalesforceCredentials
from ..interfaces.notification_port import INotificationPort, NotificationPriority
from ..interfaces.metrics_port import IMetricsPort
from ..dtos.event_log_dto import EventLogDTO
from ..dtos.metrics_dto import ProcessingMetricsDTO, HealthMetricsDTO


logger = logging.getLogger(__name__)


class OrchestrationStrategy(Enum):
    """Strategy for orchestrating event processing."""
    FULL_PIPELINE = "full_pipeline"  # Collect and process in sequence
    COLLECT_ONLY = "collect_only"  # Only collect logs
    PROCESS_ONLY = "process_only"  # Only process existing logs
    RETRY_FAILED = "retry_failed"  # Retry failed logs
    HEALTH_CHECK = "health_check"  # Perform health check


class PipelineStage(Enum):
    """Stages in the processing pipeline."""
    INITIALIZATION = "initialization"
    COLLECTION = "collection"
    VALIDATION = "validation"
    PROCESSING = "processing"
    METRICS = "metrics"
    CLEANUP = "cleanup"
    COMPLETION = "completion"


@dataclass
class OrchestrationConfig:
    """Configuration for event orchestration."""
    
    strategy: OrchestrationStrategy
    organization_id: str
    credentials: Optional[SalesforceCredentials] = None
    
    # Collection settings
    collection_strategy: CollectionStrategy = CollectionStrategy.NEW_ONLY
    event_types: Optional[List[str]] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    
    # Processing settings
    processing_mode: ProcessingMode = ProcessingMode.BATCH
    batch_size: int = 1000
    max_concurrent: int = 5
    error_strategy: ErrorHandlingStrategy = ErrorHandlingStrategy.CONTINUE
    
    # Pipeline control
    stop_on_error: bool = False
    max_retries: int = 3
    retry_delay_seconds: int = 60
    timeout_minutes: int = 60
    
    # Notifications
    notify_on_stage_completion: bool = False
    notify_on_error: bool = True
    notify_on_completion: bool = True
    
    # Monitoring
    collect_metrics: bool = True
    perform_health_check: bool = True
    
    # Metadata
    initiated_by: Optional[str] = None
    correlation_id: Optional[str] = None
    
    def __post_init__(self):
        """Generate correlation ID if not provided."""
        if not self.correlation_id:
            self.correlation_id = str(uuid4())


@dataclass
class OrchestrationResult:
    """Result of the orchestration process."""
    
    success: bool
    correlation_id: str
    strategy: OrchestrationStrategy
    
    # Stage results
    stages_completed: List[PipelineStage]
    stages_failed: List[PipelineStage]
    current_stage: Optional[PipelineStage]
    
    # Collection results
    logs_collected: int
    logs_failed_collection: int
    
    # Processing results
    logs_processed: int
    logs_failed_processing: int
    api_calls_extracted: int
    
    # Timing
    start_time: datetime
    end_time: datetime
    duration_seconds: float
    
    # Metrics
    processing_metrics: Optional[ProcessingMetricsDTO] = None
    health_metrics: Optional[HealthMetricsDTO] = None
    
    # Errors and warnings
    errors: List[str]
    warnings: List[str]
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert result to dictionary."""
        return {
            'success': self.success,
            'correlation_id': self.correlation_id,
            'strategy': self.strategy.value,
            'stages_completed': [stage.value for stage in self.stages_completed],
            'stages_failed': [stage.value for stage in self.stages_failed],
            'current_stage': self.current_stage.value if self.current_stage else None,
            'logs_collected': self.logs_collected,
            'logs_failed_collection': self.logs_failed_collection,
            'logs_processed': self.logs_processed,
            'logs_failed_processing': self.logs_failed_processing,
            'api_calls_extracted': self.api_calls_extracted,
            'start_time': self.start_time.isoformat(),
            'end_time': self.end_time.isoformat(),
            'duration_seconds': self.duration_seconds,
            'processing_metrics': self.processing_metrics.to_dict() if self.processing_metrics else None,
            'health_metrics': self.health_metrics.to_dict() if self.health_metrics else None,
            'errors': self.errors,
            'warnings': self.warnings
        }


class EventOrchestrator:
    """
    Service for orchestrating complex event processing workflows.
    
    This service coordinates multiple use cases to implement complete
    processing pipelines, managing dependencies and error handling.
    """
    
    def __init__(
        self,
        collect_use_case: CollectEventLogsUseCase,
        process_use_case: ProcessApiCallsUseCase,
        get_logs_use_case: GetEventLogsUseCase,
        get_metrics_use_case: GetMetricsUseCase,
        notification_port: INotificationPort,
        metrics_port: IMetricsPort
    ):
        """
        Initialize the orchestrator with required dependencies.
        
        Args:
            collect_use_case: Use case for collecting event logs
            process_use_case: Use case for processing API calls
            get_logs_use_case: Use case for querying event logs
            get_metrics_use_case: Use case for querying metrics
            notification_port: Port for sending notifications
            metrics_port: Port for metrics collection
        """
        self.collect_use_case = collect_use_case
        self.process_use_case = process_use_case
        self.get_logs_use_case = get_logs_use_case
        self.get_metrics_use_case = get_metrics_use_case
        self.notification_port = notification_port
        self.metrics_port = metrics_port
        
        self._running_pipelines: Dict[str, Any] = {}
    
    async def orchestrate(self, config: OrchestrationConfig) -> OrchestrationResult:
        """
        Orchestrate the event processing pipeline.
        
        Args:
            config: Configuration for the orchestration
            
        Returns:
            Result of the orchestration process
        """
        start_time = datetime.utcnow()
        stages_completed = []
        stages_failed = []
        current_stage = None
        errors = []
        warnings = []
        
        # Initialize result counters
        logs_collected = 0
        logs_failed_collection = 0
        logs_processed = 0
        logs_failed_processing = 0
        api_calls_extracted = 0
        
        logger.info(
            f"Starting orchestration with strategy {config.strategy.value} "
            f"for organization {config.organization_id}"
        )
        
        # Register pipeline
        self._running_pipelines[config.correlation_id] = {
            'config': config,
            'start_time': start_time,
            'status': 'running'
        }
        
        try:
            # Initialize pipeline
            current_stage = PipelineStage.INITIALIZATION
            await self._initialize_pipeline(config)
            stages_completed.append(PipelineStage.INITIALIZATION)
            
            # Execute based on strategy
            if config.strategy == OrchestrationStrategy.FULL_PIPELINE:
                # Collect logs
                current_stage = PipelineStage.COLLECTION
                collection_result = await self._execute_collection(config, errors, warnings)
                if collection_result:
                    logs_collected = collection_result.total_collected
                    logs_failed_collection = collection_result.total_failed
                    stages_completed.append(PipelineStage.COLLECTION)
                    
                    # Process collected logs
                    if collection_result.collected_logs:
                        current_stage = PipelineStage.PROCESSING
                        processing_result = await self._execute_processing(
                            [log.id for log in collection_result.collected_logs],
                            config,
                            errors,
                            warnings
                        )
                        if processing_result:
                            logs_processed = processing_result.total_logs_processed
                            logs_failed_processing = processing_result.total_logs_failed
                            api_calls_extracted = processing_result.total_api_calls_extracted
                            stages_completed.append(PipelineStage.PROCESSING)
                        else:
                            stages_failed.append(PipelineStage.PROCESSING)
                else:
                    stages_failed.append(PipelineStage.COLLECTION)
                    
            elif config.strategy == OrchestrationStrategy.COLLECT_ONLY:
                current_stage = PipelineStage.COLLECTION
                collection_result = await self._execute_collection(config, errors, warnings)
                if collection_result:
                    logs_collected = collection_result.total_collected
                    logs_failed_collection = collection_result.total_failed
                    stages_completed.append(PipelineStage.COLLECTION)
                else:
                    stages_failed.append(PipelineStage.COLLECTION)
                    
            elif config.strategy == OrchestrationStrategy.PROCESS_ONLY:
                # Query logs to process
                current_stage = PipelineStage.VALIDATION
                logs_to_process = await self._get_logs_to_process(config)
                stages_completed.append(PipelineStage.VALIDATION)
                
                if logs_to_process:
                    current_stage = PipelineStage.PROCESSING
                    processing_result = await self._execute_processing(
                        [log.id for log in logs_to_process],
                        config,
                        errors,
                        warnings
                    )
                    if processing_result:
                        logs_processed = processing_result.total_logs_processed
                        logs_failed_processing = processing_result.total_logs_failed
                        api_calls_extracted = processing_result.total_api_calls_extracted
                        stages_completed.append(PipelineStage.PROCESSING)
                    else:
                        stages_failed.append(PipelineStage.PROCESSING)
                        
            elif config.strategy == OrchestrationStrategy.RETRY_FAILED:
                current_stage = PipelineStage.VALIDATION
                failed_logs = await self._get_failed_logs(config)
                stages_completed.append(PipelineStage.VALIDATION)
                
                if failed_logs:
                    current_stage = PipelineStage.PROCESSING
                    processing_result = await self._retry_failed_logs(
                        failed_logs,
                        config,
                        errors,
                        warnings
                    )
                    if processing_result:
                        logs_processed = processing_result.total_logs_processed
                        logs_failed_processing = processing_result.total_logs_failed
                        api_calls_extracted = processing_result.total_api_calls_extracted
                        stages_completed.append(PipelineStage.PROCESSING)
                    else:
                        stages_failed.append(PipelineStage.PROCESSING)
                        
            elif config.strategy == OrchestrationStrategy.HEALTH_CHECK:
                current_stage = PipelineStage.METRICS
                health_result = await self._perform_health_check(config)
                stages_completed.append(PipelineStage.METRICS)
            
            # Collect metrics if requested
            if config.collect_metrics and config.strategy != OrchestrationStrategy.HEALTH_CHECK:
                current_stage = PipelineStage.METRICS
                await self._collect_pipeline_metrics(config, stages_completed)
                stages_completed.append(PipelineStage.METRICS)
            
            # Cleanup
            current_stage = PipelineStage.CLEANUP
            await self._cleanup_pipeline(config)
            stages_completed.append(PipelineStage.CLEANUP)
            
            # Mark completion
            current_stage = PipelineStage.COMPLETION
            stages_completed.append(PipelineStage.COMPLETION)
            
            # Calculate final metrics
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            # Get final metrics if available
            processing_metrics = None
            health_metrics = None
            if config.collect_metrics:
                processing_metrics = await self._get_processing_metrics(config, start_time, end_time)
                if config.perform_health_check:
                    health_metrics = await self._get_health_metrics(config)
            
            # Create result
            result = OrchestrationResult(
                success=len(stages_failed) == 0,
                correlation_id=config.correlation_id,
                strategy=config.strategy,
                stages_completed=stages_completed,
                stages_failed=stages_failed,
                current_stage=current_stage,
                logs_collected=logs_collected,
                logs_failed_collection=logs_failed_collection,
                logs_processed=logs_processed,
                logs_failed_processing=logs_failed_processing,
                api_calls_extracted=api_calls_extracted,
                start_time=start_time,
                end_time=end_time,
                duration_seconds=duration,
                processing_metrics=processing_metrics,
                health_metrics=health_metrics,
                errors=errors,
                warnings=warnings
            )
            
            # Send completion notification
            if config.notify_on_completion:
                await self._send_completion_notification(result, config)
            
            return result
            
        except Exception as e:
            logger.error(f"Orchestration failed: {str(e)}")
            errors.append(str(e))
            
            if current_stage:
                stages_failed.append(current_stage)
            
            # Send error notification
            if config.notify_on_error:
                await self._send_error_notification(str(e), config)
            
            # Create failure result
            end_time = datetime.utcnow()
            duration = (end_time - start_time).total_seconds()
            
            return OrchestrationResult(
                success=False,
                correlation_id=config.correlation_id,
                strategy=config.strategy,
                stages_completed=stages_completed,
                stages_failed=stages_failed,
                current_stage=current_stage,
                logs_collected=logs_collected,
                logs_failed_collection=logs_failed_collection,
                logs_processed=logs_processed,
                logs_failed_processing=logs_failed_processing,
                api_calls_extracted=api_calls_extracted,
                start_time=start_time,
                end_time=end_time,
                duration_seconds=duration,
                errors=errors,
                warnings=warnings
            )
        finally:
            # Unregister pipeline
            self._running_pipelines.pop(config.correlation_id, None)
    
    async def _initialize_pipeline(self, config: OrchestrationConfig):
        """Initialize the processing pipeline."""
        logger.info(f"Initializing pipeline {config.correlation_id}")
        
        # Record pipeline start
        self.metrics_port.increment_counter('pipeline_started', labels={
            'strategy': config.strategy.value,
            'organization_id': config.organization_id
        })
    
    async def _execute_collection(
        self,
        config: OrchestrationConfig,
        errors: List[str],
        warnings: List[str]
    ):
        """Execute log collection."""
        if not config.credentials:
            errors.append("Salesforce credentials required for collection")
            return None
        
        command = CollectEventLogsCommand(
            organization_id=config.organization_id,
            credentials=config.credentials,
            strategy=config.collection_strategy,
            event_types=config.event_types,
            date_from=config.date_from,
            date_to=config.date_to,
            batch_size=config.batch_size,
            max_concurrent=config.max_concurrent,
            auto_start_processing=False,
            notify_on_completion=False,
            notify_on_error=False,
            initiated_by=config.initiated_by,
            correlation_id=config.correlation_id
        )
        
        result = await self.collect_use_case.execute(command)
        
        errors.extend(result.errors)
        warnings.extend(result.warnings)
        
        if config.notify_on_stage_completion:
            await self._send_stage_notification(
                PipelineStage.COLLECTION,
                result.success,
                config
            )
        
        return result if result.success else None
    
    async def _execute_processing(
        self,
        log_ids: List[str],
        config: OrchestrationConfig,
        errors: List[str],
        warnings: List[str]
    ):
        """Execute API call processing."""
        command = ProcessApiCallsCommand(
            event_log_ids=log_ids,
            processing_run_id=config.correlation_id,
            mode=config.processing_mode,
            batch_size=config.batch_size,
            max_concurrent=config.max_concurrent,
            error_strategy=config.error_strategy,
            max_retries=config.max_retries,
            retry_delay_seconds=config.retry_delay_seconds,
            notify_on_completion=False,
            notify_on_error=False,
            initiated_by=config.initiated_by,
            correlation_id=config.correlation_id
        )
        
        result = await self.process_use_case.execute(command)
        
        errors.extend(result.errors)
        warnings.extend(result.warnings)
        
        if config.notify_on_stage_completion:
            await self._send_stage_notification(
                PipelineStage.PROCESSING,
                result.success,
                config
            )
        
        return result if result.success or not config.stop_on_error else None
    
    async def _get_logs_to_process(self, config: OrchestrationConfig) -> List[EventLogDTO]:
        """Get logs that need processing."""
        query = GetEventLogsQuery(
            organization_id=config.organization_id,
            event_types=config.event_types,
            processing_status='PENDING',
            date_from=config.date_from,
            date_to=config.date_to,
            limit=100,
            sort_by=SortField.LOG_DATE,
            sort_order=SortOrder.ASC
        )
        
        result = self.get_logs_use_case.execute(query)
        return result.event_logs if result.success else []
    
    async def _get_failed_logs(self, config: OrchestrationConfig) -> List[EventLogDTO]:
        """Get failed logs for retry."""
        query = GetEventLogsQuery(
            organization_id=config.organization_id,
            event_types=config.event_types,
            processing_status='FAILED',
            date_from=config.date_from,
            date_to=config.date_to,
            is_retriable=True,
            limit=100,
            sort_by=SortField.PROCESSING_ATTEMPTS,
            sort_order=SortOrder.ASC
        )
        
        result = self.get_logs_use_case.execute(query)
        return result.event_logs if result.success else []
    
    async def _retry_failed_logs(
        self,
        failed_logs: List[EventLogDTO],
        config: OrchestrationConfig,
        errors: List[str],
        warnings: List[str]
    ):
        """Retry processing of failed logs."""
        # Reset status of failed logs (would need domain logic)
        log_ids = [log.id for log in failed_logs]
        
        # Process with retry strategy
        return await self._execute_processing(
            log_ids,
            config,
            errors,
            warnings
        )
    
    async def _perform_health_check(self, config: OrchestrationConfig):
        """Perform system health check."""
        query = GetMetricsQuery(
            metric_type=MetricType.HEALTH,
            start_time=datetime.utcnow() - timedelta(minutes=5),
            end_time=datetime.utcnow(),
            organization_id=config.organization_id
        )
        
        result = self.get_metrics_use_case.execute(query)
        return result.health_metrics if result.success else None
    
    async def _collect_pipeline_metrics(
        self,
        config: OrchestrationConfig,
        stages_completed: List[PipelineStage]
    ):
        """Collect metrics for the pipeline execution."""
        self.metrics_port.increment_counter('pipeline_stages_completed', 
                                           value=len(stages_completed))
        
        for stage in stages_completed:
            self.metrics_port.increment_counter('pipeline_stage_completed', labels={
                'stage': stage.value,
                'strategy': config.strategy.value
            })
    
    async def _cleanup_pipeline(self, config: OrchestrationConfig):
        """Clean up pipeline resources."""
        logger.info(f"Cleaning up pipeline {config.correlation_id}")
        # Perform any necessary cleanup
    
    async def _get_processing_metrics(
        self,
        config: OrchestrationConfig,
        start_time: datetime,
        end_time: datetime
    ) -> Optional[ProcessingMetricsDTO]:
        """Get processing metrics for the pipeline."""
        query = GetMetricsQuery(
            metric_type=MetricType.PROCESSING,
            start_time=start_time,
            end_time=end_time,
            organization_id=config.organization_id,
            processing_run_id=config.correlation_id
        )
        
        result = self.get_metrics_use_case.execute(query)
        return result.processing_metrics if result.success else None
    
    async def _get_health_metrics(
        self,
        config: OrchestrationConfig
    ) -> Optional[HealthMetricsDTO]:
        """Get health metrics."""
        query = GetMetricsQuery(
            metric_type=MetricType.HEALTH,
            start_time=datetime.utcnow() - timedelta(minutes=5),
            end_time=datetime.utcnow(),
            organization_id=config.organization_id
        )
        
        result = self.get_metrics_use_case.execute(query)
        return result.health_metrics if result.success else None
    
    async def _send_stage_notification(
        self,
        stage: PipelineStage,
        success: bool,
        config: OrchestrationConfig
    ):
        """Send notification for stage completion."""
        try:
            status = "completed" if success else "failed"
            await self.notification_port.send_alert(
                title=f"Pipeline Stage {stage.value} {status}",
                message=f"Stage {stage.value} {status} for organization {config.organization_id}",
                priority=NotificationPriority.LOW if success else NotificationPriority.MEDIUM,
                metadata={'correlation_id': config.correlation_id}
            )
        except Exception as e:
            logger.error(f"Failed to send stage notification: {str(e)}")
    
    async def _send_completion_notification(
        self,
        result: OrchestrationResult,
        config: OrchestrationConfig
    ):
        """Send pipeline completion notification."""
        try:
            message = (
                f"Pipeline completed\n"
                f"Strategy: {config.strategy.value}\n"
                f"Organization: {config.organization_id}\n"
                f"Logs collected: {result.logs_collected}\n"
                f"Logs processed: {result.logs_processed}\n"
                f"API calls extracted: {result.api_calls_extracted}\n"
                f"Duration: {result.duration_seconds:.2f} seconds\n"
                f"Success: {result.success}"
            )
            
            await self.notification_port.send_alert(
                title="Pipeline Completed",
                message=message,
                priority=NotificationPriority.LOW if result.success else NotificationPriority.HIGH,
                metadata={'correlation_id': config.correlation_id}
            )
        except Exception as e:
            logger.error(f"Failed to send completion notification: {str(e)}")
    
    async def _send_error_notification(
        self,
        error: str,
        config: OrchestrationConfig
    ):
        """Send error notification."""
        try:
            await self.notification_port.send_alert(
                title="Pipeline Failed",
                message=f"Pipeline failed for organization {config.organization_id}: {error}",
                priority=NotificationPriority.HIGH,
                metadata={'correlation_id': config.correlation_id}
            )
        except Exception as e:
            logger.error(f"Failed to send error notification: {str(e)}")
    
    def get_running_pipelines(self) -> Dict[str, Any]:
        """Get information about currently running pipelines."""
        return self._running_pipelines.copy()
    
    def cancel_pipeline(self, correlation_id: str) -> bool:
        """
        Cancel a running pipeline.
        
        Args:
            correlation_id: ID of the pipeline to cancel
            
        Returns:
            True if pipeline was cancelled, False if not found
        """
        if correlation_id in self._running_pipelines:
            self._running_pipelines[correlation_id]['status'] = 'cancelled'
            return True
        return False