"""
Mappers for converting between Domain Entities and DTOs.

This module provides mapping functions to convert between domain entities
and their corresponding DTOs, ensuring proper data transformation and isolation.
"""

from typing import List, Optional
from datetime import timedelta

from ...domain.entities import EventLog, ApiCall
from ...domain.value_objects import EventType, ProcessingStatus
from .event_log_dto import EventLogDTO, EventLogSummaryDTO
from .api_call_dto import ApiCallDTO, ApiCallBatchDTO


class EventLogMapper:
    """Mapper for EventLog entity and DTOs."""
    
    @staticmethod
    def to_dto(entity: EventLog) -> EventLogDTO:
        """
        Convert EventLog entity to DTO.
        
        Args:
            entity: EventLog domain entity
            
        Returns:
            EventLogDTO instance
        """
        # Calculate processing duration if applicable
        processing_duration = entity.get_processing_duration()
        processing_duration_seconds = None
        if processing_duration:
            processing_duration_seconds = processing_duration.total_seconds()
        
        return EventLogDTO(
            id=entity.id,
            event_type=entity.event_type.value,
            log_date=entity.log_date,
            file_size=entity.file_size,
            organization_id=entity.organization_id,
            processing_status=entity.processing_status.value,
            log_file_url=entity.log_file_url,
            records_count=entity.records_count,
            created_date=entity.created_date,
            processing_started_at=entity.processing_started_at,
            processing_completed_at=entity.processing_completed_at,
            processing_attempts=entity.processing_attempts,
            last_error=entity.last_error,
            processed_records=entity.processed_records,
            failed_records=entity.failed_records,
            processing_run_id=entity.processing_run_id,
            processing_duration_seconds=processing_duration_seconds,
            success_rate=entity.get_success_rate(),
            is_retriable=entity.can_be_reprocessed()
        )
    
    @staticmethod
    def to_entity(dto: EventLogDTO) -> EventLog:
        """
        Convert EventLogDTO to domain entity.
        
        Args:
            dto: EventLogDTO instance
            
        Returns:
            EventLog domain entity
        """
        return EventLog(
            id=dto.id,
            event_type=EventType.from_string(dto.event_type),
            log_date=dto.log_date,
            file_size=dto.file_size,
            organization_id=dto.organization_id,
            processing_status=ProcessingStatus.from_string(dto.processing_status),
            log_file_url=dto.log_file_url,
            records_count=dto.records_count,
            created_date=dto.created_date,
            processing_started_at=dto.processing_started_at,
            processing_completed_at=dto.processing_completed_at,
            processing_attempts=dto.processing_attempts,
            last_error=dto.last_error,
            processed_records=dto.processed_records,
            failed_records=dto.failed_records,
            processing_run_id=dto.processing_run_id
        )
    
    @staticmethod
    def to_dto_list(entities: List[EventLog]) -> List[EventLogDTO]:
        """
        Convert list of EventLog entities to DTOs.
        
        Args:
            entities: List of EventLog domain entities
            
        Returns:
            List of EventLogDTO instances
        """
        return [EventLogMapper.to_dto(entity) for entity in entities]
    
    @staticmethod
    def to_entity_list(dtos: List[EventLogDTO]) -> List[EventLog]:
        """
        Convert list of EventLogDTOs to domain entities.
        
        Args:
            dtos: List of EventLogDTO instances
            
        Returns:
            List of EventLog domain entities
        """
        return [EventLogMapper.to_entity(dto) for dto in dtos]
    
    @staticmethod
    def to_summary_dto(entities: List[EventLog]) -> EventLogSummaryDTO:
        """
        Create summary DTO from list of EventLog entities.
        
        Args:
            entities: List of EventLog domain entities
            
        Returns:
            EventLogSummaryDTO instance
        """
        if not entities:
            return EventLogSummaryDTO(
                total_logs=0,
                pending_logs=0,
                processing_logs=0,
                completed_logs=0,
                failed_logs=0,
                skipped_logs=0,
                total_records=0,
                processed_records=0,
                failed_records=0,
                total_size_bytes=0
            )
        
        # Count by status
        status_counts = {
            'PENDING': 0,
            'PROCESSING': 0,
            'COMPLETED': 0,
            'FAILED': 0,
            'SKIPPED': 0,
            'PARTIALLY_PROCESSED': 0,
            'RETRYING': 0
        }
        
        total_records = 0
        processed_records = 0
        failed_records = 0
        total_size = 0
        processing_times = []
        logs_by_type = {}
        
        earliest_date = None
        latest_date = None
        
        for entity in entities:
            # Count by status
            status_counts[entity.processing_status.value] += 1
            
            # Sum records
            if entity.records_count:
                total_records += entity.records_count
            processed_records += entity.processed_records
            failed_records += entity.failed_records
            
            # Sum size
            total_size += entity.file_size
            
            # Track processing times
            duration = entity.get_processing_duration()
            if duration:
                processing_times.append(duration.total_seconds())
            
            # Count by type
            event_type = entity.event_type.value
            logs_by_type[event_type] = logs_by_type.get(event_type, 0) + 1
            
            # Track date range
            if earliest_date is None or entity.log_date < earliest_date:
                earliest_date = entity.log_date
            if latest_date is None or entity.log_date > latest_date:
                latest_date = entity.log_date
        
        # Calculate averages
        avg_processing_time = None
        if processing_times:
            avg_processing_time = sum(processing_times) / len(processing_times)
        
        success_rate = None
        if total_records > 0:
            success_rate = (processed_records / total_records) * 100
        
        return EventLogSummaryDTO(
            total_logs=len(entities),
            pending_logs=status_counts['PENDING'],
            processing_logs=status_counts['PROCESSING'] + status_counts['RETRYING'],
            completed_logs=status_counts['COMPLETED'],
            failed_logs=status_counts['FAILED'],
            skipped_logs=status_counts['SKIPPED'],
            total_records=total_records,
            processed_records=processed_records,
            failed_records=failed_records,
            total_size_bytes=total_size,
            average_processing_time_seconds=avg_processing_time,
            success_rate_percentage=success_rate,
            earliest_log_date=earliest_date,
            latest_log_date=latest_date,
            logs_by_type=logs_by_type
        )


class ApiCallMapper:
    """Mapper for ApiCall entity and DTOs."""
    
    @staticmethod
    def to_dto(entity: ApiCall) -> ApiCallDTO:
        """
        Convert ApiCall entity to DTO.
        
        Args:
            entity: ApiCall domain entity
            
        Returns:
            ApiCallDTO instance
        """
        return ApiCallDTO(
            request_id=entity.request_id,
            event_log_id=entity.event_log_id,
            endpoint=entity.endpoint,
            method=entity.method,
            timestamp=entity.timestamp,
            organization_id=entity.organization_id,
            user_id=entity.user_id,
            status_code=entity.status_code,
            response_time_ms=entity.response_time_ms,
            request_size=entity.request_size,
            response_size=entity.response_size,
            cpu_time_ms=entity.cpu_time_ms,
            db_time_ms=entity.db_time_ms,
            api_type=entity.api_type,
            api_version=entity.api_version,
            entity_name=entity.entity_name,
            operation=entity.operation,
            user_type=entity.user_type,
            client_ip=entity.client_ip,
            user_agent=entity.user_agent,
            rows_processed=entity.rows_processed,
            error_message=entity.error_message,
            error_code=entity.error_code,
            is_successful=entity.is_successful(),
            is_slow=entity.is_slow_request(),
            performance_category=entity.get_performance_category(),
            normalized_endpoint=entity.get_normalized_endpoint(),
            operation_type=entity.get_operation_type()
        )
    
    @staticmethod
    def to_entity(dto: ApiCallDTO) -> ApiCall:
        """
        Convert ApiCallDTO to domain entity.
        
        Args:
            dto: ApiCallDTO instance
            
        Returns:
            ApiCall domain entity
        """
        return ApiCall(
            request_id=dto.request_id,
            event_log_id=dto.event_log_id,
            endpoint=dto.endpoint,
            method=dto.method,
            timestamp=dto.timestamp,
            organization_id=dto.organization_id,
            user_id=dto.user_id,
            status_code=dto.status_code,
            response_time_ms=dto.response_time_ms,
            request_size=dto.request_size,
            response_size=dto.response_size,
            cpu_time_ms=dto.cpu_time_ms,
            db_time_ms=dto.db_time_ms,
            api_type=dto.api_type,
            api_version=dto.api_version,
            entity_name=dto.entity_name,
            operation=dto.operation,
            user_type=dto.user_type,
            client_ip=dto.client_ip,
            user_agent=dto.user_agent,
            rows_processed=dto.rows_processed,
            error_message=dto.error_message,
            error_code=dto.error_code
        )
    
    @staticmethod
    def to_dto_list(entities: List[ApiCall]) -> List[ApiCallDTO]:
        """
        Convert list of ApiCall entities to DTOs.
        
        Args:
            entities: List of ApiCall domain entities
            
        Returns:
            List of ApiCallDTO instances
        """
        return [ApiCallMapper.to_dto(entity) for entity in entities]
    
    @staticmethod
    def to_entity_list(dtos: List[ApiCallDTO]) -> List[ApiCall]:
        """
        Convert list of ApiCallDTOs to domain entities.
        
        Args:
            dtos: List of ApiCallDTO instances
            
        Returns:
            List of ApiCall domain entities
        """
        return [ApiCallMapper.to_entity(dto) for dto in dtos]
    
    @staticmethod
    def to_batch_dto(
        event_log_id: str,
        entities: List[ApiCall],
        processing_run_id: str,
        processed_at
    ) -> ApiCallBatchDTO:
        """
        Create batch DTO from list of ApiCall entities.
        
        Args:
            event_log_id: ID of the source event log
            entities: List of ApiCall domain entities
            processing_run_id: ID of the processing run
            processed_at: Timestamp of processing
            
        Returns:
            ApiCallBatchDTO instance
        """
        if not entities:
            return ApiCallBatchDTO(
                event_log_id=event_log_id,
                api_calls=[],
                batch_size=0,
                processing_run_id=processing_run_id,
                processed_at=processed_at,
                total_calls=0,
                successful_calls=0,
                failed_calls=0,
                slow_calls=0
            )
        
        # Convert entities to DTOs
        api_call_dtos = ApiCallMapper.to_dto_list(entities)
        
        # Calculate statistics
        successful_calls = sum(1 for e in entities if e.is_successful())
        failed_calls = sum(1 for e in entities if not e.is_successful())
        slow_calls = sum(1 for e in entities if e.is_slow_request())
        
        response_times = [e.response_time_ms for e in entities]
        avg_response_time = sum(response_times) / len(response_times) if response_times else None
        max_response_time = max(response_times) if response_times else None
        min_response_time = min(response_times) if response_times else None
        
        return ApiCallBatchDTO(
            event_log_id=event_log_id,
            api_calls=api_call_dtos,
            batch_size=len(api_call_dtos),
            processing_run_id=processing_run_id,
            processed_at=processed_at,
            total_calls=len(entities),
            successful_calls=successful_calls,
            failed_calls=failed_calls,
            slow_calls=slow_calls,
            avg_response_time_ms=avg_response_time,
            max_response_time_ms=max_response_time,
            min_response_time_ms=min_response_time
        )