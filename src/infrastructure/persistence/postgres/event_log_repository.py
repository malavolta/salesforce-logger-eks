"""
PostgreSQL implementation of EventLog repository.

This module provides the concrete implementation of IEventLogRepository
using PostgreSQL with asyncpg for high-performance async operations.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from src.domain.repositories import IEventLogRepository
from src.domain.entities import EventLog
from src.domain.value_objects import EventType, ProcessingStatus
from src.domain.exceptions import DomainException, ConcurrencyConflictError

from .base_repository import BasePostgresRepository
from .connection_manager import PostgresConnectionManager

logger = logging.getLogger(__name__)


class PostgresEventLogRepository(BasePostgresRepository[EventLog], IEventLogRepository):
    """
    PostgreSQL implementation of EventLog repository.
    
    Provides high-performance async operations for EventLog entities
    with support for distributed locking and optimistic concurrency control.
    """
    
    def __init__(self, connection_manager: PostgresConnectionManager):
        """
        Initialize the EventLog repository.
        
        Args:
            connection_manager: PostgreSQL connection manager
        """
        super().__init__(connection_manager, 'event_logs')
    
    def _entity_to_record(self, event_log: EventLog) -> Dict[str, Any]:
        """Convert EventLog entity to database record."""
        return {
            'event_log_id': event_log.id,
            'organization_id': event_log.organization_id,
            'event_type': event_log.event_type.value,
            'log_date': event_log.log_date,
            'log_file_url': event_log.log_file_url,
            'file_size_bytes': event_log.file_size_bytes,
            'record_count': event_log.record_count,
            'processing_status': event_log.processing_status.value,
            'processing_started_at': event_log.processing_started_at,
            'processing_completed_at': event_log.processing_completed_at,
            'error_message': event_log.error_message,
            'retry_count': event_log.retry_count,
            'version': event_log.version,
            'metadata': event_log.metadata
        }
    
    def _record_to_entity(self, record: Dict[str, Any]) -> EventLog:
        """Convert database record to EventLog entity."""
        return EventLog(
            id=record['event_log_id'],
            organization_id=record['organization_id'],
            event_type=EventType(record['event_type']),
            log_date=record['log_date'],
            log_file_url=record.get('log_file_url'),
            file_size_bytes=record.get('file_size_bytes'),
            record_count=record.get('record_count'),
            processing_status=ProcessingStatus(record['processing_status']),
            processing_started_at=record.get('processing_started_at'),
            processing_completed_at=record.get('processing_completed_at'),
            error_message=record.get('error_message'),
            retry_count=record.get('retry_count', 0),
            version=record.get('version', 1),
            created_at=record['created_at'],
            updated_at=record['updated_at'],
            metadata=record.get('metadata', {})
        )
    
    async def save(self, event_log: EventLog) -> EventLog:
        """Save an EventLog entity."""
        record = self._entity_to_record(event_log)
        
        try:
            # Check if this is an update (has version > 1)
            if event_log.version > 1:
                # Update with optimistic locking
                updated_record = await self._update_with_version_check(
                    event_log.id,
                    record,
                    event_log.version - 1
                )
                
                if not updated_record:
                    raise ConcurrencyConflictError(
                        f"Version conflict for EventLog {event_log.id}"
                    )
                
                return self._record_to_entity(self._record_to_dict(updated_record))
            else:
                # Insert new record
                query = f"""
                INSERT INTO {self._table_ref} (
                    event_log_id, organization_id, event_type, log_date,
                    log_file_url, file_size_bytes, record_count,
                    processing_status, processing_started_at, processing_completed_at,
                    error_message, retry_count, version, metadata
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
                ON CONFLICT (event_log_id) DO UPDATE SET
                    log_file_url = EXCLUDED.log_file_url,
                    file_size_bytes = EXCLUDED.file_size_bytes,
                    record_count = EXCLUDED.record_count,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING *
                """
                
                result = await self._conn_manager.fetchrow(
                    query,
                    record['event_log_id'],
                    record['organization_id'],
                    record['event_type'],
                    record['log_date'],
                    record.get('log_file_url'),
                    record.get('file_size_bytes'),
                    record.get('record_count'),
                    record['processing_status'],
                    record.get('processing_started_at'),
                    record.get('processing_completed_at'),
                    record.get('error_message'),
                    record.get('retry_count', 0),
                    record.get('version', 1),
                    record.get('metadata', {})
                )
                
                return self._record_to_entity(self._record_to_dict(result))
                
        except ConcurrencyConflictError:
            raise
        except Exception as e:
            logger.error(f"Failed to save EventLog {event_log.id}: {e}")
            raise DomainException(f"Failed to save EventLog: {e}")
    
    async def find_by_id(self, event_log_id: str) -> Optional[EventLog]:
        """Find an EventLog by its ID."""
        query = f"SELECT * FROM {self._table_ref} WHERE event_log_id = $1"
        record = await self._conn_manager.fetchrow(query, event_log_id)
        
        if record:
            return self._record_to_entity(self._record_to_dict(record))
        return None
    
    async def find_by_status(
        self,
        status: ProcessingStatus,
        limit: Optional[int] = None
    ) -> List[EventLog]:
        """Find EventLogs by processing status."""
        query = f"""
        SELECT * FROM {self._table_ref}
        WHERE processing_status = $1
        ORDER BY created_at DESC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        records = await self._conn_manager.fetch(query, status.value)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_pending_for_processing(
        self,
        event_types: Optional[List[EventType]] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: Optional[int] = None
    ) -> List[EventLog]:
        """Find EventLogs that are pending processing."""
        conditions = ["processing_status IN ('pending', 'retry')"]
        params = []
        param_num = 1
        
        if event_types:
            event_type_values = [et.value for et in event_types]
            placeholders = ', '.join(f"${i}" for i in range(param_num, param_num + len(event_type_values)))
            conditions.append(f"event_type IN ({placeholders})")
            params.extend(event_type_values)
            param_num += len(event_type_values)
        
        if date_from:
            conditions.append(f"log_date >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"log_date <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        # Exclude locked logs
        conditions.append("(locked_until IS NULL OR locked_until < CURRENT_TIMESTAMP)")
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY 
            CASE WHEN processing_status = 'retry' THEN retry_count ELSE 0 END ASC,
            log_date ASC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_by_organization_and_date_range(
        self,
        organization_id: str,
        date_from: datetime,
        date_to: datetime,
        event_types: Optional[List[EventType]] = None
    ) -> List[EventLog]:
        """Find EventLogs for an organization within a date range."""
        conditions = [
            "organization_id = $1",
            "log_date >= $2",
            "log_date <= $3"
        ]
        params = [organization_id, date_from, date_to]
        
        if event_types:
            event_type_values = [et.value for et in event_types]
            placeholders = ', '.join(f"${i}" for i in range(4, 4 + len(event_type_values)))
            conditions.append(f"event_type IN ({placeholders})")
            params.extend(event_type_values)
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY log_date DESC
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_failed_for_retry(
        self,
        max_attempts: int = 3,
        limit: Optional[int] = None
    ) -> List[EventLog]:
        """Find failed EventLogs eligible for retry."""
        query = f"""
        SELECT * FROM {self._table_ref}
        WHERE processing_status = 'failed'
        AND retry_count < $1
        AND (locked_until IS NULL OR locked_until < CURRENT_TIMESTAMP)
        ORDER BY retry_count ASC, log_date ASC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        records = await self._conn_manager.fetch(query, max_attempts)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def exists(
        self,
        organization_id: str,
        event_type: EventType,
        log_date: datetime
    ) -> bool:
        """Check if an EventLog exists for the given criteria."""
        return await self._exists_by_conditions({
            'organization_id': organization_id,
            'event_type': event_type.value,
            'log_date': log_date
        })
    
    async def count_by_status(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[ProcessingStatus, int]:
        """Count EventLogs grouped by processing status."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"log_date >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"log_date <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        query = f"""
        SELECT processing_status, COUNT(*) as count
        FROM {self._table_ref}
        {where_clause}
        GROUP BY processing_status
        """
        
        records = await self._conn_manager.fetch(query, *params)
        
        result = {}
        for record in records:
            status = ProcessingStatus(record['processing_status'])
            result[status] = record['count']
        
        return result
    
    async def get_processing_statistics(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """Get processing statistics for EventLogs."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"log_date >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"log_date <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        query = f"""
        SELECT 
            COUNT(*) as total_logs,
            COUNT(CASE WHEN processing_status = 'completed' THEN 1 END) as processed_logs,
            COUNT(CASE WHEN processing_status = 'failed' THEN 1 END) as failed_logs,
            SUM(record_count) as total_records,
            SUM(file_size_bytes) as total_bytes,
            AVG(EXTRACT(EPOCH FROM (processing_completed_at - processing_started_at))) as avg_processing_time,
            CASE 
                WHEN COUNT(*) > 0 
                THEN COUNT(CASE WHEN processing_status = 'completed' THEN 1 END) * 100.0 / COUNT(*)
                ELSE 0 
            END as success_rate
        FROM {self._table_ref}
        {where_clause}
        """
        
        record = await self._conn_manager.fetchrow(query, *params)
        
        return {
            'total_logs': record['total_logs'] or 0,
            'processed_logs': record['processed_logs'] or 0,
            'failed_logs': record['failed_logs'] or 0,
            'total_records': record['total_records'] or 0,
            'total_bytes': record['total_bytes'] or 0,
            'avg_processing_time': float(record['avg_processing_time'] or 0),
            'success_rate': float(record['success_rate'] or 0)
        }
    
    async def delete_expired(
        self,
        retention_days: Optional[int] = None
    ) -> int:
        """Delete expired EventLogs based on retention policy."""
        if retention_days is None:
            retention_days = 90  # Default retention
        
        cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
        
        return await self._delete_by_conditions({
            'log_date': {'$lt': cutoff_date},
            'processing_status': 'completed'
        })
    
    async def lock_for_processing(
        self,
        event_log_id: str,
        processing_run_id: str,
        timeout_seconds: int = 300
    ) -> bool:
        """Acquire a lock for processing an EventLog."""
        lock_until = datetime.utcnow() + timedelta(seconds=timeout_seconds)
        
        query = f"""
        UPDATE {self._table_ref}
        SET locked_by = $1, locked_until = $2
        WHERE event_log_id = $3
        AND (locked_until IS NULL OR locked_until < CURRENT_TIMESTAMP)
        RETURNING event_log_id
        """
        
        result = await self._conn_manager.fetchrow(
            query,
            processing_run_id,
            lock_until,
            event_log_id
        )
        
        return result is not None
    
    async def release_lock(
        self,
        event_log_id: str,
        processing_run_id: str
    ) -> bool:
        """Release a processing lock on an EventLog."""
        query = f"""
        UPDATE {self._table_ref}
        SET locked_by = NULL, locked_until = NULL
        WHERE event_log_id = $1 AND locked_by = $2
        RETURNING event_log_id
        """
        
        result = await self._conn_manager.fetchrow(
            query,
            event_log_id,
            processing_run_id
        )
        
        return result is not None
    
    async def batch_save(self, event_logs: List[EventLog]) -> List[EventLog]:
        """Save multiple EventLog entities in a batch."""
        if not event_logs:
            return []
        
        records = [self._entity_to_record(log) for log in event_logs]
        
        try:
            # Use COPY for efficient bulk insert
            await self._conn_manager.copy_records_to_table(
                'event_logs',
                schema_name='salesforce_logs',
                records=records,
                columns=list(records[0].keys())
            )
            
            # Fetch the saved records
            event_log_ids = [log.id for log in event_logs]
            placeholders = ', '.join(f"${i}" for i in range(1, len(event_log_ids) + 1))
            
            query = f"""
            SELECT * FROM {self._table_ref}
            WHERE event_log_id IN ({placeholders})
            """
            
            saved_records = await self._conn_manager.fetch(query, *event_log_ids)
            return [self._record_to_entity(self._record_to_dict(r)) for r in saved_records]
            
        except Exception as e:
            logger.error(f"Failed to batch save EventLogs: {e}")
            raise DomainException(f"Failed to batch save EventLogs: {e}")
    
    async def find_stale_processing(
        self,
        timeout_hours: int = 2
    ) -> List[EventLog]:
        """Find EventLogs stuck in processing state."""
        cutoff_time = datetime.utcnow() - timedelta(hours=timeout_hours)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        WHERE processing_status = 'processing'
        AND processing_started_at < $1
        ORDER BY processing_started_at ASC
        """
        
        records = await self._conn_manager.fetch(query, cutoff_time)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]