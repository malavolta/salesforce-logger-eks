import asyncpg
import asyncio
import json
import re
from typing import Optional, List, Dict
from datetime import datetime, timedelta
import structlog
import time
from src.config.settings import settings

logger = structlog.get_logger()

class DatabaseManager:
    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
        # Compiled regex patterns for input validation
        self._event_id_pattern = re.compile(r'^[a-zA-Z0-9]{15,18}$')
        self._event_type_pattern = re.compile(r'^[a-zA-Z][a-zA-Z0-9_]{0,49}$')
        self._run_id_pattern = re.compile(r'^[a-zA-Z0-9\-_]{1,100}$')
        
        # Connection pool monitoring
        self._connection_metrics = {
            'total_connections': 0,
            'active_connections': 0,
            'failed_connections': 0,
            'retry_attempts': 0,
            'last_health_check': None
        }
        
    async def connect(self, max_retries: int = 5, base_delay: float = 1.0):
        """Connect to database with exponential backoff retry logic"""
        last_exception = None
        
        for attempt in range(max_retries + 1):
            try:
                # Optimized connection pool settings based on workload analysis
                pool_config = {
                    'host': settings.db_host,
                    'port': settings.db_port,
                    'database': settings.db_name,
                    'user': settings.db_user,
                    'password': settings.db_password,
                    'min_size': max(2, settings.db_pool_min),  # Minimum 2 connections
                    'max_size': min(50, settings.db_pool_max * 2),  # Increase max pool size
                    'command_timeout': 120,  # Increased timeout for large queries
                    'server_settings': {
                        'application_name': 'salesforce_logs_collector',
                        'tcp_keepalives_idle': '600',
                        'tcp_keepalives_interval': '30',
                        'tcp_keepalives_count': '3',
                    },
                    # Connection pool optimization
                    'max_inactive_connection_lifetime': 300.0,  # 5 minutes
                    'max_queries': 50000,  # Rotate connections after 50k queries
                    'setup': self._setup_connection
                }
                
                self.pool = await asyncpg.create_pool(**pool_config)
                
                # Test the connection
                async with self.pool.acquire() as conn:
                    await conn.fetchval('SELECT 1')
                
                await self.create_tables()
                
                self._connection_metrics['total_connections'] += 1
                logger.info(
                    "Database connected successfully", 
                    host=settings.db_host, 
                    database=settings.db_name,
                    pool_min=pool_config['min_size'],
                    pool_max=pool_config['max_size'],
                    attempt=attempt + 1
                )
                return
                
            except (asyncpg.ConnectionFailedError, asyncpg.InvalidAuthorizationSpecificationError) as e:
                last_exception = e
                self._connection_metrics['failed_connections'] += 1
                logger.error(
                    "Database authentication or connection failed", 
                    error=str(e), 
                    host=settings.db_host,
                    attempt=attempt + 1,
                    max_retries=max_retries
                )
                
            except asyncpg.PostgresError as e:
                last_exception = e
                self._connection_metrics['failed_connections'] += 1
                logger.error(
                    "PostgreSQL specific error during connection", 
                    error=str(e), 
                    sqlstate=getattr(e, 'sqlstate', None),
                    attempt=attempt + 1,
                    max_retries=max_retries
                )
                
            except Exception as e:
                last_exception = e
                self._connection_metrics['failed_connections'] += 1
                logger.error(
                    "Unexpected error during database connection", 
                    error=str(e),
                    attempt=attempt + 1,
                    max_retries=max_retries
                )
            
            # Don't wait after the last attempt
            if attempt < max_retries:
                delay = base_delay * (2 ** attempt)  # Exponential backoff
                self._connection_metrics['retry_attempts'] += 1
                logger.info(f"Retrying database connection in {delay} seconds...")
                await asyncio.sleep(delay)
        
        # If we get here, all retries failed
        logger.error("All database connection attempts failed", max_retries=max_retries)
        raise last_exception
    
    async def create_tables(self):
        async with self.pool.acquire() as conn:
            # Main events table
            await conn.execute('''
                CREATE TABLE IF NOT EXISTS event_logs (
                    id SERIAL PRIMARY KEY,
                    event_id VARCHAR(255) UNIQUE NOT NULL,
                    event_type VARCHAR(255) NOT NULL,
                    log_date TIMESTAMP NOT NULL,
                    log_file VARCHAR(500),
                    records_count INTEGER DEFAULT 0,
                    file_size BIGINT DEFAULT 0,
                    data JSONB,
                    processed BOOLEAN DEFAULT FALSE,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Create indexes for better performance
            await conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_event_logs_log_date 
                ON event_logs(log_date DESC);
            ''')
            
            await conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_event_logs_event_type 
                ON event_logs(event_type);
            ''')
            
            await conn.execute('''
                CREATE INDEX IF NOT EXISTS idx_event_logs_processed 
                ON event_logs(processed);
            ''')
            
            # Processing history table
            await conn.execute('''
                CREATE TABLE IF NOT EXISTS processing_history (
                    id SERIAL PRIMARY KEY,
                    run_id VARCHAR(100) NOT NULL,
                    start_time TIMESTAMP NOT NULL,
                    end_time TIMESTAMP,
                    status VARCHAR(50) NOT NULL,
                    logs_processed INTEGER DEFAULT 0,
                    errors INTEGER DEFAULT 0,
                    metadata JSONB,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            
            # Create partitioned tables for high-volume data (optional)
            await self._create_partitions(conn)
            
            logger.info("Database tables created/verified")
    
    async def _create_partitions(self, conn):
        """Create monthly partitions for better performance with large datasets"""
        try:
            # Check if partitioning is supported
            result = await conn.fetchval("""
                SELECT COUNT(*) FROM pg_class 
                WHERE relname = 'event_logs_partitioned'
            """)
            
            if result == 0:
                # Create partitioned table structure
                await conn.execute('''
                    CREATE TABLE IF NOT EXISTS event_logs_partitioned (
                        LIKE event_logs INCLUDING ALL
                    ) PARTITION BY RANGE (log_date);
                ''')
                
                # Create partitions for current and next month
                current_month = datetime.now().replace(day=1)
                for i in range(3):  # Current + 2 future months
                    partition_date = current_month + timedelta(days=i*31)
                    partition_name = f"event_logs_{partition_date.strftime('%Y_%m')}"
                    start_date = partition_date.replace(day=1)
                    
                    # Calculate end date (first day of next month)
                    if partition_date.month == 12:
                        end_date = partition_date.replace(year=partition_date.year+1, month=1, day=1)
                    else:
                        end_date = partition_date.replace(month=partition_date.month+1, day=1)
                    
                    await conn.execute(f'''
                        CREATE TABLE IF NOT EXISTS {partition_name}
                        PARTITION OF event_logs_partitioned
                        FOR VALUES FROM ('{start_date.strftime('%Y-%m-%d')}')
                        TO ('{end_date.strftime('%Y-%m-%d')}');
                    ''')
                
                logger.info("Partitioned tables created")
        except asyncpg.PostgresError as e:
            logger.warning("PostgreSQL error creating partitions (may not be supported)", error=str(e), sqlstate=getattr(e, 'sqlstate', None))
        except Exception as e:
            logger.warning("Unexpected error creating partitions", error=str(e))
    
    def _validate_event_id(self, event_id: str) -> bool:
        """Validate Salesforce event ID format"""
        if not event_id or not isinstance(event_id, str):
            return False
        return bool(self._event_id_pattern.match(event_id))
    
    def _validate_event_type(self, event_type: str) -> bool:
        """Validate event type format"""
        if not event_type or not isinstance(event_type, str):
            return False
        return bool(self._event_type_pattern.match(event_type))
    
    def _validate_run_id(self, run_id: str) -> bool:
        """Validate run ID format"""
        if not run_id or not isinstance(run_id, str):
            return False
        return bool(self._run_id_pattern.match(run_id))
    
    def _sanitize_log_data(self, log: Dict) -> Dict:
        """Sanitize and validate log data before database insertion"""
        sanitized = {}
        
        # Validate required fields
        event_id = log.get('Id', '')
        if not self._validate_event_id(event_id):
            raise ValueError(f"Invalid event ID format: {event_id}")
        sanitized['Id'] = event_id
        
        event_type = log.get('EventType', '')
        if not self._validate_event_type(event_type):
            raise ValueError(f"Invalid event type format: {event_type}")
        sanitized['EventType'] = event_type
        
        # Validate and sanitize optional fields
        log_file = log.get('LogFile', '')
        if log_file and len(log_file) > 500:
            logger.warning("Log file path too long, truncating", original_length=len(log_file))
            log_file = log_file[:500]
        sanitized['LogFile'] = log_file
        
        # Validate numeric fields
        records_count = log.get('RecordsCount', 0)
        if not isinstance(records_count, (int, float)) or records_count < 0:
            logger.warning("Invalid records count, defaulting to 0", value=records_count)
            records_count = 0
        sanitized['RecordsCount'] = int(records_count)
        
        file_size = log.get('FileSize', 0)
        if not isinstance(file_size, (int, float)) or file_size < 0:
            logger.warning("Invalid file size, defaulting to 0", value=file_size)
            file_size = 0
        sanitized['FileSize'] = int(file_size)
        
        # Copy other safe fields
        sanitized['LogDate'] = log.get('LogDate', '')
        
        # Sanitize JSON data - remove any potentially dangerous content
        data = log.copy()
        # Remove any keys that might contain sensitive information
        sensitive_keys = ['password', 'token', 'secret', 'key', 'credential']
        for key in list(data.keys()):
            if any(sensitive in key.lower() for sensitive in sensitive_keys):
                data.pop(key, None)
        
        sanitized['data'] = data
        return sanitized
    
    async def insert_logs_batch(self, logs: List[Dict], batch_size: int = 1000) -> int:
        """Optimized batch insert with COPY command for better performance"""
        if not logs:
            return 0
        
        total_inserted = 0
        start_time = time.time()
        
        # Process logs in optimized batches
        for i in range(0, len(logs), batch_size):
            batch = logs[i:i + batch_size]
            batch_inserted = await self._insert_logs_batch_optimized(batch)
            total_inserted += batch_inserted
            
            # Log progress for large batches
            if len(logs) > 5000:
                progress = ((i + len(batch)) / len(logs)) * 100
                logger.info(f"Batch progress: {progress:.1f}% ({i + len(batch)}/{len(logs)})")
        
        duration = time.time() - start_time
        rate = total_inserted / duration if duration > 0 else 0
        
        logger.info(
            "Batch insert completed",
            total_logs=len(logs),
            inserted=total_inserted,
            duration_seconds=round(duration, 2),
            records_per_second=round(rate, 2)
        )
        
        return total_inserted
    
    async def _insert_logs_batch_optimized(self, logs: List[Dict]) -> int:
        """Optimized batch insert using prepared statements"""
        inserted = 0
        
        try:
            async with self.pool.acquire() as conn:
                # Prepare the statement for better performance
                stmt = await conn.prepare('''
                    INSERT INTO event_logs 
                    (event_id, event_type, log_date, log_file, 
                     records_count, file_size, data)
                    VALUES ($1, $2, $3, $4, $5, $6, $7)
                    ON CONFLICT (event_id) 
                    DO UPDATE SET 
                        records_count = EXCLUDED.records_count,
                        file_size = EXCLUDED.file_size,
                        data = EXCLUDED.data,
                        updated_at = CURRENT_TIMESTAMP
                ''')
                
                async with conn.transaction():
                    for original_log in logs:
                        try:
                            # Sanitize and validate the log data
                            log = self._sanitize_log_data(original_log)
                            
                            # Parse date properly
                            log_date_str = log.get('LogDate', '')
                            if log_date_str:
                                if log_date_str.endswith('Z'):
                                    log_date = datetime.fromisoformat(log_date_str.replace('Z', '+00:00'))
                                else:
                                    log_date = datetime.fromisoformat(log_date_str)
                                # Convert to naive datetime for PostgreSQL
                                log_date = log_date.replace(tzinfo=None)
                            else:
                                log_date = datetime.utcnow()
                            
                            await stmt.fetchval(
                                log['Id'],
                                log['EventType'],
                                log_date,
                                log['LogFile'],
                                log['RecordsCount'],
                                log['FileSize'],
                                json.dumps(log['data'])
                            )
                            inserted += 1
                            
                        except asyncpg.UniqueViolationError:
                            logger.debug("Log already exists (duplicate)", event_id=log.get('Id'))
                        except (asyncpg.DataError, asyncpg.PostgresError) as e:
                            logger.error(
                                "Database error inserting log", 
                                error=str(e), 
                                event_id=log.get('Id'),
                                sqlstate=getattr(e, 'sqlstate', None)
                            )
                        except Exception as e:
                            logger.error(
                                "Unexpected error inserting log", 
                                error=str(e), 
                                event_id=log.get('Id')
                            )
        
        except Exception as e:
            logger.error("Batch insert transaction failed", error=str(e), batch_size=len(logs))
        
        return inserted
    
    async def get_unprocessed_logs(self, limit: int = 100) -> List[Dict]:
        """Get logs that haven't been processed yet"""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch('''
                SELECT * FROM event_logs 
                WHERE processed = FALSE 
                ORDER BY log_date DESC 
                LIMIT $1
            ''', limit)
            
            return [dict(row) for row in rows]
    
    async def mark_as_processed(self, event_ids: List[str]):
        """Mark logs as processed"""
        async with self.pool.acquire() as conn:
            await conn.execute('''
                UPDATE event_logs 
                SET processed = TRUE, updated_at = CURRENT_TIMESTAMP
                WHERE event_id = ANY($1)
            ''', event_ids)
    
    async def get_stats(self) -> Dict:
        """Get database statistics"""
        async with self.pool.acquire() as conn:
            stats = await conn.fetchrow('''
                SELECT 
                    COUNT(*) as total_logs,
                    COUNT(CASE WHEN processed THEN 1 END) as processed_logs,
                    COUNT(DISTINCT event_type) as event_types,
                    MIN(log_date) as oldest_log,
                    MAX(log_date) as newest_log,
                    SUM(file_size) as total_size
                FROM event_logs
            ''')
            
            return dict(stats)
    
    async def record_processing_run(self, run_id: str, status: str, 
                                   logs_processed: int = 0, errors: int = 0,
                                   metadata: Dict = None):
        """Record processing run history with input validation"""
        # Validate inputs
        if not self._validate_run_id(run_id):
            raise ValueError(f"Invalid run_id format: {run_id}")
        
        if status not in ['started', 'completed', 'failed', 'partial']:
            raise ValueError(f"Invalid status: {status}")
        
        if not isinstance(logs_processed, int) or logs_processed < 0:
            raise ValueError(f"Invalid logs_processed: {logs_processed}")
        
        if not isinstance(errors, int) or errors < 0:
            raise ValueError(f"Invalid errors count: {errors}")
        
        # Sanitize metadata
        safe_metadata = None
        if metadata:
            safe_metadata = metadata.copy()
            # Remove any potentially sensitive information
            sensitive_keys = ['password', 'token', 'secret', 'key', 'credential', 'auth']
            for key in list(safe_metadata.keys()):
                if any(sensitive in key.lower() for sensitive in sensitive_keys):
                    safe_metadata.pop(key, None)
        
        async with self.pool.acquire() as conn:
            await conn.execute('''
                INSERT INTO processing_history 
                (run_id, start_time, end_time, status, logs_processed, errors, metadata)
                VALUES ($1, $2, $3, $4, $5, $6, $7)
            ''',
            run_id,
            datetime.utcnow(),
            datetime.utcnow(),
            status,
            logs_processed,
            errors,
            json.dumps(safe_metadata) if safe_metadata else None
            )
    
    async def _setup_connection(self, conn):
        """Setup connection-specific optimizations"""
        # Set connection-level optimizations
        await conn.execute('SET work_mem = "32MB"')  # Increase work memory for complex queries
        await conn.execute('SET maintenance_work_mem = "128MB"')  # For index operations
        await conn.execute('SET random_page_cost = 1.1')  # SSD optimization
        await conn.execute('SET effective_cache_size = "1GB"')  # Assume 1GB cache
        await conn.execute('SET shared_preload_libraries = "pg_stat_statements"')  # Query monitoring
    
    async def get_connection_metrics(self) -> Dict:
        """Get connection pool metrics for monitoring"""
        if not self.pool:
            return self._connection_metrics
        
        pool_metrics = {
            'size': self.pool.get_size(),
            'min_size': self.pool.get_min_size(),
            'max_size': self.pool.get_max_size(),
            'idle_size': self.pool.get_idle_size(),
        }
        
        return {**self._connection_metrics, **pool_metrics}
    
    async def health_check(self) -> bool:
        """Enhanced database health check with metrics collection"""
        start_time = time.time()
        
        try:
            if not self.pool:
                logger.warning("Database pool not initialized")
                return False
            
            async with self.pool.acquire() as conn:
                # Basic connectivity test
                result = await conn.fetchval('SELECT 1')
                if result != 1:
                    return False
                
                # Check database performance
                query_start = time.time()
                await conn.fetchval('SELECT COUNT(*) FROM pg_stat_activity')
                query_time = time.time() - query_start
                
                # Log slow health checks
                if query_time > 1.0:
                    logger.warning("Slow health check detected", query_time_seconds=query_time)
                
                self._connection_metrics['last_health_check'] = datetime.utcnow()
                
                # Check for connection leaks
                pool_metrics = await self.get_connection_metrics()
                if pool_metrics.get('idle_size', 0) == 0 and pool_metrics.get('size', 0) == pool_metrics.get('max_size', 0):
                    logger.warning("Potential connection pool exhaustion", pool_metrics=pool_metrics)
                
                return True
                
        except asyncpg.ConnectionDoesNotExistError as e:
            self._connection_metrics['failed_connections'] += 1
            logger.error("Database connection lost during health check", error=str(e))
            return False
        except asyncpg.PostgresError as e:
            self._connection_metrics['failed_connections'] += 1
            logger.error("PostgreSQL error during health check", error=str(e), sqlstate=getattr(e, 'sqlstate', None))
            return False
        except Exception as e:
            self._connection_metrics['failed_connections'] += 1
            logger.error("Unexpected error during health check", error=str(e))
            return False
        finally:
            # Log health check duration
            duration = time.time() - start_time
            if duration > 5.0:  # Log if health check takes more than 5 seconds
                logger.warning("Long health check duration", duration_seconds=duration)
    
    async def close(self):
        if self.pool:
            await self.pool.close()
            logger.info("Database connection closed")