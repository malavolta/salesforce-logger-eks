import asyncio
import asyncpg
import structlog
import json
import os
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime, timedelta
import uuid
from dataclasses import dataclass
from pathlib import Path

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
        """Create optimized PostgreSQL connection pool"""
        if self.pool is None:
            dsn = f"postgresql://{settings.db_user}:{settings.db_password}@{settings.db_host}:{settings.db_port}/{settings.db_name}"
            
            # Optimized pool configuration for high-throughput workloads
            self.pool = await asyncpg.create_pool(
                dsn,
                min_size=max(5, settings.db_pool_min),  # Minimum 5 connections for data processing
                max_size=min(100, settings.db_pool_max * 3),  # Increase max pool size significantly
                command_timeout=300,  # 5-minute timeout for complex operations
                server_settings={
                    'application_name': 'salesforce_data_processor',
                    'tcp_keepalives_idle': '300',
                    'tcp_keepalives_interval': '30',
                    'tcp_keepalives_count': '3',
                    'work_mem': '64MB',  # Larger work memory for batch operations
                    'maintenance_work_mem': '256MB',
                    'effective_cache_size': '2GB',
                    'random_page_cost': '1.1',  # SSD optimization
                },
                max_inactive_connection_lifetime=600.0,  # 10 minutes
                max_queries=100000,  # Higher query limit before connection rotation
                setup=self._setup_connection
            )
        return self.pool
    
    async def _setup_connection(self, conn):
        """Setup connection-specific optimizations for data processing"""
        # Enable query logging for slow queries
        await conn.execute('SET log_min_duration_statement = 10000')  # Log queries > 10s
        await conn.execute('SET log_statement_stats = on')  # Enable statement statistics
        await conn.execute('SET synchronous_commit = off')  # Async commit for better performance
        await conn.execute('SET wal_buffers = "16MB"')  # Larger WAL buffers
    
    def _validate_migration_path(self, path_str: str) -> bool:
        """Validate migration file path for security"""
        try:
            path = Path(path_str).resolve()
            
            # Only allow specific migration directories
            allowed_paths = [
                Path("/app/database/migrations").resolve(),
                Path("./database/migrations").resolve(),
                Path(__file__).parent.parent.parent.resolve() / "database" / "migrations"
            ]
            
            # Check if the path is within allowed directories
            for allowed_path in allowed_paths:
                try:
                    path.relative_to(allowed_path)
                    # If no exception, path is within allowed directory
                    return True
                except ValueError:
                    continue
            
            logger.error("Migration path not in allowed directories", path=str(path))
            return False
            
        except Exception as e:
            logger.error("Error validating migration path", path=path_str, error=str(e))
            return False
    
    async def ensure_database_schema(self):
        """Ensure database schema is up to date with path validation"""
        if not self.pool:
            await self.create_pool()
            
        try:
            # Read and execute migration with validation
            migration_paths = [
                "/app/database/migrations/002_api_calls.sql",
                "./database/migrations/002_api_calls.sql"
            ]
            
            migration_sql = None
            for migration_path in migration_paths:
                if not self._validate_migration_path(migration_path):
                    logger.warning("Invalid migration path", path=migration_path)
                    continue
                
                try:
                    if os.path.exists(migration_path):
                        with open(migration_path, 'r') as f:
                            migration_sql = f.read()
                        break
                except (FileNotFoundError, IOError) as e:
                    logger.debug("Migration file not found", path=migration_path, error=str(e))
                    continue
            
            if not migration_sql:
                raise FileNotFoundError("No valid migration file found")
            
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
        """Optimized batch insert using COPY command for maximum performance"""
        if not api_calls:
            return 0, 0
        
        successful = 0
        failed = 0
        
        try:
            # Use COPY for bulk insert - much faster than individual INSERTs
            async with self.pool.acquire() as conn:
                # Create temporary table for COPY operation
                await conn.execute("""
                    CREATE TEMPORARY TABLE api_calls_temp (
                        LIKE api_calls INCLUDING DEFAULTS
                    ) ON COMMIT DROP
                """)
                
                # Prepare data for COPY
                copy_data = []
                for api_call in api_calls:
                    try:
                        # Set processing metadata
                        api_call.processing_run_id = processing_run_id
                        api_call.processed_at = datetime.utcnow()
                        
                        # Convert to tuple for COPY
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
                            str(api_call.client_ip) if api_call.client_ip else None,
                            api_call.connected_app_id,
                            api_call.user_agent,
                            api_call.exception_message,
                            api_call.processed_at,
                            processing_run_id,
                            api_call.uri_id_derived,
                            api_call.query
                        )
                        copy_data.append(record)
                    except Exception as e:
                        failed += 1
                        logger.warning(
                            "Failed to prepare record for COPY",
                            request_id=getattr(api_call, 'request_id', 'unknown'),
                            error=str(e)
                        )
                
                if copy_data:
                    # Use COPY for bulk insert
                    await conn.copy_records_to_table(
                        'api_calls_temp',
                        records=copy_data,
                        columns=[
                            'request_id', 'event_log_id', 'event_type', 'timestamp', 'timestamp_derived',
                            'run_time', 'cpu_time', 'db_total_time', 'db_cpu_time', 'uri', 'method',
                            'method_name', 'api_type', 'api_version', 'media_type', 'status_code',
                            'request_status', 'request_size', 'response_size', 'organization_id',
                            'user_id', 'user_id_derived', 'user_type', 'session_key', 'login_key',
                            'entity_name', 'rows_processed', 'number_fields', 'db_blocks',
                            'client_name', 'client_ip', 'connected_app_id', 'user_agent',
                            'exception_message', 'processed_at', 'processing_run_id',
                            'uri_id_derived', 'query'
                        ]
                    )
                    
                    # Insert from temp table to main table with conflict resolution
                    result = await conn.fetchval("""
                        INSERT INTO api_calls 
                        SELECT * FROM api_calls_temp
                        ON CONFLICT (request_id, event_log_id) 
                        DO UPDATE SET processed_at = EXCLUDED.processed_at
                        RETURNING (SELECT COUNT(*) FROM api_calls_temp)
                    """)
                    
                    successful = len(copy_data)
                    
                    logger.debug(
                        "COPY batch insert completed",
                        records_prepared=len(copy_data),
                        records_inserted=successful,
                        failed_prep=failed
                    )
                
        except Exception as e:
            logger.error("COPY batch insert failed, falling back to individual inserts", error=str(e))
            # Fallback to individual inserts
            return await self._insert_api_calls_batch_fallback(api_calls, processing_run_id)
        
        return successful, failed
    
    async def _insert_api_calls_batch_fallback(self, api_calls: List[ApiCall], 
                                             processing_run_id: str) -> Tuple[int, int]:
        """Fallback method using individual inserts with prepared statements"""
        successful = 0
        failed = 0
        
        try:
            async with self.pool.acquire() as conn:
                # Prepare the statement for better performance
                stmt = await conn.prepare("""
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
                """)
                
                async with conn.transaction():
                    for api_call in api_calls:
                        try:
                            api_call.processing_run_id = processing_run_id
                            api_call.processed_at = datetime.utcnow()
                            
                            await stmt.fetchval(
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
                                str(api_call.client_ip) if api_call.client_ip else None,
                                api_call.connected_app_id,
                                api_call.user_agent,
                                api_call.exception_message,
                                api_call.processed_at,
                                processing_run_id,
                                api_call.uri_id_derived,
                                api_call.query
                            )
                            successful += 1
                        except Exception as individual_error:
                            failed += 1
                            logger.warning(
                                "Failed to insert individual record",
                                request_id=getattr(api_call, 'request_id', 'unknown'),
                                error=str(individual_error)
                            )
        except Exception as e:
            logger.error("Fallback batch insert failed", error=str(e))
            failed = len(api_calls)
        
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