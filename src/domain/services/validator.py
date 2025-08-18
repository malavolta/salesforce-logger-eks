"""Domain service for complex validation logic."""

from typing import List, Dict, Any, Optional, Tuple, Set
from datetime import datetime, timedelta
import re
from dataclasses import dataclass

from ..entities.event_log import EventLog
from ..entities.api_call import ApiCall
from ..entities.processing_run import ProcessingRun
from ..value_objects.event_type import EventType
from ..value_objects.processing_status import ProcessingStatus
from ..exceptions.domain_exceptions import ValidationError, BusinessRuleViolation


@dataclass
class ValidationResult:
    """Result of validation operation."""
    is_valid: bool
    errors: List[str]
    warnings: List[str]
    validated_fields: Dict[str, bool]


@dataclass
class ValidationRule:
    """Defines a validation rule."""
    name: str
    field: str
    rule_type: str  # 'required', 'format', 'range', 'business'
    parameters: Dict[str, Any]
    error_message: str
    severity: str  # 'error', 'warning'


class DomainValidator:
    """
    Domain service for complex validation logic.
    Contains business rules validation that spans multiple entities.
    """
    
    # Validation constants
    MAX_FILE_SIZE_MB = 1000
    MIN_FILE_SIZE_BYTES = 1
    MAX_BATCH_SIZE = 1000
    MAX_RETRY_ATTEMPTS = 3
    MAX_PROCESSING_DURATION_HOURS = 24
    
    # Regex patterns
    REQUEST_ID_PATTERN = re.compile(r'^[a-fA-F0-9]{8}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{4}-[a-fA-F0-9]{12}$')
    ENDPOINT_PATTERN = re.compile(r'^/[a-zA-Z0-9/_\-\.]+$')
    ORG_ID_PATTERN = re.compile(r'^00D[a-zA-Z0-9]{15}$')
    USER_ID_PATTERN = re.compile(r'^005[a-zA-Z0-9]{15}$')
    
    def __init__(self):
        """Initialize the validator."""
        self._validation_rules = self._initialize_validation_rules()
    
    def _initialize_validation_rules(self) -> Dict[str, List[ValidationRule]]:
        """Initialize validation rules for different entities."""
        return {
            'event_log': [
                ValidationRule(
                    name='id_required',
                    field='id',
                    rule_type='required',
                    parameters={},
                    error_message='Event log ID is required',
                    severity='error'
                ),
                ValidationRule(
                    name='file_size_range',
                    field='file_size',
                    rule_type='range',
                    parameters={'min': self.MIN_FILE_SIZE_BYTES, 'max': self.MAX_FILE_SIZE_MB * 1024 * 1024},
                    error_message=f'File size must be between {self.MIN_FILE_SIZE_BYTES} bytes and {self.MAX_FILE_SIZE_MB} MB',
                    severity='error'
                ),
                ValidationRule(
                    name='log_date_valid',
                    field='log_date',
                    rule_type='business',
                    parameters={'max_age_days': 90},
                    error_message='Log date cannot be older than 90 days',
                    severity='warning'
                ),
            ],
            'api_call': [
                ValidationRule(
                    name='request_id_format',
                    field='request_id',
                    rule_type='format',
                    parameters={'pattern': self.REQUEST_ID_PATTERN},
                    error_message='Request ID must be a valid UUID',
                    severity='error'
                ),
                ValidationRule(
                    name='endpoint_format',
                    field='endpoint',
                    rule_type='format',
                    parameters={'pattern': self.ENDPOINT_PATTERN},
                    error_message='Endpoint must be a valid path',
                    severity='error'
                ),
                ValidationRule(
                    name='status_code_range',
                    field='status_code',
                    rule_type='range',
                    parameters={'min': 100, 'max': 599},
                    error_message='Status code must be between 100 and 599',
                    severity='error'
                ),
            ],
        }
    
    def validate_event_log(self, event_log: EventLog) -> ValidationResult:
        """
        Validate an event log against business rules.
        
        Args:
            event_log: Event log to validate
            
        Returns:
            ValidationResult with validation details
        """
        errors = []
        warnings = []
        validated_fields = {}
        
        # Apply validation rules
        rules = self._validation_rules.get('event_log', [])
        for rule in rules:
            is_valid, message = self._apply_rule(event_log, rule)
            validated_fields[rule.field] = is_valid
            
            if not is_valid:
                if rule.severity == 'error':
                    errors.append(message)
                else:
                    warnings.append(message)
        
        # Additional business rules
        
        # Check if log can be processed
        if event_log.processing_status == ProcessingStatus.COMPLETED:
            warnings.append('Event log already processed')
        
        # Check retry attempts
        if event_log.retry_count >= self.MAX_RETRY_ATTEMPTS:
            errors.append(f'Retry attempts ({event_log.retry_count}) exceeded maximum ({self.MAX_RETRY_ATTEMPTS})')
        
        # Check processing duration
        if event_log.processing_started_at and event_log.processing_completed_at:
            duration = event_log.processing_completed_at - event_log.processing_started_at
            if duration.total_seconds() > self.MAX_PROCESSING_DURATION_HOURS * 3600:
                warnings.append(f'Processing duration exceeded {self.MAX_PROCESSING_DURATION_HOURS} hours')
        
        # Check file size for event type
        if not self._validate_file_size_for_type(event_log):
            warnings.append(f'Unusual file size for event type {event_log.event_type}')
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            validated_fields=validated_fields
        )
    
    def validate_api_call(self, api_call: ApiCall) -> ValidationResult:
        """
        Validate an API call against business rules.
        
        Args:
            api_call: API call to validate
            
        Returns:
            ValidationResult with validation details
        """
        errors = []
        warnings = []
        validated_fields = {}
        
        # Apply validation rules
        rules = self._validation_rules.get('api_call', [])
        for rule in rules:
            is_valid, message = self._apply_rule(api_call, rule)
            validated_fields[rule.field] = is_valid
            
            if not is_valid:
                if rule.severity == 'error':
                    errors.append(message)
                else:
                    warnings.append(message)
        
        # Additional business rules
        
        # Validate organization ID format
        if api_call.organization_id and not self.ORG_ID_PATTERN.match(api_call.organization_id):
            errors.append(f'Invalid organization ID format: {api_call.organization_id}')
        
        # Validate user ID format
        if api_call.user_id and not self.USER_ID_PATTERN.match(api_call.user_id):
            errors.append(f'Invalid user ID format: {api_call.user_id}')
        
        # Check response time
        if api_call.response_time_ms < 0:
            errors.append('Response time cannot be negative')
        elif api_call.response_time_ms > 300000:  # 5 minutes
            warnings.append('Response time exceeds 5 minutes')
        
        # Check request/response size
        if api_call.request_size and api_call.request_size > 10 * 1024 * 1024:  # 10MB
            warnings.append('Request size exceeds 10MB')
        
        if api_call.response_size and api_call.response_size > 50 * 1024 * 1024:  # 50MB
            warnings.append('Response size exceeds 50MB')
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            validated_fields=validated_fields
        )
    
    def validate_processing_run(self, processing_run: ProcessingRun) -> ValidationResult:
        """
        Validate a processing run against business rules.
        
        Args:
            processing_run: Processing run to validate
            
        Returns:
            ValidationResult with validation details
        """
        errors = []
        warnings = []
        validated_fields = {}
        
        # Validate batch configuration
        if processing_run.batch_config:
            if processing_run.batch_config.batch_size > self.MAX_BATCH_SIZE:
                errors.append(f'Batch size ({processing_run.batch_config.batch_size}) exceeds maximum ({self.MAX_BATCH_SIZE})')
            
            if processing_run.batch_config.batch_size < 1:
                errors.append('Batch size must be at least 1')
            
            if processing_run.batch_config.parallel_workers < 1:
                errors.append('Parallel workers must be at least 1')
            elif processing_run.batch_config.parallel_workers > 100:
                warnings.append('Using more than 100 parallel workers may cause performance issues')
        
        # Validate status transitions
        if processing_run.status == ProcessingStatus.COMPLETED and not processing_run.end_time:
            errors.append('Completed run must have end time')
        
        if processing_run.status == ProcessingStatus.FAILED and not processing_run.errors:
            warnings.append('Failed run should have error messages')
        
        # Validate metrics
        metrics = processing_run.get_metrics()
        if metrics.failed_items > metrics.total_items:
            errors.append('Failed items cannot exceed total items')
        
        if metrics.processed_items > metrics.total_items:
            errors.append('Processed items cannot exceed total items')
        
        # Check duration
        if processing_run.start_time and processing_run.end_time:
            duration = processing_run.end_time - processing_run.start_time
            if duration.total_seconds() < 0:
                errors.append('End time cannot be before start time')
            elif duration.total_seconds() > 86400:  # 24 hours
                warnings.append('Processing run exceeded 24 hours')
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            validated_fields=validated_fields
        )
    
    def validate_batch(
        self,
        event_logs: List[EventLog],
        processing_run: ProcessingRun
    ) -> ValidationResult:
        """
        Validate a batch of event logs for processing.
        
        Args:
            event_logs: List of event logs to validate
            processing_run: Processing run context
            
        Returns:
            ValidationResult with batch validation details
        """
        errors = []
        warnings = []
        validated_fields = {'batch_size': True, 'duplicates': True, 'date_range': True}
        
        # Check batch size
        if not event_logs:
            errors.append('Batch cannot be empty')
            validated_fields['batch_size'] = False
        elif len(event_logs) > self.MAX_BATCH_SIZE:
            errors.append(f'Batch size ({len(event_logs)}) exceeds maximum ({self.MAX_BATCH_SIZE})')
            validated_fields['batch_size'] = False
        
        # Check for duplicates
        log_ids = [log.id for log in event_logs]
        if len(log_ids) != len(set(log_ids)):
            errors.append('Batch contains duplicate event logs')
            validated_fields['duplicates'] = False
        
        # Validate date range
        if event_logs:
            dates = [log.log_date for log in event_logs]
            min_date = min(dates)
            max_date = max(dates)
            date_range = (max_date - min_date).days
            
            if date_range > 30:
                warnings.append(f'Batch spans {date_range} days, consider smaller batches')
            
            # Check if logs are too old
            now = datetime.now()
            oldest_allowed = now - timedelta(days=90)
            if min_date < oldest_allowed:
                warnings.append('Batch contains logs older than 90 days')
        
        # Validate each log
        invalid_logs = []
        for log in event_logs:
            result = self.validate_event_log(log)
            if not result.is_valid:
                invalid_logs.append(log.id)
        
        if invalid_logs:
            errors.append(f'Batch contains {len(invalid_logs)} invalid logs: {invalid_logs[:5]}...')
        
        # Check processing run state
        if processing_run.status != ProcessingStatus.PROCESSING:
            errors.append(f'Processing run must be in PROCESSING state, got {processing_run.status}')
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            validated_fields=validated_fields
        )
    
    def validate_data_integrity(
        self,
        api_calls: List[ApiCall],
        event_logs: List[EventLog]
    ) -> ValidationResult:
        """
        Validate data integrity between API calls and event logs.
        
        Args:
            api_calls: List of API calls
            event_logs: List of event logs
            
        Returns:
            ValidationResult with integrity check results
        """
        errors = []
        warnings = []
        validated_fields = {
            'referential_integrity': True,
            'data_consistency': True,
            'completeness': True
        }
        
        # Build lookup maps
        log_ids = {log.id for log in event_logs}
        api_call_log_ids = {call.event_log_id for call in api_calls if call.event_log_id}
        
        # Check referential integrity
        orphaned_calls = api_call_log_ids - log_ids
        if orphaned_calls:
            errors.append(f'Found {len(orphaned_calls)} API calls with non-existent event logs')
            validated_fields['referential_integrity'] = False
        
        # Check data consistency
        for log in event_logs:
            if log.processing_status == ProcessingStatus.COMPLETED:
                # Should have associated API calls
                log_calls = [c for c in api_calls if c.event_log_id == log.id]
                if not log_calls and log.records_processed > 0:
                    warnings.append(f'Event log {log.id} marked as completed but has no API calls')
                    validated_fields['data_consistency'] = False
        
        # Check completeness
        total_expected_records = sum(
            log.records_processed or 0 
            for log in event_logs 
            if log.processing_status == ProcessingStatus.COMPLETED
        )
        
        if total_expected_records > 0:
            completeness_ratio = len(api_calls) / total_expected_records
            if completeness_ratio < 0.95:  # Less than 95% complete
                warnings.append(f'Data completeness is {completeness_ratio:.1%}, expected at least 95%')
                validated_fields['completeness'] = False
        
        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            validated_fields=validated_fields
        )
    
    # Private helper methods
    
    def _apply_rule(self, entity: Any, rule: ValidationRule) -> Tuple[bool, str]:
        """Apply a validation rule to an entity."""
        try:
            field_value = getattr(entity, rule.field, None)
            
            if rule.rule_type == 'required':
                if field_value is None or field_value == '':
                    return False, rule.error_message
            
            elif rule.rule_type == 'format':
                if field_value and not rule.parameters['pattern'].match(str(field_value)):
                    return False, rule.error_message
            
            elif rule.rule_type == 'range':
                if field_value is not None:
                    min_val = rule.parameters.get('min')
                    max_val = rule.parameters.get('max')
                    
                    if min_val is not None and field_value < min_val:
                        return False, rule.error_message
                    if max_val is not None and field_value > max_val:
                        return False, rule.error_message
            
            elif rule.rule_type == 'business':
                # Custom business rule logic
                if rule.name == 'log_date_valid' and field_value:
                    max_age_days = rule.parameters.get('max_age_days', 90)
                    age_days = (datetime.now() - field_value).days
                    if age_days > max_age_days:
                        return False, rule.error_message
            
            return True, ''
            
        except Exception as e:
            return False, f'Validation error for {rule.field}: {str(e)}'
    
    def _validate_file_size_for_type(self, event_log: EventLog) -> bool:
        """Validate if file size is reasonable for event type."""
        # Define expected size ranges per event type (in MB)
        size_ranges = {
            EventType.API: (0.1, 500),
            EventType.REST_API: (0.1, 500),
            EventType.APEX_EXECUTION: (0.01, 100),
            EventType.LOGIN: (0.01, 50),
            EventType.REPORT: (0.1, 200),
        }
        
        if event_log.event_type in size_ranges:
            min_size_mb, max_size_mb = size_ranges[event_log.event_type]
            file_size_mb = event_log.file_size / (1024 * 1024)
            return min_size_mb <= file_size_mb <= max_size_mb
        
        return True  # No specific validation for other types