import asyncio
import asyncpg
import structlog
import json
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import uuid
from dataclasses import dataclass

from src.models.api_call import ApiCall
from src.models.event_log import EventLogRaw, EventLogProcessingRun
from src.config.settings import settings

logger = structlog.get_logger()


@dataclass
class ProcessingResult:
    """Result of a data processing operation"""
    success: bool
    records_processed: int
    records_failed: int
    processing_run_id: str
    error_message: Optional[str] = None
    duration_seconds: Optional[float] = None


class DataProcessor:
    """Service for processing and storing API call data in PostgreSQL"""
    
    def __init__(self, pool: Optional[asyncpg.Pool] = None):
        self.pool = pool
        self.batch_size = settings.batch_size
        
    async def create_pool(self) -> asyncpg.Pool:
        """Create PostgreSQL connection pool if not provided"""
        if self.pool is None:
            dsn = f"postgresql://{settings.db_user}:{settings.db_password}@{settings.db_host}:{settings.db_port}/{settings.db_name}"
            self.pool = await asyncpg.create_pool(
                dsn,
                min_size=settings.db_pool_min,
                max_size=settings.db_pool_max,
                command_timeout=60
            )
        return self.pool
    
    async def ensure_database_schema(self):
        """Ensure database schema is up to date"""
        if not self.pool:
            await self.create_pool()
            
        try:
            # Read and execute migration
            migration_path = "/app/database/migrations/002_api_calls.sql"
            try:
                with open(migration_path, 'r') as f:
                    migration_sql = f.read()
            except FileNotFoundError:
                # Fallback to local path for development
                migration_path = "./database/migrations/002_api_calls.sql"
                with open(migration_path, 'r') as f:
                    migration_sql = f.read()
            
            async with self.pool.acquire() as conn:
                await conn.execute(migration_sql)
                logger.info("Database schema updated successfully")
                
        except Exception as e:
            logger.error("Failed to update database schema", error=str(e))
            raise

    async def start_processing_run(self, metadata: Optional[Dict] = None) -> str:
        """Start a new processing run and return the run ID"""
        if not self.pool:
            await self.create_pool()
            
        run_id = str(uuid.uuid4())
        
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO processing_runs (run_id, started_at, status, metadata)
                    VALUES ($1, $2, $3, $4)
                    """,
                    run_id,
                    datetime.utcnow(),
                    'running',
                    json.dumps(metadata) if metadata else '{}'
                )
            
            logger.info("Started processing run", run_id=run_id)
            return run_id
            
        except Exception as e:
            logger.error("Failed to start processing run", error=str(e))
            raise

    async def complete_processing_run(self, run_id: str, status: str, 
                                    logs_processed: int = 0, records_processed: int = 0,
                                    errors_count: int = 0, error_details: Optional[str] = None):
        """Complete a processing run with final statistics"""
        if not self.pool:
            await self.create_pool()
            
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE processing_runs 
                    SET completed_at = $1, status = $2, logs_processed = $3,
                        records_processed = $4, errors_count = $5, error_details = $6
                    WHERE run_id = $7
                    """,
                    datetime.utcnow(),
                    status,
                    logs_processed,
                    records_processed,
                    errors_count,
                    error_details,
                    run_id
                )
            
            logger.info(
                "Completed processing run",
                run_id=run_id,
                status=status,
                logs_processed=logs_processed,
                records_processed=records_processed,
                errors_count=errors_count
            )
            
        except Exception as e:
            logger.error("Failed to complete processing run", run_id=run_id, error=str(e))
            raise

    async def store_event_log_record(self, event_log: EventLogRaw, 
                                   processing_run_id: str) -> bool:
        """Store EventLogFile record for tracking"""
        if not self.pool:
            await self.create_pool()
            
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    INSERT INTO event_log_files (
                        event_log_id, event_type, log_date, log_file_url,
                        file_size, created_date, records_count, processed,
                        processing_timestamp, processing_run_id, processing_status
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                    ON CONFLICT (event_log_id) DO UPDATE SET
                        processed = EXCLUDED.processed,
                        processing_timestamp = EXCLUDED.processing_timestamp,
                        processing_run_id = EXCLUDED.processing_run_id,
                        processing_status = EXCLUDED.processing_status
                    """,
                    event_log.id,
                    event_log.event_type,
                    event_log.log_date,
                    event_log.log_file,
                    event_log.file_size,
                    event_log.created_date,
                    event_log.records_count,
                    True,
                    datetime.utcnow(),
                    processing_run_id,
                    'processing'
                )
            
            return True
            
        except Exception as e:
            logger.error(
                "Failed to store event log record",
                event_log_id=event_log.id,
                error=str(e)
            )
            return False

    async def bulk_insert_api_calls(self, api_calls: List[ApiCall], 
                                  processing_run_id: str) -> ProcessingResult:
        """
        Bulk insert API calls into database with proper error handling and deduplication
        """
        if not self.pool:
            await self.create_pool()
            
        start_time = datetime.utcnow()
        total_records = len(api_calls)
        successful_records = 0
        failed_records = 0
        
        logger.info(
            "Starting bulk insert of API calls",
            total_records=total_records,
            processing_run_id=processing_run_id
        )
        
        try:
            # Process in batches to avoid memory issues
            for i in range(0, total_records, self.batch_size):
                batch = api_calls[i:i + self.batch_size]
                batch_result = await self._insert_api_calls_batch(batch, processing_run_id)
                successful_records += batch_result[0]
                failed_records += batch_result[1]
                
                logger.debug(
                    "Processed batch",
                    batch_number=i // self.batch_size + 1,
                    batch_size=len(batch),
                    successful=batch_result[0],
                    failed=batch_result[1]
                )
            
            # Calculate duration
            duration = (datetime.utcnow() - start_time).total_seconds()
            
            logger.info(
                "Bulk insert completed",
                total_records=total_records,
                successful_records=successful_records,
                failed_records=failed_records,
                duration_seconds=duration,
                processing_run_id=processing_run_id
            )
            
            return ProcessingResult(
                success=(failed_records == 0),
                records_processed=successful_records,
                records_failed=failed_records,
                processing_run_id=processing_run_id,
                duration_seconds=duration
            )
            
        except Exception as e:
            duration = (datetime.utcnow() - start_time).total_seconds()
            logger.error(
                "Failed to bulk insert API calls",
                error=str(e),
                total_records=total_records,
                successful_records=successful_records,
                processing_run_id=processing_run_id
            )
            
            return ProcessingResult(
                success=False,
                records_processed=successful_records,
                records_failed=total_records - successful_records,
                processing_run_id=processing_run_id,
                error_message=str(e),
                duration_seconds=duration
            )

    async def _insert_api_calls_batch(self, api_calls: List[ApiCall], 
                                    processing_run_id: str) -> Tuple[int, int]:
        """Insert a batch of API calls and return (successful, failed) counts"""
        successful = 0
        failed = 0
        
        # Prepare data for bulk insert
        records = []
        for api_call in api_calls:
            # Set processing metadata
            api_call.processing_run_id = processing_run_id
            api_call.processed_at = datetime.utcnow()
            
            # Convert to record tuple
            record = (
                api_call.request_id,
                api_call.event_log_id,
                api_call.event_type,
                api_call.timestamp,
                api_call.timestamp_derived,
                api_call.run_time,
                api_call.cpu_time,
                api_call.db_total_time,
                api_call.db_cpu_time,
                api_call.uri,
                api_call.method,
                api_call.method_name,
                api_call.api_type,
                float(api_call.api_version) if api_call.api_version else None,
                api_call.media_type,
                api_call.status_code,
                api_call.request_status,
                api_call.request_size,
                api_call.response_size,
                api_call.organization_id,
                api_call.user_id,
                api_call.user_id_derived,
                api_call.user_type,
                api_call.session_key,
                api_call.login_key,
                api_call.entity_name,
                float(api_call.rows_processed) if api_call.rows_processed else None,
                float(api_call.number_fields) if api_call.number_fields else None,
                float(api_call.db_blocks) if api_call.db_blocks else None,
                api_call.client_name,
                api_call.client_ip,
                api_call.connected_app_id,
                api_call.user_agent,
                api_call.exception_message,
                api_call.processed_at,
                processing_run_id,
                api_call.uri_id_derived,
                api_call.query
            )
            records.append(record)
        
        try:
            async with self.pool.acquire() as conn:
                # Use ON CONFLICT to handle duplicates
                insert_sql = """
                    INSERT INTO api_calls (
                        request_id, event_log_id, event_type, timestamp, timestamp_derived,
                        run_time, cpu_time, db_total_time, db_cpu_time, uri, method,
                        method_name, api_type, api_version, media_type, status_code,
                        request_status, request_size, response_size, organization_id,
                        user_id, user_id_derived, user_type, session_key, login_key,
                        entity_name, rows_processed, number_fields, db_blocks,
                        client_name, client_ip, connected_app_id, user_agent,
                        exception_message, processed_at, processing_run_id,
                        uri_id_derived, query
                    ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14,
                             $15, $16, $17, $18, $19, $20, $21, $22, $23, $24, $25, $26,
                             $27, $28, $29, $30, $31, $32, $33, $34, $35, $36, $37, $38)
                    ON CONFLICT (request_id, event_log_id) DO NOTHING
                """
                
                # Execute batch insert
                await conn.executemany(insert_sql, records)
                successful = len(records)
                
        except Exception as e:
            logger.error("Failed to insert batch", error=str(e), batch_size=len(records))
            # Try individual inserts for this batch to identify problematic records
            for i, record in enumerate(records):
                try:
                    async with self.pool.acquire() as conn:
                        await conn.execute(insert_sql, *record)
                    successful += 1
                except Exception as individual_error:
                    failed += 1
                    logger.warning(
                        "Failed to insert individual record",
                        record_index=i,
                        request_id=record[0],
                        error=str(individual_error)
                    )
        
        return successful, failed

    async def update_event_log_status(self, event_log_id: str, status: str,
                                    records_parsed: int = 0, parsing_errors: int = 0):
        """Update the processing status of an event log file"""
        if not self.pool:
            await self.create_pool()
            
        try:
            async with self.pool.acquire() as conn:
                await conn.execute(
                    """
                    UPDATE event_log_files 
                    SET processing_status = $1, records_count = $2, parsing_errors = $3
                    WHERE event_log_id = $4
                    """,
                    status,
                    records_parsed,
                    parsing_errors,
                    event_log_id
                )
                
        except Exception as e:
            logger.error(
                "Failed to update event log status",
                event_log_id=event_log_id,
                error=str(e)
            )

    async def get_unprocessed_event_logs(self, limit: int = 100) -> List[Dict[str, Any]]:
        """Get list of unprocessed event log files"""
        if not self.pool:
            await self.create_pool()
            
        try:
            async with self.pool.acquire() as conn:
                rows = await conn.fetch(
                    """
                    SELECT event_log_id, event_type, log_date, log_file_url, file_size
                    FROM event_log_files
                    WHERE processed = FALSE OR processing_status = 'failed'
                    ORDER BY log_date DESC
                    LIMIT $1
                    """,
                    limit
                )
                
                return [dict(row) for row in rows]
                
        except Exception as e:
            logger.error("Failed to get unprocessed event logs", error=str(e))
            return []

    async def get_api_call_stats(self, hours_back: int = 24, 
                               organization_id: Optional[str] = None) -> Dict[str, Any]:
        """Get API call statistics for the specified time period"""
        if not self.pool:
            await self.create_pool()
            
        try:
            async with self.pool.acquire() as conn:
                # Use the database function we created
                row = await conn.fetchrow(
                    "SELECT * FROM get_api_stats($1, $2, $3)",
                    datetime.utcnow() - timedelta(hours=hours_back),
                    datetime.utcnow(),
                    organization_id
                )
                
                if row:
                    return dict(row)
                else:
                    return {
                        'total_calls': 0,
                        'successful_calls': 0,
                        'failed_calls': 0,
                        'unique_endpoints': 0,
                        'unique_users': 0,
                        'avg_response_time_ms': 0,
                        'p95_response_time_ms': 0,
                        'top_endpoints': []
                    }
                    
        except Exception as e:
            logger.error("Failed to get API call stats", error=str(e))
            return {}

    async def refresh_metrics_view(self):
        """Refresh the materialized view for metrics"""
        if not self.pool:
            await self.create_pool()
            
        try:
            async with self.pool.acquire() as conn:
                await conn.execute("SELECT refresh_api_metrics_hourly()")
                logger.info("Refreshed API metrics materialized view")
                
        except Exception as e:
            logger.error("Failed to refresh metrics view", error=str(e))

    async def cleanup_old_data(self, days_to_keep: int = 90):
        """Clean up old data to manage storage"""
        if not self.pool:
            await self.create_pool()
            
        try:
            cutoff_date = datetime.utcnow() - timedelta(days=days_to_keep)
            
            async with self.pool.acquire() as conn:
                # Clean up old API calls
                deleted_calls = await conn.fetchval(
                    "DELETE FROM api_calls WHERE timestamp < $1",
                    cutoff_date
                )
                
                # Clean up old processing runs
                deleted_runs = await conn.fetchval(
                    "DELETE FROM processing_runs WHERE started_at < $1",
                    cutoff_date
                )
                
                logger.info(
                    "Cleaned up old data",
                    deleted_api_calls=deleted_calls,
                    deleted_processing_runs=deleted_runs,
                    cutoff_date=cutoff_date
                )
                
        except Exception as e:
            logger.error("Failed to cleanup old data", error=str(e))

    async def close(self):
        """Close the database connection pool"""
        if self.pool:
            await self.pool.close()
            logger.info("Database connection pool closed")