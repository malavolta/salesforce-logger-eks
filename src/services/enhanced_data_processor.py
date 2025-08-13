"""
Enhanced Data Processor for handling large-scale data processing (100,000+ records)
Optimizations include:
- Connection pooling with circuit breakers
- Parallel batch processing
- Memory-efficient streaming
- Performance monitoring
- Graceful degradation
"""
import asyncio
import asyncpg
import structlog
import json
import time
import psutil
from typing import List, Dict, Any, Optional, Tuple, AsyncIterator
from datetime import datetime, timedelta
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor
import uuid

from src.models.api_call import ApiCall
from src.models.event_log import EventLogRaw, EventLogProcessingRun
from src.config.settings import settings
from src.utils.circuit_breaker import CircuitBreaker

logger = structlog.get_logger()


@dataclass
class ProcessingMetrics:
    """Detailed metrics for processing operations"""
    start_time: datetime = field(default_factory=datetime.utcnow)
    end_time: Optional[datetime] = None
    total_records: int = 0
    processed_records: int = 0
    failed_records: int = 0
    batches_processed: int = 0
    memory_usage_mb: float = 0.0
    cpu_usage_percent: float = 0.0
    throughput_records_per_second: float = 0.0
    error_details: List[str] = field(default_factory=list)
    
    @property
    def duration_seconds(self) -> float:
        if self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return (datetime.utcnow() - self.start_time).total_seconds()
    
    @property
    def success_rate(self) -> float:
        if self.total_records == 0:
            return 0.0
        return (self.processed_records / self.total_records) * 100


@dataclass
class EnhancedProcessingResult:
    """Enhanced result with detailed metrics and performance data"""
    success: bool
    processing_run_id: str
    metrics: ProcessingMetrics
    error_message: Optional[str] = None


class EnhancedDataProcessor:
    """
    Enhanced data processor with optimizations for large-scale processing
    """
    
    def __init__(self, pool: Optional[asyncpg.Pool] = None):
        self.pool = pool
        self.batch_size = min(settings.batch_size, 1000)  # Cap at 1000 for memory efficiency
        self.max_parallel_batches = min(settings.db_pool_max // 2, 5)  # Don't overwhelm the pool
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout=30
        )
        self.performance_monitor = PerformanceMonitor()
        
        # Memory and performance tracking
        self._connection_semaphore = None
        self._processing_stats = ProcessingMetrics()
    
    async def create_pool(self) -> asyncpg.Pool:
        """Create optimized PostgreSQL connection pool"""
        if self.pool is None:
            # Enhanced connection settings for high-volume processing
            dsn = f"postgresql://{settings.db_user}:{settings.db_password}@{settings.db_host}:{settings.db_port}/{settings.db_name}"
            
            self.pool = await asyncpg.create_pool(
                dsn,
                min_size=settings.db_pool_min,
                max_size=settings.db_pool_max,
                command_timeout=120,  # Increased timeout for large operations
                server_settings={
                    'application_name': 'salesforce_event_processor',
                    'tcp_keepalives_idle': '600',
                    'tcp_keepalives_interval': '30',
                    'tcp_keepalives_count': '3',
                }
            )
            
            # Create semaphore to limit concurrent operations
            self._connection_semaphore = asyncio.Semaphore(self.max_parallel_batches)
            
            logger.info(
                "Enhanced database pool created",
                min_size=settings.db_pool_min,
                max_size=settings.db_pool_max,
                max_parallel_batches=self.max_parallel_batches
            )
        
        return self.pool
    
    async def bulk_insert_api_calls_optimized(
        self, 
        api_calls: List[ApiCall], 
        processing_run_id: str
    ) -> EnhancedProcessingResult:
        """
        Optimized bulk insert with parallel processing and performance monitoring
        """
        if not self.pool:
            await self.create_pool()
        
        metrics = ProcessingMetrics()
        metrics.total_records = len(api_calls)
        
        logger.info(
            "Starting optimized bulk insert",
            total_records=metrics.total_records,
            processing_run_id=processing_run_id,
            batch_size=self.batch_size,
            max_parallel_batches=self.max_parallel_batches
        )
        
        try:
            # Start performance monitoring
            self.performance_monitor.start_monitoring()
            
            # Process in parallel batches for better throughput
            tasks = []
            for i in range(0, len(api_calls), self.batch_size):
                batch = api_calls[i:i + self.batch_size]
                batch_id = i // self.batch_size + 1
                
                task = self._process_batch_with_circuit_breaker(
                    batch, processing_run_id, batch_id
                )
                tasks.append(task)
                
                # Limit concurrent batches to prevent resource exhaustion
                if len(tasks) >= self.max_parallel_batches:
                    batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                    await self._process_batch_results(batch_results, metrics)
                    tasks = []
            
            # Process remaining tasks
            if tasks:
                batch_results = await asyncio.gather(*tasks, return_exceptions=True)
                await self._process_batch_results(batch_results, metrics)
            
            # Finalize metrics
            metrics.end_time = datetime.utcnow()
            metrics.throughput_records_per_second = (
                metrics.processed_records / max(metrics.duration_seconds, 0.1)
            )
            
            # Get system performance metrics
            metrics.memory_usage_mb = psutil.Process().memory_info().rss / 1024 / 1024
            metrics.cpu_usage_percent = psutil.cpu_percent(interval=None)
            
            logger.info(
                "Optimized bulk insert completed",
                **self._get_metrics_log_data(metrics, processing_run_id)
            )
            
            return EnhancedProcessingResult(
                success=(metrics.failed_records == 0),
                processing_run_id=processing_run_id,
                metrics=metrics
            )
            
        except Exception as e:
            metrics.end_time = datetime.utcnow()
            metrics.error_details.append(str(e))
            
            logger.error(
                "Optimized bulk insert failed",
                error=str(e),
                **self._get_metrics_log_data(metrics, processing_run_id)
            )
            
            return EnhancedProcessingResult(
                success=False,
                processing_run_id=processing_run_id,
                metrics=metrics,
                error_message=str(e)
            )
        
        finally:
            self.performance_monitor.stop_monitoring()
    
    async def _process_batch_with_circuit_breaker(
        self, 
        batch: List[ApiCall], 
        processing_run_id: str, 
        batch_id: int
    ) -> Tuple[int, int, int]:
        """Process a batch with circuit breaker protection"""
        
        async def _process_batch():
            async with self._connection_semaphore:
                return await self._insert_api_calls_batch_optimized(
                    batch, processing_run_id, batch_id
                )
        
        try:
            return await self.circuit_breaker(_process_batch)()
        except Exception as e:
            logger.error(
                "Circuit breaker prevented batch processing",
                batch_id=batch_id,
                batch_size=len(batch),
                error=str(e)
            )
            return 0, len(batch), batch_id  # All failed
    
    async def _insert_api_calls_batch_optimized(
        self, 
        api_calls: List[ApiCall], 
        processing_run_id: str, 
        batch_id: int
    ) -> Tuple[int, int, int]:
        """Optimized batch insertion with COPY for better performance"""
        successful = 0
        failed = 0
        
        try:
            # Prepare data for PostgreSQL COPY operation (much faster than INSERT)
            copy_data = self._prepare_copy_data(api_calls, processing_run_id)
            
            async with self.pool.acquire() as conn:
                # Use COPY for bulk insert - much faster than INSERT statements
                try:
                    await conn.copy_to_table(
                        'api_calls_staging',  # Use staging table first
                        source=copy_data,
                        format='csv',
                        delimiter='\\t',
                        null='\\N'
                    )
                    
                    # Move from staging to main table with conflict resolution
                    inserted_count = await conn.fetchval("""
                        INSERT INTO api_calls 
                        SELECT * FROM api_calls_staging
                        ON CONFLICT (request_id, event_log_id) DO NOTHING;
                        
                        GET DIAGNOSTICS result = ROW_COUNT;
                        
                        TRUNCATE api_calls_staging;
                        
                        SELECT result;
                    """)
                    
                    successful = inserted_count or len(api_calls)
                    
                except Exception as copy_error:
                    # Fallback to individual inserts if COPY fails
                    logger.warning(
                        "COPY operation failed, falling back to individual inserts",
                        batch_id=batch_id,
                        error=str(copy_error)
                    )
                    successful, failed = await self._fallback_individual_inserts(
                        api_calls, processing_run_id, conn
                    )
            
            logger.debug(
                "Batch processed",
                batch_id=batch_id,
                successful=successful,
                failed=failed,
                batch_size=len(api_calls)
            )
            
        except Exception as e:
            logger.error(
                "Failed to process batch",
                batch_id=batch_id,
                error=str(e)
            )
            failed = len(api_calls)
        
        return successful, failed, batch_id
    
    def _prepare_copy_data(self, api_calls: List[ApiCall], processing_run_id: str) -> str:
        """Prepare data in PostgreSQL COPY format for efficient bulk loading"""
        rows = []
        
        for api_call in api_calls:
            # Set processing metadata
            api_call.processing_run_id = processing_run_id
            api_call.processed_at = datetime.utcnow()
            
            # Convert to tab-separated format for COPY
            row_data = [
                api_call.request_id or '\\N',
                api_call.event_log_id or '\\N',
                api_call.event_type or '\\N',
                api_call.timestamp.isoformat() if api_call.timestamp else '\\N',
                api_call.timestamp_derived.isoformat() if api_call.timestamp_derived else '\\N',
                str(api_call.run_time) if api_call.run_time is not None else '\\N',
                str(api_call.cpu_time) if api_call.cpu_time is not None else '\\N',
                str(api_call.db_total_time) if api_call.db_total_time is not None else '\\N',
                str(api_call.db_cpu_time) if api_call.db_cpu_time is not None else '\\N',
                api_call.uri or '\\N',
                api_call.method or '\\N',
                api_call.method_name or '\\N',
                api_call.api_type or '\\N',
                str(api_call.api_version) if api_call.api_version else '\\N',
                api_call.media_type or '\\N',
                str(api_call.status_code) if api_call.status_code is not None else '\\N',
                api_call.request_status or '\\N',
                str(api_call.request_size) if api_call.request_size is not None else '\\N',
                str(api_call.response_size) if api_call.response_size is not None else '\\N',
                api_call.organization_id or '\\N',
                api_call.user_id or '\\N',
                api_call.user_id_derived or '\\N',
                api_call.user_type or '\\N',
                api_call.session_key or '\\N',
                api_call.login_key or '\\N',
                api_call.entity_name or '\\N',
                str(api_call.rows_processed) if api_call.rows_processed is not None else '\\N',
                str(api_call.number_fields) if api_call.number_fields is not None else '\\N',
                str(api_call.db_blocks) if api_call.db_blocks is not None else '\\N',
                api_call.client_name or '\\N',
                api_call.client_ip or '\\N',
                api_call.connected_app_id or '\\N',
                api_call.user_agent or '\\N',
                api_call.exception_message or '\\N',
                api_call.processed_at.isoformat() if api_call.processed_at else '\\N',
                processing_run_id,
                api_call.uri_id_derived or '\\N',
                api_call.query or '\\N'
            ]
            
            # Escape any tab characters in the data
            escaped_row = [str(field).replace('\\t', ' ').replace('\\n', ' ') for field in row_data]
            rows.append('\\t'.join(escaped_row))
        
        return '\\n'.join(rows)
    
    async def _fallback_individual_inserts(
        self, 
        api_calls: List[ApiCall], 
        processing_run_id: str, 
        conn: asyncpg.Connection
    ) -> Tuple[int, int]:
        """Fallback method using individual inserts when COPY fails"""
        successful = 0
        failed = 0
        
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
        
        for api_call in api_calls:
            try:
                api_call.processing_run_id = processing_run_id
                api_call.processed_at = datetime.utcnow()
                
                record = self._api_call_to_record(api_call, processing_run_id)
                await conn.execute(insert_sql, *record)
                successful += 1
                
            except Exception as e:
                failed += 1
                logger.warning(
                    "Failed to insert individual record",
                    request_id=api_call.request_id,
                    error=str(e)
                )
        
        return successful, failed
    
    def _api_call_to_record(self, api_call: ApiCall, processing_run_id: str) -> tuple:
        """Convert ApiCall to database record tuple"""
        return (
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
    
    async def _process_batch_results(
        self, 
        batch_results: List[Any], 
        metrics: ProcessingMetrics
    ):
        """Process results from parallel batch operations"""
        for result in batch_results:
            if isinstance(result, Exception):
                metrics.error_details.append(str(result))
                continue
            
            if isinstance(result, tuple) and len(result) == 3:
                successful, failed, batch_id = result
                metrics.processed_records += successful
                metrics.failed_records += failed
                metrics.batches_processed += 1
            else:
                metrics.error_details.append(f"Unexpected result format: {result}")
    
    def _get_metrics_log_data(self, metrics: ProcessingMetrics, processing_run_id: str) -> Dict[str, Any]:
        """Get structured log data from metrics"""
        return {
            'processing_run_id': processing_run_id,
            'total_records': metrics.total_records,
            'processed_records': metrics.processed_records,
            'failed_records': metrics.failed_records,
            'batches_processed': metrics.batches_processed,
            'duration_seconds': metrics.duration_seconds,
            'throughput_rps': metrics.throughput_records_per_second,
            'success_rate_percent': metrics.success_rate,
            'memory_usage_mb': metrics.memory_usage_mb,
            'cpu_usage_percent': metrics.cpu_usage_percent,
            'error_count': len(metrics.error_details)
        }
    
    async def streaming_insert_from_file(
        self, 
        file_path: str, 
        parser_func, 
        processing_run_id: str,
        chunk_size: int = 10000
    ) -> EnhancedProcessingResult:
        """
        Memory-efficient streaming insert for very large files
        Processes data in chunks without loading entire file into memory
        """
        metrics = ProcessingMetrics()
        
        try:
            async for chunk in self._stream_parse_file(file_path, parser_func, chunk_size):
                chunk_result = await self.bulk_insert_api_calls_optimized(
                    chunk, processing_run_id
                )
                
                # Aggregate metrics
                metrics.total_records += chunk_result.metrics.total_records
                metrics.processed_records += chunk_result.metrics.processed_records
                metrics.failed_records += chunk_result.metrics.failed_records
                metrics.error_details.extend(chunk_result.metrics.error_details)
                
                # Memory management: force garbage collection after each chunk
                import gc
                gc.collect()
            
            metrics.end_time = datetime.utcnow()
            
            return EnhancedProcessingResult(
                success=(metrics.failed_records == 0),
                processing_run_id=processing_run_id,
                metrics=metrics
            )
            
        except Exception as e:
            metrics.end_time = datetime.utcnow()
            metrics.error_details.append(str(e))
            
            return EnhancedProcessingResult(
                success=False,
                processing_run_id=processing_run_id,
                metrics=metrics,
                error_message=str(e)
            )
    
    async def _stream_parse_file(
        self, 
        file_path: str, 
        parser_func, 
        chunk_size: int
    ) -> AsyncIterator[List[ApiCall]]:
        """Stream and parse file in chunks to avoid memory issues"""
        # This would be implemented based on the specific file format
        # For now, return empty iterator as placeholder
        return
        yield []  # Placeholder
    
    async def ensure_optimized_schema(self):
        """Ensure database schema is optimized for high-volume processing"""
        if not self.pool:
            await self.create_pool()
        
        try:
            async with self.pool.acquire() as conn:
                # Create staging table for bulk operations
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS api_calls_staging (
                        LIKE api_calls INCLUDING ALL
                    );
                """)
                
                # Create additional indexes for performance
                performance_indexes = [
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_timestamp_org ON api_calls (timestamp, organization_id) WHERE timestamp >= NOW() - INTERVAL '30 days'",
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_status_timestamp ON api_calls (request_status, timestamp) WHERE timestamp >= NOW() - INTERVAL '7 days'",
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_processing_run ON api_calls (processing_run_id)",
                    "CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_entity_method ON api_calls (entity_name, method) WHERE entity_name IS NOT NULL"
                ]
                
                for index_sql in performance_indexes:
                    try:
                        await conn.execute(index_sql)
                    except Exception as index_error:
                        logger.warning(f"Failed to create index: {index_error}")
                
                logger.info("Optimized database schema ensured")
                
        except Exception as e:
            logger.error("Failed to ensure optimized schema", error=str(e))
            raise
    
    async def close(self):
        """Close resources and clean up"""
        if self.performance_monitor:
            self.performance_monitor.stop_monitoring()
        
        if self.pool:
            await self.pool.close()
            logger.info("Enhanced database processor closed")


class PerformanceMonitor:
    """Monitor system performance during processing"""
    
    def __init__(self):
        self.monitoring = False
        self.start_memory = 0
        self.peak_memory = 0
        
    def start_monitoring(self):
        """Start performance monitoring"""
        self.monitoring = True
        self.start_memory = psutil.Process().memory_info().rss / 1024 / 1024
        self.peak_memory = self.start_memory
        
    def stop_monitoring(self):
        """Stop performance monitoring"""
        self.monitoring = False
        
    def get_current_metrics(self) -> Dict[str, float]:
        """Get current performance metrics"""
        process = psutil.Process()
        current_memory = process.memory_info().rss / 1024 / 1024
        
        if current_memory > self.peak_memory:
            self.peak_memory = current_memory
            
        return {
            'current_memory_mb': current_memory,
            'peak_memory_mb': self.peak_memory,
            'memory_growth_mb': current_memory - self.start_memory,
            'cpu_percent': psutil.cpu_percent(interval=None)
        }