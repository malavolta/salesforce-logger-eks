"""Domain service for complex log processing logic."""

from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass
import hashlib
import json

from ..entities.event_log import EventLog
from ..entities.api_call import ApiCall
from ..entities.processing_run import ProcessingRun
from ..value_objects.event_type import EventType
from ..value_objects.processing_status import ProcessingStatus
from ..exceptions.domain_exceptions import (
    ProcessingError,
    ValidationError,
    BusinessRuleViolation
)


@dataclass
class ProcessingContext:
    """Context for processing operations."""
    run_id: str
    batch_size: int
    parallel_workers: int
    error_threshold: float
    retry_policy: Dict[str, Any]
    feature_flags: Dict[str, bool]


@dataclass
class ProcessingResult:
    """Result of processing operation."""
    success: bool
    processed_count: int
    failed_count: int
    skipped_count: int
    api_calls_extracted: int
    processing_time_ms: int
    errors: List[str]
    warnings: List[str]


class LogProcessor:
    """
    Domain service for processing Event Logs.
    Contains complex business logic that spans multiple entities.
    """
    
    # Business constants
    MAX_BATCH_SIZE = 1000
    MIN_BATCH_SIZE = 1
    MAX_PARALLEL_WORKERS = 10
    DEFAULT_ERROR_THRESHOLD = 0.1  # 10% error rate
    
    def __init__(self):
        """Initialize the log processor."""
        self._processing_strategies = self._initialize_strategies()
        
    def _initialize_strategies(self) -> Dict[EventType, callable]:
        """Initialize processing strategies for different event types."""
        return {
            EventType.API: self._process_api_event,
            EventType.REST_API: self._process_api_event,
            EventType.APEX_EXECUTION: self._process_apex_event,
            EventType.APEX_TRIGGER: self._process_apex_event,
            EventType.LOGIN: self._process_login_event,
            EventType.LOGOUT: self._process_logout_event,
            EventType.REPORT: self._process_report_event,
            EventType.DASHBOARD: self._process_dashboard_event,
        }
    
    def process_batch(
        self,
        event_logs: List[EventLog],
        processing_run: ProcessingRun,
        context: ProcessingContext
    ) -> ProcessingResult:
        """
        Process a batch of event logs.
        
        This is the main processing orchestration method that:
        1. Validates the batch
        2. Groups logs by type for optimized processing
        3. Applies appropriate processing strategy
        4. Handles errors and retries
        5. Updates processing run status
        
        Args:
            event_logs: List of event logs to process
            processing_run: The current processing run
            context: Processing context with configuration
            
        Returns:
            ProcessingResult with processing statistics
        """
        start_time = datetime.now()
        errors = []
        warnings = []
        processed_count = 0
        failed_count = 0
        skipped_count = 0
        api_calls_extracted = 0
        
        # Validate batch
        try:
            self._validate_batch(event_logs, context)
        except ValidationError as e:
            return ProcessingResult(
                success=False,
                processed_count=0,
                failed_count=len(event_logs),
                skipped_count=0,
                api_calls_extracted=0,
                processing_time_ms=0,
                errors=[str(e)],
                warnings=[]
            )
        
        # Group logs by type for optimized processing
        grouped_logs = self._group_by_event_type(event_logs)
        
        # Process each group
        for event_type, logs in grouped_logs.items():
            strategy = self._get_processing_strategy(event_type)
            
            for log in logs:
                try:
                    # Check if log can be processed
                    if not log.can_be_processed():
                        skipped_count += 1
                        warnings.append(
                            f"Log {log.id} skipped: {log.processing_status}"
                        )
                        continue
                    
                    # Start processing
                    log.start_processing()
                    processing_run.update_progress(1, 0)
                    
                    # Apply processing strategy
                    api_calls = strategy(log, context)
                    api_calls_extracted += len(api_calls)
                    
                    # Complete processing
                    log.complete_processing(
                        records_processed=len(api_calls),
                        processing_duration_ms=self._calculate_duration(start_time)
                    )
                    processing_run.update_progress(0, 1)
                    processed_count += 1
                    
                except ProcessingError as e:
                    # Handle processing error
                    log.fail_processing(str(e))
                    processing_run.update_progress(0, 0, 1)
                    failed_count += 1
                    errors.append(f"Failed to process {log.id}: {str(e)}")
                    
                    # Check error threshold
                    if self._exceeds_error_threshold(
                        failed_count, len(event_logs), context.error_threshold
                    ):
                        return ProcessingResult(
                            success=False,
                            processed_count=processed_count,
                            failed_count=failed_count,
                            skipped_count=skipped_count,
                            api_calls_extracted=api_calls_extracted,
                            processing_time_ms=self._calculate_duration(start_time),
                            errors=errors,
                            warnings=warnings
                        )
                
                except Exception as e:
                    # Unexpected error
                    log.fail_processing(f"Unexpected error: {str(e)}")
                    failed_count += 1
                    errors.append(f"Unexpected error in {log.id}: {str(e)}")
        
        # Return processing result
        return ProcessingResult(
            success=failed_count == 0,
            processed_count=processed_count,
            failed_count=failed_count,
            skipped_count=skipped_count,
            api_calls_extracted=api_calls_extracted,
            processing_time_ms=self._calculate_duration(start_time),
            errors=errors,
            warnings=warnings
        )
    
    def extract_api_calls(
        self,
        event_log: EventLog,
        raw_content: bytes
    ) -> List[ApiCall]:
        """
        Extract API calls from raw log content.
        
        Args:
            event_log: The event log being processed
            raw_content: Raw CSV or JSON content
            
        Returns:
            List of extracted API calls
        """
        api_calls = []
        
        try:
            # Parse content based on format
            if self._is_json_content(raw_content):
                records = self._parse_json_content(raw_content)
            else:
                records = self._parse_csv_content(raw_content)
            
            # Extract API calls from records
            for record in records:
                api_call = self._create_api_call(event_log, record)
                if api_call:
                    api_calls.append(api_call)
            
            return api_calls
            
        except Exception as e:
            raise ProcessingError(f"Failed to extract API calls: {str(e)}")
    
    def validate_processing_eligibility(
        self,
        event_log: EventLog,
        processing_run: ProcessingRun
    ) -> Tuple[bool, Optional[str]]:
        """
        Validate if an event log is eligible for processing.
        
        Business Rules:
        1. Log must be in valid state
        2. Processing run must be active
        3. Log type must be supported
        4. Retry limits not exceeded
        5. Not already processed successfully
        
        Args:
            event_log: Event log to validate
            processing_run: Current processing run
            
        Returns:
            Tuple of (is_eligible, reason_if_not)
        """
        # Check log state
        if not event_log.can_be_processed():
            return False, f"Log in state {event_log.processing_status}"
        
        # Check processing run state
        if processing_run.status != ProcessingStatus.PROCESSING:
            return False, f"Processing run not active: {processing_run.status}"
        
        # Check if type is supported
        if event_log.event_type not in self._processing_strategies:
            if not event_log.event_type.supports_batch_processing():
                return False, f"Event type {event_log.event_type} not supported for batch"
        
        # Check retry limits
        if event_log.retry_count >= 3:  # Max retries
            return False, f"Retry limit exceeded: {event_log.retry_count}"
        
        # Check if already processed
        if event_log.processing_status == ProcessingStatus.COMPLETED:
            return False, "Already processed successfully"
        
        return True, None
    
    def calculate_processing_priority(
        self,
        event_logs: List[EventLog]
    ) -> List[EventLog]:
        """
        Calculate processing priority and return sorted list.
        
        Priority Rules:
        1. Failed logs with retry attempts left (highest)
        2. Security-related events
        3. API events (high volume)
        4. Older logs
        5. Smaller file sizes (faster to process)
        
        Args:
            event_logs: List of event logs to prioritize
            
        Returns:
            Sorted list by priority
        """
        def priority_score(log: EventLog) -> Tuple[int, datetime, int]:
            score = 0
            
            # Failed with retries available
            if log.processing_status == ProcessingStatus.FAILED and log.retry_count < 3:
                score -= 1000
            
            # Security events
            if log.event_type in [EventType.LOGIN, EventType.LOGOUT, 
                                 EventType.PERMISSION_SET_ASSIGNMENT]:
                score -= 500
            
            # API events
            if log.event_type.is_api_type():
                score -= 300
            
            # Pending (never processed)
            if log.processing_status == ProcessingStatus.PENDING:
                score -= 100
            
            return (score, log.log_date, log.file_size)
        
        return sorted(event_logs, key=priority_score)
    
    # Private helper methods
    
    def _validate_batch(
        self,
        event_logs: List[EventLog],
        context: ProcessingContext
    ) -> None:
        """Validate batch constraints."""
        if not event_logs:
            raise ValidationError("Empty batch provided")
        
        if len(event_logs) > self.MAX_BATCH_SIZE:
            raise ValidationError(
                f"Batch size {len(event_logs)} exceeds maximum {self.MAX_BATCH_SIZE}"
            )
        
        if context.batch_size < self.MIN_BATCH_SIZE:
            raise ValidationError(
                f"Invalid batch size configuration: {context.batch_size}"
            )
    
    def _group_by_event_type(
        self,
        event_logs: List[EventLog]
    ) -> Dict[EventType, List[EventLog]]:
        """Group event logs by type."""
        grouped = {}
        for log in event_logs:
            if log.event_type not in grouped:
                grouped[log.event_type] = []
            grouped[log.event_type].append(log)
        return grouped
    
    def _get_processing_strategy(self, event_type: EventType) -> callable:
        """Get processing strategy for event type."""
        return self._processing_strategies.get(
            event_type,
            self._process_generic_event
        )
    
    def _process_api_event(
        self,
        log: EventLog,
        context: ProcessingContext
    ) -> List[ApiCall]:
        """Process API event type."""
        # Placeholder for actual implementation
        return []
    
    def _process_apex_event(
        self,
        log: EventLog,
        context: ProcessingContext
    ) -> List[ApiCall]:
        """Process Apex event type."""
        # Placeholder for actual implementation
        return []
    
    def _process_login_event(
        self,
        log: EventLog,
        context: ProcessingContext
    ) -> List[ApiCall]:
        """Process login event type."""
        # Placeholder for actual implementation
        return []
    
    def _process_logout_event(
        self,
        log: EventLog,
        context: ProcessingContext
    ) -> List[ApiCall]:
        """Process logout event type."""
        # Placeholder for actual implementation
        return []
    
    def _process_report_event(
        self,
        log: EventLog,
        context: ProcessingContext
    ) -> List[ApiCall]:
        """Process report event type."""
        # Placeholder for actual implementation
        return []
    
    def _process_dashboard_event(
        self,
        log: EventLog,
        context: ProcessingContext
    ) -> List[ApiCall]:
        """Process dashboard event type."""
        # Placeholder for actual implementation
        return []
    
    def _process_generic_event(
        self,
        log: EventLog,
        context: ProcessingContext
    ) -> List[ApiCall]:
        """Process generic event type."""
        # Placeholder for actual implementation
        return []
    
    def _exceeds_error_threshold(
        self,
        failed_count: int,
        total_count: int,
        threshold: float
    ) -> bool:
        """Check if error rate exceeds threshold."""
        if total_count == 0:
            return False
        error_rate = failed_count / total_count
        return error_rate > threshold
    
    def _calculate_duration(self, start_time: datetime) -> int:
        """Calculate duration in milliseconds."""
        delta = datetime.now() - start_time
        return int(delta.total_seconds() * 1000)
    
    def _is_json_content(self, content: bytes) -> bool:
        """Check if content is JSON format."""
        try:
            json.loads(content)
            return True
        except:
            return False
    
    def _parse_json_content(self, content: bytes) -> List[Dict[str, Any]]:
        """Parse JSON content."""
        return json.loads(content)
    
    def _parse_csv_content(self, content: bytes) -> List[Dict[str, Any]]:
        """Parse CSV content."""
        # Placeholder for CSV parsing
        return []
    
    def _create_api_call(
        self,
        event_log: EventLog,
        record: Dict[str, Any]
    ) -> Optional[ApiCall]:
        """Create API call from record."""
        # Placeholder for API call creation
        return None
    
    def process_log(self, event_log: EventLog) -> List[ApiCall]:
        """
        Simple method to process a single log.
        
        Args:
            event_log: The event log to process
            
        Returns:
            List of extracted API calls
        """
        # This is a simplified version for the use case
        # In production, this would download and parse the actual log file
        return []