import asyncpg
import asyncio
import json
from typing import Optional, List, Dict
from datetime import datetime, timedelta
import structlog
from src.config.settings import settings

logger = structlog.get_logger()

class DatabaseManager:
    def __init__(self):
        self.pool: Optional[asyncpg.Pool] = None
        
    async def connect(self):
        try:
            self.pool = await asyncpg.create_pool(
                host=settings.db_host,
                port=settings.db_port,
                database=settings.db_name,
                user=settings.db_user,
                password=settings.db_password,
                min_size=settings.db_pool_min,
                max_size=settings.db_pool_max,
                command_timeout=60
            )
            await self.create_tables()
            logger.info("Database connected successfully", 
                       host=settings.db_host, 
                       database=settings.db_name)
        except Exception as e:
            logger.error("Database connection failed", error=str(e))
            raise
    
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
        except Exception as e:
            logger.warning("Could not create partitions (may not be supported)", error=str(e))
    
    async def insert_logs_batch(self, logs: List[Dict]) -> int:
        """Insert multiple logs in a single transaction with deduplication"""
        if not logs:
            return 0
            
        inserted = 0
        async with self.pool.acquire() as conn:
            async with conn.transaction():
                for log in logs:
                    try:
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
                        
                        await conn.execute('''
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
                        ''', 
                        log.get('Id'),
                        log.get('EventType'),
                        log_date,
                        log.get('LogFile'),
                        log.get('RecordsCount', 0),
                        log.get('FileSize', 0),
                        json.dumps(log)
                        )
                        inserted += 1
                    except Exception as e:
                        logger.error("Failed to insert log", 
                                   error=str(e), 
                                   event_id=log.get('Id'))
                        
        logger.info(f"Inserted/updated {inserted} logs")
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
        """Record processing run history"""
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
            json.dumps(metadata) if metadata else None
            )
    
    async def health_check(self) -> bool:
        """Check database health"""
        try:
            async with self.pool.acquire() as conn:
                result = await conn.fetchval('SELECT 1')
                return result == 1
        except Exception as e:
            logger.error("Database health check failed", error=str(e))
            return False
    
    async def close(self):
        if self.pool:
            await self.pool.close()
            logger.info("Database connection closed")