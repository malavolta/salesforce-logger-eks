"""
PostgreSQL implementation of ApiCall repository.

This module provides the concrete implementation of IApiCallRepository
using PostgreSQL with asyncpg for high-performance async operations.
"""

import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
import statistics

from src.domain.repositories import IApiCallRepository
from src.domain.entities import ApiCall
from src.domain.exceptions import DomainException

from .base_repository import BasePostgresRepository
from .connection_manager import PostgresConnectionManager

logger = logging.getLogger(__name__)


class PostgresApiCallRepository(BasePostgresRepository[ApiCall], IApiCallRepository):
    """
    PostgreSQL implementation of ApiCall repository.
    
    Provides high-performance async operations for ApiCall entities
    optimized for bulk operations and analytics queries.
    """
    
    def __init__(self, connection_manager: PostgresConnectionManager):
        """
        Initialize the ApiCall repository.
        
        Args:
            connection_manager: PostgreSQL connection manager
        """
        super().__init__(connection_manager, 'api_calls')
    
    def _entity_to_record(self, api_call: ApiCall) -> Dict[str, Any]:
        """Convert ApiCall entity to database record."""
        return {
            'request_id': api_call.request_id,
            'event_log_id': api_call.event_log_id,
            'organization_id': api_call.organization_id,
            'user_id': api_call.user_id,
            'timestamp': api_call.timestamp,
            'endpoint': api_call.endpoint,
            'method': api_call.method,
            'status_code': api_call.status_code,
            'response_time_ms': api_call.response_time_ms,
            'request_size_bytes': api_call.request_size_bytes,
            'response_size_bytes': api_call.response_size_bytes,
            'client_ip': api_call.client_ip,
            'user_agent': api_call.user_agent,
            'error_message': api_call.error_message,
            'metadata': api_call.metadata
        }
    
    def _record_to_entity(self, record: Dict[str, Any]) -> ApiCall:
        """Convert database record to ApiCall entity."""
        return ApiCall(
            request_id=record['request_id'],
            event_log_id=record['event_log_id'],
            organization_id=record['organization_id'],
            user_id=record.get('user_id'),
            timestamp=record['timestamp'],
            endpoint=record['endpoint'],
            method=record['method'],
            status_code=record.get('status_code'),
            response_time_ms=record.get('response_time_ms'),
            request_size_bytes=record.get('request_size_bytes'),
            response_size_bytes=record.get('response_size_bytes'),
            client_ip=record.get('client_ip'),
            user_agent=record.get('user_agent'),
            error_message=record.get('error_message'),
            metadata=record.get('metadata', {}),
            created_at=record.get('created_at')
        )
    
    async def save(self, api_call: ApiCall) -> ApiCall:
        """Save an ApiCall entity."""
        record = self._entity_to_record(api_call)
        
        try:
            query = f"""
            INSERT INTO {self._table_ref} (
                request_id, event_log_id, organization_id, user_id,
                timestamp, endpoint, method, status_code,
                response_time_ms, request_size_bytes, response_size_bytes,
                client_ip, user_agent, error_message, metadata
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
            ON CONFLICT (request_id) DO UPDATE SET
                response_time_ms = EXCLUDED.response_time_ms,
                status_code = EXCLUDED.status_code,
                error_message = EXCLUDED.error_message,
                metadata = EXCLUDED.metadata
            RETURNING *
            """
            
            result = await self._conn_manager.fetchrow(
                query,
                record['request_id'],
                record['event_log_id'],
                record['organization_id'],
                record.get('user_id'),
                record['timestamp'],
                record['endpoint'],
                record['method'],
                record.get('status_code'),
                record.get('response_time_ms'),
                record.get('request_size_bytes'),
                record.get('response_size_bytes'),
                record.get('client_ip'),
                record.get('user_agent'),
                record.get('error_message'),
                record.get('metadata', {})
            )
            
            return self._record_to_entity(self._record_to_dict(result))
            
        except Exception as e:
            logger.error(f"Failed to save ApiCall {api_call.request_id}: {e}")
            raise DomainException(f"Failed to save ApiCall: {e}")
    
    async def batch_save(self, api_calls: List[ApiCall]) -> int:
        """Save multiple ApiCall entities in a batch."""
        if not api_calls:
            return 0
        
        records = [self._entity_to_record(call) for call in api_calls]
        
        try:
            # Use COPY for efficient bulk insert
            await self._conn_manager.copy_records_to_table(
                'api_calls',
                schema_name='salesforce_logs',
                records=records,
                columns=list(records[0].keys())
            )
            
            return len(api_calls)
            
        except Exception as e:
            logger.error(f"Failed to batch save ApiCalls: {e}")
            # Fallback to individual inserts
            saved_count = 0
            for api_call in api_calls:
                try:
                    await self.save(api_call)
                    saved_count += 1
                except Exception as save_error:
                    logger.error(f"Failed to save ApiCall {api_call.request_id}: {save_error}")
            
            return saved_count
    
    async def find_by_request_id(self, request_id: str) -> Optional[ApiCall]:
        """Find an ApiCall by its request ID."""
        query = f"SELECT * FROM {self._table_ref} WHERE request_id = $1"
        record = await self._conn_manager.fetchrow(query, request_id)
        
        if record:
            return self._record_to_entity(self._record_to_dict(record))
        return None
    
    async def find_by_event_log_id(
        self,
        event_log_id: str,
        limit: Optional[int] = None,
        offset: Optional[int] = None
    ) -> List[ApiCall]:
        """Find all ApiCalls from a specific EventLog."""
        query = f"""
        SELECT * FROM {self._table_ref}
        WHERE event_log_id = $1
        ORDER BY timestamp ASC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        if offset:
            query += f" OFFSET {offset}"
        
        records = await self._conn_manager.fetch(query, event_log_id)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_by_criteria(
        self,
        organization_id: Optional[str] = None,
        user_id: Optional[str] = None,
        endpoint: Optional[str] = None,
        method: Optional[str] = None,
        status_code: Optional[int] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        min_response_time_ms: Optional[int] = None,
        max_response_time_ms: Optional[int] = None,
        limit: Optional[int] = None,
        offset: Optional[int] = None,
        order_by: Optional[str] = None
    ) -> List[ApiCall]:
        """Find ApiCalls matching specified criteria."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if user_id:
            conditions.append(f"user_id = ${param_num}")
            params.append(user_id)
            param_num += 1
        
        if endpoint:
            if '*' in endpoint:
                conditions.append(f"endpoint LIKE ${param_num}")
                params.append(endpoint.replace('*', '%'))
            else:
                conditions.append(f"endpoint = ${param_num}")
                params.append(endpoint)
            param_num += 1
        
        if method:
            conditions.append(f"method = ${param_num}")
            params.append(method)
            param_num += 1
        
        if status_code is not None:
            conditions.append(f"status_code = ${param_num}")
            params.append(status_code)
            param_num += 1
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        if min_response_time_ms is not None:
            conditions.append(f"response_time_ms >= ${param_num}")
            params.append(min_response_time_ms)
            param_num += 1
        
        if max_response_time_ms is not None:
            conditions.append(f"response_time_ms <= ${param_num}")
            params.append(max_response_time_ms)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        # Handle ordering
        order_clause = ""
        if order_by:
            if order_by.startswith('-'):
                order_clause = f" ORDER BY {order_by[1:]} DESC"
            else:
                order_clause = f" ORDER BY {order_by} ASC"
        else:
            order_clause = " ORDER BY timestamp DESC"
        
        query = f"SELECT * FROM {self._table_ref} {where_clause} {order_clause}"
        
        if limit:
            query += f" LIMIT {limit}"
        if offset:
            query += f" OFFSET {offset}"
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_slow_requests(
        self,
        threshold_ms: int = 5000,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: Optional[int] = None
    ) -> List[ApiCall]:
        """Find slow API requests exceeding the threshold."""
        conditions = [f"response_time_ms > ${1}"]
        params = [threshold_ms]
        param_num = 2
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY response_time_ms DESC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def find_failed_requests(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        error_categories: Optional[List[str]] = None,
        limit: Optional[int] = None
    ) -> List[ApiCall]:
        """Find failed API requests."""
        conditions = ["(status_code >= 400 OR status_code IS NULL)"]
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        if error_categories:
            # Assuming error categories are stored in metadata
            conditions.append(f"metadata->>'error_category' = ANY(${param_num})")
            params.append(error_categories)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT * FROM {self._table_ref}
        {where_clause}
        ORDER BY timestamp DESC
        """
        
        if limit:
            query += f" LIMIT {limit}"
        
        records = await self._conn_manager.fetch(query, *params)
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def get_endpoint_statistics(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        group_by_method: bool = True
    ) -> List[Dict[str, Any]]:
        """Get statistics grouped by endpoint."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        group_by = "endpoint, method" if group_by_method else "endpoint"
        select_method = ", method" if group_by_method else ""
        
        query = f"""
        SELECT 
            endpoint{select_method},
            COUNT(*) as total_calls,
            COUNT(CASE WHEN status_code < 400 THEN 1 END) as successful_calls,
            COUNT(CASE WHEN status_code >= 400 THEN 1 END) as failed_calls,
            AVG(response_time_ms) as avg_response_time_ms,
            PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY response_time_ms) as p50_response_time_ms,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_ms) as p95_response_time_ms,
            PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY response_time_ms) as p99_response_time_ms,
            SUM(request_size_bytes) as total_request_bytes,
            SUM(response_size_bytes) as total_response_bytes
        FROM {self._table_ref}
        {where_clause}
        GROUP BY {group_by}
        ORDER BY total_calls DESC
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return self._records_to_dicts(records)
    
    async def get_user_statistics(
        self,
        organization_id: str,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        top_n: int = 100
    ) -> List[Dict[str, Any]]:
        """Get API usage statistics by user."""
        conditions = ["organization_id = $1", "user_id IS NOT NULL"]
        params = [organization_id]
        param_num = 2
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        query = f"""
        SELECT 
            user_id,
            COUNT(*) as total_calls,
            COUNT(DISTINCT endpoint) as unique_endpoints,
            AVG(response_time_ms) as avg_response_time_ms,
            CASE 
                WHEN COUNT(*) > 0 
                THEN COUNT(CASE WHEN status_code >= 400 THEN 1 END) * 100.0 / COUNT(*)
                ELSE 0 
            END as error_rate,
            SUM(request_size_bytes + COALESCE(response_size_bytes, 0)) as total_bytes_transferred
        FROM {self._table_ref}
        {where_clause}
        GROUP BY user_id
        ORDER BY total_calls DESC
        LIMIT {top_n}
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return self._records_to_dicts(records)
    
    async def get_time_series_metrics(
        self,
        organization_id: Optional[str] = None,
        date_from: datetime = None,
        date_to: datetime = None,
        interval: str = 'hour',
        metrics: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Get time-series metrics for API calls."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        # Map interval to PostgreSQL date_trunc
        interval_map = {
            'minute': 'minute',
            'hour': 'hour',
            'day': 'day',
            'week': 'week',
            'month': 'month'
        }
        pg_interval = interval_map.get(interval, 'hour')
        
        query = f"""
        SELECT 
            DATE_TRUNC('{pg_interval}', timestamp) as timestamp,
            COUNT(*) as total_calls,
            COUNT(CASE WHEN status_code < 400 THEN 1 END) as successful_calls,
            COUNT(CASE WHEN status_code >= 400 THEN 1 END) as failed_calls,
            AVG(response_time_ms) as avg_response_time_ms,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_ms) as p95_response_time_ms,
            SUM(request_size_bytes + COALESCE(response_size_bytes, 0)) as total_bytes
        FROM {self._table_ref}
        {where_clause}
        GROUP BY DATE_TRUNC('{pg_interval}', timestamp)
        ORDER BY timestamp ASC
        """
        
        records = await self._conn_manager.fetch(query, *params)
        return self._records_to_dicts(records)
    
    async def get_error_distribution(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> Dict[str, int]:
        """Get distribution of errors by status code."""
        conditions = []
        params = []
        param_num = 1
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""
        
        query = f"""
        SELECT status_code, COUNT(*) as count
        FROM {self._table_ref}
        {where_clause}
        GROUP BY status_code
        ORDER BY status_code
        """
        
        records = await self._conn_manager.fetch(query, *params)
        
        result = {}
        for record in records:
            if record['status_code']:
                result[str(record['status_code'])] = record['count']
        
        return result
    
    async def find_anomalies(
        self,
        organization_id: str,
        date_from: datetime,
        date_to: datetime,
        deviation_threshold: float = 3.0
    ) -> List[ApiCall]:
        """Find API calls with anomalous behavior."""
        # First, calculate statistics per endpoint
        stats_query = f"""
        WITH endpoint_stats AS (
            SELECT 
                endpoint,
                method,
                AVG(response_time_ms) as avg_time,
                STDDEV(response_time_ms) as stddev_time
            FROM {self._table_ref}
            WHERE organization_id = $1
            AND timestamp >= $2
            AND timestamp <= $3
            AND response_time_ms IS NOT NULL
            GROUP BY endpoint, method
            HAVING COUNT(*) > 10
        )
        SELECT a.*
        FROM {self._table_ref} a
        JOIN endpoint_stats s ON a.endpoint = s.endpoint AND a.method = s.method
        WHERE a.organization_id = $1
        AND a.timestamp >= $2
        AND a.timestamp <= $3
        AND a.response_time_ms > (s.avg_time + ($4 * s.stddev_time))
        ORDER BY a.response_time_ms DESC
        LIMIT 100
        """
        
        records = await self._conn_manager.fetch(
            stats_query,
            organization_id,
            date_from,
            date_to,
            deviation_threshold
        )
        
        return [self._record_to_entity(self._record_to_dict(r)) for r in records]
    
    async def count(
        self,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None
    ) -> int:
        """Count total number of ApiCalls."""
        conditions = {}
        
        if organization_id:
            conditions['organization_id'] = organization_id
        if date_from:
            conditions['timestamp'] = {'$gte': date_from}
        if date_to:
            if 'timestamp' in conditions:
                conditions['timestamp']['$lte'] = date_to
            else:
                conditions['timestamp'] = {'$lte': date_to}
        
        return await self._count_by_conditions(conditions)
    
    async def delete_by_event_log_id(self, event_log_id: str) -> int:
        """Delete all ApiCalls associated with an EventLog."""
        return await self._delete_by_conditions({'event_log_id': event_log_id})
    
    async def delete_expired(
        self,
        retention_days: int = 90
    ) -> int:
        """Delete expired ApiCalls based on retention policy."""
        cutoff_date = datetime.utcnow() - timedelta(days=retention_days)
        
        return await self._delete_by_conditions({
            'timestamp': {'$lt': cutoff_date}
        })
    
    async def get_performance_percentiles(
        self,
        endpoint: str,
        organization_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        percentiles: Optional[List[float]] = None
    ) -> Dict[float, float]:
        """Calculate response time percentiles for an endpoint."""
        if percentiles is None:
            percentiles = [50, 75, 90, 95, 99]
        
        conditions = ["endpoint = $1"]
        params = [endpoint]
        param_num = 2
        
        if organization_id:
            conditions.append(f"organization_id = ${param_num}")
            params.append(organization_id)
            param_num += 1
        
        if date_from:
            conditions.append(f"timestamp >= ${param_num}")
            params.append(date_from)
            param_num += 1
        
        if date_to:
            conditions.append(f"timestamp <= ${param_num}")
            params.append(date_to)
            param_num += 1
        
        where_clause = " WHERE " + " AND ".join(conditions)
        
        # Build percentile calculations
        percentile_calcs = []
        for p in percentiles:
            percentile_calcs.append(
                f"PERCENTILE_CONT({p/100.0}) WITHIN GROUP (ORDER BY response_time_ms) as p{int(p)}"
            )
        
        query = f"""
        SELECT {', '.join(percentile_calcs)}
        FROM {self._table_ref}
        {where_clause}
        AND response_time_ms IS NOT NULL
        """
        
        record = await self._conn_manager.fetchrow(query, *params)
        
        if not record:
            return {}
        
        result = {}
        for p in percentiles:
            value = record[f'p{int(p)}']
            if value is not None:
                result[p] = float(value)
        
        return result