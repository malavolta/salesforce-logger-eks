"""
PostgreSQL implementation of ProcessingRun repository.

This module provides the concrete implementation of IProcessingRunRepository
using PostgreSQL with asyncpg for high-performance async operations.
"""

import logging
import json
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any

from src.domain.repositories import IProcessingRunRepository
from src.domain.entities import ProcessingRun, RunStatus
from src.domain.exceptions import DomainException, ConcurrencyConflictError

from .base_repository import BasePostgresRepository
from .connection_manager import PostgresConnectionManager

logger = logging.getLogger(__name__)


class PostgresProcessingRunRepository(BasePostgresRepository[ProcessingRun], IProcessingRunRepository):
    """
    PostgreSQL implementation of ProcessingRun repository.
    
    Provides high-performance async operations for ProcessingRun entities
    with support for distributed locking and checkpoint management.
    """
    
    def __init__(self, connection_manager: PostgresConnectionManager):
        """
        Initialize the ProcessingRun repository.
        
        Args:
            connection_manager: PostgreSQL connection manager
        """
        super().__init__(connection_manager, 'processing_runs')
    
    def _entity_to_record(self, processing_run: ProcessingRun) -> Dict[str, Any]:
        """Convert ProcessingRun entity to database record."""
        return {
            'run_id': processing_run.id,
            'organization_id': processing_run.organization_id,
            'status': processing_run.status.value,
            'started_at': processing_run.started_at,
            'completed_at': processing_run.completed_at,
            'event_types': processing_run.event_types,
            'total_logs_processed': processing_run.total_logs_processed,
            'total_records_processed': processing_run.total_records_processed,
            'failed_logs': processing_run.failed_logs,
            'error_message': processing_run.error_message,
            'duration_seconds': processing_run.duration_seconds,
            'throughput_records_per_second': processing_run.throughput_records_per_second,
            'version': processing_run.version,
            'metadata': processing_run.metadata
        }
    
    def _record_to_entity(self, record: Dict[str, Any]) -> ProcessingRun:
        """Convert database record to ProcessingRun entity."""
        return ProcessingRun(
            id=record['run_id'],
            organization_id=record['organization_id'],
            status=RunStatus(record['status']),
            started_at=record['started_at'],
            completed_at=record.get('completed_at'),
            event_types=record.get('event_types', []),
            total_logs_processed=record.get('total_logs_processed', 0),
            total_records_processed=record.get('total_records_processed', 0),
            failed_logs=record.get('failed_logs', 0),
            error_message=record.get('error_message'),
            duration_seconds=float(record['duration_seconds']) if record.get('duration_seconds') else None,
            throughput_records_per_second=float(record['throughput_records_per_second']) if record.get('throughput_records_per_second') else None,
            version=record.get('version', 1),
            created_at=record['created_at'],
            updated_at=record['updated_at'],
            metadata=record.get('metadata', {})
        )
    
    async def save(self, processing_run: ProcessingRun) -> ProcessingRun:
        """Save a ProcessingRun entity."""
        record = self._entity_to_record(processing_run)
        
        try:
            # Check if this is an update (has version > 1)
            if processing_run.version > 1:
                # Update with optimistic locking
                updated_record = await self._update_with_version_check(
                    processing_run.id,
                    record,
                    processing_run.version - 1
                )
                
                if not updated_record:
                    raise ConcurrencyConflictError(
                        f"Version conflict for ProcessingRun {processing_run.id}"
                    )
                
                return self._record_to_entity(self._record_to_dict(updated_record))
            else:
                # Insert new record
                query = f"""
                INSERT INTO {self._table_ref} (
                    run_id, organization_id, status, started_at, completed_at,
                    event_types, total_logs_processed, total_records_processed,
                    failed_logs, error_message, duration_seconds,
                    throughput_records_per_second, version, metadata
                ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
                ON CONFLICT (run_id) DO UPDATE SET
                    status = EXCLUDED.status,
                    completed_at = EXCLUDED.completed_at,
                    total_logs_processed = EXCLUDED.total_logs_processed,
                    total_records_processed = EXCLUDED.total_records_processed,
                    failed_logs = EXCLUDED.failed_logs,
                    error_message = EXCLUDED.error_message,
                    duration_seconds = EXCLUDED.duration_seconds,
                    throughput_records_per_second = EXCLUDED.throughput_records_per_second,
                    updated_at = CURRENT_TIMESTAMP
                RETURNING *
                """
                
                result = await self._conn_manager.fetchrow(
                    query,
                    record['run_id'],
                    record['organization_id'],
                    record['status'],
                    record['started_at'],
                    record.get('completed_at'),
                    record.get('event_types', []),
                    record.get('total_logs_processed', 0),
                    record.get('total_records_processed', 0),
                    record.get('failed_logs', 0),
                    record.get('error_message'),
                    record.get('duration_seconds'),
                    record.get('throughput_records_per_second'),
                    record.get('version', 1),
                    record.get('metadata', {})
                )
                
                return self._record_to_entity(self._record_to_dict(result))
                
        except ConcurrencyConflictError:
            raise
        except Exception as e:
            logger.error(f"Failed to save ProcessingRun {processing_run.id}: {e}")
            raise DomainException(f"Failed to save ProcessingRun: {e}")
    
    async def find_by_id(self, run_id: str) -> Optional[ProcessingRun]:
        """Find a ProcessingRun by its ID."""
        query = f"SELECT * FROM {self._table_ref} WHERE run_id = $1"
        record = await self._conn_manager.fetchrow(query, run_id)
        
        if record:
            return self._record_to_entity(self._record_to_dict(record))
        return None
    
    async def find_active_runs(
        self,
        organization_id: Optional[str] = None
    ) -> List[ProcessingRun]:
        """Find all active (running or initializing) ProcessingRuns."""
        conditions = ["status IN ('initializing', 'running')"]
        params = []
        
        if organization_id:
            conditions.append("organization_id = $1")
            params.append(organization_id)
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY started_at DESC
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_by_status(
        self,
        status: RunStatus,
        organization_id: Optional[str] = None,
        limit: Optional[int] = None
    ) -> List[ProcessingRun]:
        """Find ProcessingRuns by status."""
        conditions = ["status = $1"]
        params = [status.value]
        param_num = 2
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY started_at DESC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_recent_runs(
        self,
        organization_id: Optional[str] = None,
        limit: int = 10,
        include_active: bool = True
    ) -> List[ProcessingRun]:
        """Find recent ProcessingRuns."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if not include_active:
            conditions.append(f"status NOT IN ('initializing', 'running')")
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY started_at DESC
        LIMIT {limit}
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_by_date_range(
        self,
        date_from: datetime,
        date_to: datetime,
        organization_id: Optional[str] = None,
        status: Optional[RunStatus] = None
    ) -> List[ProcessingRun]:
        """Find ProcessingRuns within a date range."""
        conditions = [
            "started_at >= $1",
            "started_at <= $2"
        ]
        params = [date_from, date_to]
        param_num = 3
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if status:
            conditions.append(f"status = ${param_num}")
            params.append(status.value)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY started_at DESC
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_stale_runs(
        self,
        timeout_hours: int = 2
    ) -> List[ProcessingRun]:
        """Find ProcessingRuns that appear to be stale/stuck."""
        cutoff_time = datetime.utcnow() - timedelta(hours=timeout_hours)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        WHERE status IN ('initializing', 'running')
        AND started_at < $1
        AND (updated_at < $1 OR updated_at IS NULL)
        ORDER BY started_at ASC
        """
        
        records = await self._conn_manager.fetch(query, cutoff_time)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def get_run_statistics(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """Get aggregate statistics for ProcessingRuns."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"started_at >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"started_at <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        query = f"""
        SELECT 
            COUNT(*) as total_runs,
            COUNT(CASE WHEN status = 'completed' THEN 1 END) as successful_runs,
            COUNT(CASE WHEN status = 'failed' THEN 1 END) as failed_runs,
            COUNT(CASE WHEN status = 'partial' THEN 1 END) as partial_runs,
            COUNT(CASE WHEN status = 'cancelled' THEN 1 END) as cancelled_runs,
            AVG(duration_seconds) as avg_duration_seconds,
            AVG(total_logs_processed) as avg_logs_processed,
            AVG(total_records_processed) as avg_records_processed,
            SUM(total_records_processed) as total_records_processed,
            AVG(CASE 
                WHEN total_logs_processed > 0 
                THEN (total_logs_processed - failed_logs) * 100.0 / total_logs_processed
                ELSE 0 
            END) as avg_success_rate,
            AVG(throughput_records_per_second) as avg_throughput_records_per_second
        FROM {self._table_ref}
        {where_clause}
        """
        
        record = await self._conn_manager.fetchrow(query, *params)
        
        return {
            'total_runs': record['total_runs'] or 0,
            'successful_runs': record['successful_runs'] or 0,
            'failed_runs': record['failed_runs'] or 0,
            'partial_runs': record['partial_runs'] or 0,
            'cancelled_runs': record['cancelled_runs'] or 0,
            'avg_duration_seconds': float(record['avg_duration_seconds'] or 0),
            'avg_logs_processed': float(record['avg_logs_processed'] or 0),
            'avg_records_processed': float(record['avg_records_processed'] or 0),
            'total_records_processed': record['total_records_processed'] or 0,
            'avg_success_rate': float(record['avg_success_rate'] or 0),
            'avg_throughput_records_per_second': float(record['avg_throughput_records_per_second'] or 0)
        }
    
    async def get_performance_trends(
        self,
        organization_id: Optional[str] = None,
        date_from: datetime = None,
        date_to: datetime = None,
        interval: str = 'day'
    ) -> List[Dict[str, Any]]:
        """Get performance trends over time."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"started_at >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"started_at <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        # Map interval to PostgreSQL date_trunc
        interval_map = {
            'hour': 'hour',
            'day': 'day',
            'week': 'week',
            'month': 'month'
        }
        pg_interval = interval_map.get(interval, 'day')
        
        query = f"""
        SELECT 
            DATE_TRUNC('{pg_interval}', started_at) as timestamp,
            COUNT(*) as runs_count,
            AVG(duration_seconds) as avg_duration_seconds,
            SUM(total_logs_processed) as total_logs_processed,
            SUM(total_records_processed) as total_records_processed,
            AVG(CASE 
                WHEN total_logs_processed > 0 
                THEN (total_logs_processed - failed_logs) * 100.0 / total_logs_processed
                ELSE 0 
            END) as avg_success_rate,
            AVG(throughput_records_per_second) as avg_throughput
        FROM {self._table_ref}
        {where_clause}
        GROUP BY DATE_TRUNC('{pg_interval}', started_at)
        ORDER BY timestamp ASC
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return self._records_to_dicts(records)
    
    async def exists_concurrent_run(
        self,
        organization_id: str,
        event_types: List[str],
        exclude_run_id: Optional[str] = None
    ) -> bool:
        """Check if a concurrent run exists for the same scope."""
        conditions = [
            "organization_id = $1",
            "status IN ('initializing', 'running')",
            "event_types && $2"  # Array overlap operator
        ]
        params = [organization_id, event_types]
        
        if exclude_run_id:
            conditions.append("run_id != $3")
            params.append(exclude_run_id)
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"SELECT EXISTS(SELECT 1 FROM {self._table_ref} {where_clause})"
        
        return await self._conn_manager.fetchval(query, *params)
    
    async def acquire_run_lock(
        self,
        organization_id: str,
        lock_key: str,
        run_id: str,
        timeout_seconds: int = 300
    ) -> bool:
        """Acquire a distributed lock for processing."""
        full_lock_key = f"run:{organization_id}:{lock_key}"
        return await self._acquire_lock(full_lock_key, run_id, timeout_seconds)
    
    async def release_run_lock(
        self,
        organization_id: str,
        lock_key: str,
        run_id: str
    ) -> bool:
        """Release a distributed lock."""
        full_lock_key = f"run:{organization_id}:{lock_key}"
        return await self._release_lock(full_lock_key, run_id)
    
    async def save_checkpoint(
        self,
        run_id: str,
        checkpoint_data: Dict[str, Any]
    ) -> bool:
        """Save checkpoint data for a run."""
        try:
            query = f"""
            UPDATE {self._table_ref}
            SET checkpoint_data = $1, updated_at = CURRENT_TIMESTAMP
            WHERE run_id = $2
            RETURNING run_id
            """
            
            result = await self._conn_manager.fetchrow(
                query,
                json.dumps(checkpoint_data),
                run_id
            )
            
            return result is not None
            
        except Exception as e:
            logger.error(f"Failed to save checkpoint for run {run_id}: {e}")
            return False
    
    async def load_checkpoint(
        self,
        run_id: str
    ) -> Optional[Dict[str, Any]]:
        """Load checkpoint data for a run."""
        query = f"SELECT checkpoint_data FROM {self._table_ref} WHERE run_id = $1"
        record = await self._conn_manager.fetchrow(query, run_id)
        
        if record and record['checkpoint_data']:
            return json.loads(record['checkpoint_data'])
        return None
    
    async def cleanup_old_runs(
        self,
        retention_days: int = 30
    ) -> int:
        """Clean up old completed ProcessingRuns."""
        cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
        
        return await self._delete_by_conditions({
            'completed_at': {'$lt': cutoff_date},
            'status': ['completed', 'failed', 'cancelled']
        })
    
    async def get_resource_usage(
        self,
        run_id: str
    ) -> Optional[Dict[str, Any]]:
        """Get resource usage metrics for a run."""
        query = f"""
        SELECT 
            metadata->>'cpu_seconds' as cpu_seconds,
            metadata->>'memory_mb_peak' as memory_mb_peak,
            metadata->>'io_read_bytes' as io_read_bytes,
            metadata->>'io_write_bytes' as io_write_bytes,
            metadata->>'network_bytes' as network_bytes
        FROM {self._table_ref}
        WHERE run_id = $1
        """
        
        record = await self._conn_manager.fetchrow(query, run_id)
        
        if not record:
            return None
        
        return {
            'cpu_seconds': float(record['cpu_seconds']) if record['cpu_seconds'] else None,
            'memory_mb_peak': float(record['memory_mb_peak']) if record['memory_mb_peak'] else None,
            'io_read_bytes': int(record['io_read_bytes']) if record['io_read_bytes'] else None,
            'io_write_bytes': int(record['io_write_bytes']) if record['io_write_bytes'] else None,
            'network_bytes': int(record['network_bytes']) if record['network_bytes'] else None
        }