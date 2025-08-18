"""
PostgreSQL connection manager with connection pooling and transaction support.

This module provides a robust connection manager for PostgreSQL using asyncpg,
featuring connection pooling, transaction management, and health checking.
"""

import asyncio
import logging
from contextlib import asynccontextmanager
from typing import Optional, Dict, Any, AsyncIterator
from datetime import datetime, timedelta

import asyncpg
from asyncpg import Pool, Connection, Record

logger = logging.getLogger(__name__)


class PostgresConnectionManager:
    """
    Manages PostgreSQL connections with pooling and transaction support.
    
    Features:
    - Connection pooling with configurable size
    - Automatic reconnection on connection loss
    - Transaction management with rollback on errors
    - Health checking for Kubernetes probes
    - Graceful shutdown handling
    """
    
    def __init__(
        self,
        dsn: Optional[str] = None,
        host: Optional[str] = None,
        port: int = 5432,
        database: Optional[str] = None,
        user: Optional[str] = None,
        password: Optional[str] = None,
        min_pool_size: int = 10,
        max_pool_size: int = 20,
        max_queries: int = 50000,
        max_inactive_connection_lifetime: float = 300.0,
        command_timeout: float = 60.0,
        ssl: Optional[str] = 'prefer'
    ):
        """
        Initialize the connection manager.
        
        Args:
            dsn: Complete connection string (overrides individual params)
            host: Database host
            port: Database port
            database: Database name
            user: Database user
            password: Database password
            min_pool_size: Minimum number of connections in pool
            max_pool_size: Maximum number of connections in pool
            max_queries: Maximum queries per connection before recycling
            max_inactive_connection_lifetime: Max seconds for idle connection
            command_timeout: Default command timeout in seconds
            ssl: SSL mode ('disable', 'prefer', 'require')
        """
        self._dsn = dsn
        self._connection_params = {
            'host': host,
            'port': port,
            'database': database,
            'user': user,
            'password': password,
            'ssl': ssl,
            'command_timeout': command_timeout
        }
        
        self._pool_params = {
            'min_size': min_pool_size,
            'max_size': max_pool_size,
            'max_queries': max_queries,
            'max_inactive_connection_lifetime': max_inactive_connection_lifetime
        }
        
        self._pool: Optional[Pool] = None
        self._is_closed = False
        self._health_check_query = "SELECT 1"
        self._last_health_check: Optional[datetime] = None
        self._health_check_interval = timedelta(seconds=30)
        
    async def initialize(self) -> None:
        """
        Initialize the connection pool.
        
        Raises:
            ConnectionError: If unable to establish database connection
        """
        if self._pool is not None:
            return
            
        try:
            if self._dsn:
                self._pool = await asyncpg.create_pool(
                    self._dsn,
                    **self._pool_params
                )
            else:
                # Filter out None values
                conn_params = {k: v for k, v in self._connection_params.items() if v is not None}
                self._pool = await asyncpg.create_pool(
                    **conn_params,
                    **self._pool_params
                )
            
            # Test the connection
            async with self._pool.acquire() as conn:
                await conn.fetchval(self._health_check_query)
                
            logger.info(
                f"PostgreSQL connection pool initialized with {self._pool_params['min_size']}-"
                f"{self._pool_params['max_size']} connections"
            )
            
        except Exception as e:
            logger.error(f"Failed to initialize PostgreSQL connection pool: {e}")
            raise ConnectionError(f"Database connection failed: {e}")
    
    async def close(self) -> None:
        """Close the connection pool gracefully."""
        if self._pool and not self._is_closed:
            self._is_closed = True
            await self._pool.close()
            logger.info("PostgreSQL connection pool closed")
    
    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[Connection]:
        """
        Acquire a connection from the pool.
        
        Yields:
            Database connection
            
        Raises:
            ConnectionError: If unable to acquire connection
        """
        if self._pool is None:
            await self.initialize()
            
        if self._is_closed:
            raise ConnectionError("Connection pool is closed")
            
        try:
            async with self._pool.acquire() as connection:
                yield connection
        except asyncpg.PostgresError as e:
            logger.error(f"Database error: {e}")
            raise
        except Exception as e:
            logger.error(f"Unexpected error acquiring connection: {e}")
            raise ConnectionError(f"Failed to acquire connection: {e}")
    
    @asynccontextmanager
    async def transaction(
        self,
        isolation_level: str = 'read_committed',
        readonly: bool = False,
        deferrable: bool = False
    ) -> AsyncIterator[Connection]:
        """
        Execute operations within a transaction.
        
        Args:
            isolation_level: Transaction isolation level
            readonly: Whether transaction is read-only
            deferrable: Whether transaction is deferrable
            
        Yields:
            Database connection with active transaction
            
        Raises:
            TransactionError: If transaction fails
        """
        async with self.acquire() as connection:
            transaction = connection.transaction(
                isolation=isolation_level,
                readonly=readonly,
                deferrable=deferrable
            )
            
            try:
                async with transaction:
                    yield connection
            except Exception as e:
                logger.error(f"Transaction failed: {e}")
                raise
    
    async def execute(
        self,
        query: str,
        *args,
        timeout: Optional[float] = None
    ) -> str:
        """
        Execute a query without returning results.
        
        Args:
            query: SQL query to execute
            *args: Query parameters
            timeout: Query timeout in seconds
            
        Returns:
            Status string from the query
        """
        async with self.acquire() as connection:
            return await connection.execute(query, *args, timeout=timeout)
    
    async def fetch(
        self,
        query: str,
        *args,
        timeout: Optional[float] = None
    ) -> list[Record]:
        """
        Execute a query and fetch all results.
        
        Args:
            query: SQL query to execute
            *args: Query parameters
            timeout: Query timeout in seconds
            
        Returns:
            List of result records
        """
        async with self.acquire() as connection:
            return await connection.fetch(query, *args, timeout=timeout)
    
    async def fetchrow(
        self,
        query: str,
        *args,
        timeout: Optional[float] = None
    ) -> Optional[Record]:
        """
        Execute a query and fetch a single row.
        
        Args:
            query: SQL query to execute
            *args: Query parameters
            timeout: Query timeout in seconds
            
        Returns:
            Single result record or None
        """
        async with self.acquire() as connection:
            return await connection.fetchrow(query, *args, timeout=timeout)
    
    async def fetchval(
        self,
        query: str,
        *args,
        column: int = 0,
        timeout: Optional[float] = None
    ) -> Any:
        """
        Execute a query and fetch a single value.
        
        Args:
            query: SQL query to execute
            *args: Query parameters
            column: Column index to fetch
            timeout: Query timeout in seconds
            
        Returns:
            Single value from the result
        """
        async with self.acquire() as connection:
            return await connection.fetchval(query, *args, column=column, timeout=timeout)
    
    async def executemany(
        self,
        command: str,
        args: list,
        *,
        timeout: Optional[float] = None
    ) -> None:
        """
        Execute a command for multiple parameter sets.
        
        Args:
            command: SQL command to execute
            args: List of parameter tuples
            timeout: Command timeout in seconds
        """
        async with self.acquire() as connection:
            await connection.executemany(command, args, timeout=timeout)
    
    async def copy_records_to_table(
        self,
        table_name: str,
        *,
        records: list,
        columns: Optional[list[str]] = None,
        schema_name: Optional[str] = None,
        timeout: Optional[float] = None
    ) -> None:
        """
        Bulk copy records to a table using COPY.
        
        Args:
            table_name: Target table name
            records: List of records to insert
            columns: Column names (if not specified, uses all columns)
            schema_name: Schema name
            timeout: Operation timeout in seconds
        """
        async with self.acquire() as connection:
            if schema_name:
                table_ref = f"{schema_name}.{table_name}"
            else:
                table_ref = table_name
                
            await connection.copy_records_to_table(
                table_ref,
                records=records,
                columns=columns,
                timeout=timeout
            )
    
    async def health_check(self, force: bool = False) -> Dict[str, Any]:
        """
        Perform a health check on the database connection.
        
        Args:
            force: Force check even if recently checked
            
        Returns:
            Dictionary with health status information
        """
        now = datetime.utcnow()
        
        # Skip if recently checked (unless forced)
        if not force and self._last_health_check:
            if now - self._last_health_check < self._health_check_interval:
                return {
                    'status': 'healthy',
                    'cached': True,
                    'last_check': self._last_health_check.isoformat()
                }
        
        try:
            start_time = asyncio.get_event_loop().time()
            
            async with self.acquire() as connection:
                result = await connection.fetchval(
                    self._health_check_query,
                    timeout=5.0
                )
            
            elapsed_ms = (asyncio.get_event_loop().time() - start_time) * 1000
            self._last_health_check = now
            
            pool_stats = self.get_pool_stats() if self._pool else {}
            
            return {
                'status': 'healthy',
                'response_time_ms': round(elapsed_ms, 2),
                'last_check': now.isoformat(),
                'pool_stats': pool_stats
            }
            
        except asyncio.TimeoutError:
            return {
                'status': 'unhealthy',
                'error': 'Health check timeout',
                'last_check': now.isoformat()
            }
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return {
                'status': 'unhealthy',
                'error': str(e),
                'last_check': now.isoformat()
            }
    
    def get_pool_stats(self) -> Dict[str, Any]:
        """
        Get connection pool statistics.
        
        Returns:
            Dictionary with pool statistics
        """
        if not self._pool:
            return {}
            
        return {
            'size': self._pool.get_size(),
            'free_size': self._pool.get_free_size(),
            'min_size': self._pool.get_min_size(),
            'max_size': self._pool.get_max_size(),
            'total_connections': self._pool.get_size(),
            'idle_connections': self._pool.get_idle_size() if hasattr(self._pool, 'get_idle_size') else None,
            'is_closed': self._is_closed
        }
    
    async def create_tables(self) -> None:
        """Create database tables if they don't exist."""
        create_tables_sql = """
        -- Create schema if not exists
        CREATE SCHEMA IF NOT EXISTS salesforce_logs;
        
        -- Event Logs table
        CREATE TABLE IF NOT EXISTS salesforce_logs.event_logs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            event_log_id VARCHAR(255) UNIQUE NOT NULL,
            organization_id VARCHAR(255) NOT NULL,
            event_type VARCHAR(100) NOT NULL,
            log_date TIMESTAMP NOT NULL,
            log_file_url TEXT,
            file_size_bytes BIGINT,
            record_count INTEGER,
            processing_status VARCHAR(50) NOT NULL DEFAULT 'pending',
            processing_started_at TIMESTAMP,
            processing_completed_at TIMESTAMP,
            error_message TEXT,
            retry_count INTEGER DEFAULT 0,
            version INTEGER DEFAULT 1,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            metadata JSONB,
            locked_by VARCHAR(255),
            locked_until TIMESTAMP,
            
            INDEX idx_event_logs_org_date (organization_id, log_date),
            INDEX idx_event_logs_status (processing_status),
            INDEX idx_event_logs_type_date (event_type, log_date)
        );
        
        -- API Calls table
        CREATE TABLE IF NOT EXISTS salesforce_logs.api_calls (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            request_id VARCHAR(255) UNIQUE NOT NULL,
            event_log_id VARCHAR(255) NOT NULL,
            organization_id VARCHAR(255) NOT NULL,
            user_id VARCHAR(255),
            timestamp TIMESTAMP NOT NULL,
            endpoint TEXT NOT NULL,
            method VARCHAR(10) NOT NULL,
            status_code INTEGER,
            response_time_ms INTEGER,
            request_size_bytes BIGINT,
            response_size_bytes BIGINT,
            client_ip VARCHAR(45),
            user_agent TEXT,
            error_message TEXT,
            metadata JSONB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            
            INDEX idx_api_calls_event_log (event_log_id),
            INDEX idx_api_calls_org_time (organization_id, timestamp),
            INDEX idx_api_calls_endpoint (endpoint),
            INDEX idx_api_calls_user (user_id),
            INDEX idx_api_calls_status (status_code),
            INDEX idx_api_calls_response_time (response_time_ms)
        );
        
        -- Processing Runs table
        CREATE TABLE IF NOT EXISTS salesforce_logs.processing_runs (
            id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
            run_id VARCHAR(255) UNIQUE NOT NULL,
            organization_id VARCHAR(255) NOT NULL,
            status VARCHAR(50) NOT NULL DEFAULT 'initializing',
            started_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            completed_at TIMESTAMP,
            event_types TEXT[],
            total_logs_processed INTEGER DEFAULT 0,
            total_records_processed BIGINT DEFAULT 0,
            failed_logs INTEGER DEFAULT 0,
            error_message TEXT,
            duration_seconds DECIMAL,
            throughput_records_per_second DECIMAL,
            version INTEGER DEFAULT 1,
            metadata JSONB,
            checkpoint_data JSONB,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            
            INDEX idx_processing_runs_org (organization_id),
            INDEX idx_processing_runs_status (status),
            INDEX idx_processing_runs_started (started_at)
        );
        
        -- Distributed locks table
        CREATE TABLE IF NOT EXISTS salesforce_logs.distributed_locks (
            lock_key VARCHAR(255) PRIMARY KEY,
            locked_by VARCHAR(255) NOT NULL,
            locked_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
            expires_at TIMESTAMP NOT NULL,
            metadata JSONB
        );
        
        -- Create update trigger for updated_at columns
        CREATE OR REPLACE FUNCTION update_updated_at_column()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = CURRENT_TIMESTAMP;
            RETURN NEW;
        END;
        $$ language 'plpgsql';
        
        -- Apply trigger to tables with updated_at
        DROP TRIGGER IF EXISTS update_event_logs_updated_at ON salesforce_logs.event_logs;
        CREATE TRIGGER update_event_logs_updated_at 
            BEFORE UPDATE ON salesforce_logs.event_logs 
            FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
            
        DROP TRIGGER IF EXISTS update_processing_runs_updated_at ON salesforce_logs.processing_runs;
        CREATE TRIGGER update_processing_runs_updated_at 
            BEFORE UPDATE ON salesforce_logs.processing_runs 
            FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();
        """
        
        await self.execute(create_tables_sql)
        logger.info("Database tables created/verified successfully")