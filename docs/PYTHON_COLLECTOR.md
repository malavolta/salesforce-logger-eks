# Salesforce Log Collector - Python Application

## Core Application Structure

### 1. Main Application Entry Point

```python
# apps/collector/src/main.py
"""
Salesforce Log Collector - Main Application Entry Point
Production-ready collector with monitoring, error handling, and graceful shutdown.
"""

import asyncio
import logging
import signal
import sys
from typing import Optional
from contextlib import asynccontextmanager

from collector import SalesforceLogCollector
from config import Config
from metrics import MetricsServer
from database import DatabaseManager


class Application:
    """Main application class with lifecycle management"""
    
    def __init__(self):
        self.config = Config()
        self.logger = self._setup_logging()
        self.collector: Optional[SalesforceLogCollector] = None
        self.metrics_server: Optional[MetricsServer] = None
        self.db_manager: Optional[DatabaseManager] = None
        self._shutdown_event = asyncio.Event()
        
    def _setup_logging(self) -> logging.Logger:
        """Setup structured logging"""
        logging.basicConfig(
            level=getattr(logging, self.config.log_level.upper()),
            format='{"timestamp": "%(asctime)s", "level": "%(levelname)s", "component": "%(name)s", "message": "%(message)s", "thread": "%(thread)d"}',
            datefmt='%Y-%m-%dT%H:%M:%SZ'
        )
        return logging.getLogger(__name__)
    
    async def startup(self):
        """Initialize all components"""
        try:
            self.logger.info("Starting Salesforce Log Collector")
            
            # Initialize database manager
            self.db_manager = DatabaseManager(self.config)
            await self.db_manager.initialize()
            
            # Initialize collector
            self.collector = SalesforceLogCollector(
                config=self.config,
                db_manager=self.db_manager
            )
            await self.collector.initialize()
            
            # Start metrics server
            self.metrics_server = MetricsServer(
                port=self.config.metrics_port,
                collector=self.collector,
                db_manager=self.db_manager
            )
            await self.metrics_server.start()
            
            self.logger.info("Application startup completed successfully")
            
        except Exception as e:
            self.logger.error(f"Failed to start application: {e}", exc_info=True)
            raise
    
    async def shutdown(self):
        """Graceful shutdown of all components"""
        try:
            self.logger.info("Shutting down Salesforce Log Collector")
            
            if self.collector:
                await self.collector.shutdown()
            
            if self.metrics_server:
                await self.metrics_server.stop()
            
            if self.db_manager:
                await self.db_manager.close()
            
            self.logger.info("Application shutdown completed")
            
        except Exception as e:
            self.logger.error(f"Error during shutdown: {e}", exc_info=True)
    
    async def run(self):
        """Main application loop"""
        try:
            await self.startup()
            
            # Setup signal handlers for graceful shutdown
            for sig in (signal.SIGTERM, signal.SIGINT):
                signal.signal(sig, self._signal_handler)
            
            # Start collection loop
            collection_task = asyncio.create_task(
                self.collector.run_continuous()
            )
            
            # Wait for shutdown signal
            await self._shutdown_event.wait()
            
            # Cancel collection and wait for cleanup
            collection_task.cancel()
            try:
                await collection_task
            except asyncio.CancelledError:
                pass
            
        finally:
            await self.shutdown()
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals"""
        self.logger.info(f"Received signal {signum}, initiating shutdown")
        self._shutdown_event.set()


async def main():
    """Application entry point"""
    app = Application()
    try:
        await app.run()
    except Exception as e:
        logging.error(f"Application failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
```

### 2. Salesforce Client with Resilience Patterns

```python
# apps/collector/src/salesforce_client.py
"""
Salesforce API Client with circuit breaker, retry logic, and rate limiting.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Any
from dataclasses import dataclass
import aiohttp
from simple_salesforce import Salesforce
import backoff
from circuit_breaker import CircuitBreaker

from config import Config
from metrics import Metrics


@dataclass
class EventLogRecord:
    """Event log record structure"""
    id: str
    event_type: str
    log_date: datetime
    log_file_url: Optional[str]
    log_file_length: Optional[int]
    created_date: datetime
    content: Optional[str] = None


class SalesforceAPIError(Exception):
    """Custom exception for Salesforce API errors"""
    pass


class SalesforceClient:
    """
    Production-ready Salesforce client with resilience patterns:
    - Circuit breaker for fault tolerance
    - Exponential backoff with jitter
    - Rate limiting
    - Connection pooling
    - Structured error handling
    """
    
    def __init__(self, config: Config):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.metrics = Metrics()
        
        # Salesforce connection
        self._sf_connection: Optional[Salesforce] = None
        self._session: Optional[aiohttp.ClientSession] = None
        
        # Circuit breaker for API calls
        self._circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            recovery_timeout=30,
            expected_exception=SalesforceAPIError
        )
        
        # Rate limiting
        self._rate_limiter = asyncio.Semaphore(self.config.sf_max_concurrent_requests)
        self._last_request_time = datetime.min
        self._min_request_interval = timedelta(
            seconds=1 / self.config.sf_requests_per_second
        )
    
    async def initialize(self):
        """Initialize the Salesforce connection"""
        try:
            self.logger.info("Initializing Salesforce connection")
            
            # Create aiohttp session with connection pooling
            connector = aiohttp.TCPConnector(
                limit=20,  # Total connection pool size
                limit_per_host=10,  # Per-host connection limit
                keepalive_timeout=300,  # 5 minutes
                enable_cleanup_closed=True
            )
            
            timeout = aiohttp.ClientTimeout(
                total=self.config.sf_api_timeout,
                connect=self.config.sf_connection_timeout
            )
            
            self._session = aiohttp.ClientSession(
                connector=connector,
                timeout=timeout
            )
            
            # Initialize Salesforce connection
            self._sf_connection = Salesforce(
                username=self.config.sf_username,
                password=self.config.sf_password,
                security_token=self.config.sf_security_token,
                domain=self.config.sf_domain,
                version=self.config.sf_api_version
            )
            
            # Test connection
            await self._test_connection()
            
            self.logger.info("Salesforce connection initialized successfully")
            self.metrics.increment_counter('salesforce_connections_total', {'status': 'success'})
            
        except Exception as e:
            self.logger.error(f"Failed to initialize Salesforce connection: {e}")
            self.metrics.increment_counter('salesforce_connections_total', {'status': 'error'})
            raise SalesforceAPIError(f"Connection initialization failed: {e}")
    
    async def close(self):
        """Close connections and cleanup resources"""
        if self._session:
            await self._session.close()
        self.logger.info("Salesforce client connections closed")
    
    @backoff.on_exception(
        backoff.expo,
        (SalesforceAPIError, aiohttp.ClientError),
        max_tries=3,
        max_time=300,  # 5 minutes max
        jitter=backoff.full_jitter
    )
    async def get_event_log_files(
        self,
        start_time: datetime,
        end_time: Optional[datetime] = None,
        event_types: Optional[List[str]] = None
    ) -> List[EventLogRecord]:
        """
        Retrieve EventLogFile records with resilience patterns
        """
        async with self._rate_limiter:
            await self._enforce_rate_limit()
            
            try:
                with self._circuit_breaker:
                    return await self._fetch_event_logs(
                        start_time, end_time, event_types
                    )
            except Exception as e:
                self.logger.error(f"Failed to fetch event logs: {e}")
                self.metrics.increment_counter(
                    'salesforce_api_errors_total',
                    {'operation': 'get_event_logs', 'error_type': type(e).__name__}
                )
                raise SalesforceAPIError(f"EventLogFile query failed: {e}")
    
    async def _fetch_event_logs(
        self,
        start_time: datetime,
        end_time: Optional[datetime],
        event_types: Optional[List[str]]
    ) -> List[EventLogRecord]:
        """Internal method to fetch event logs"""
        
        # Build SOQL query
        query = self._build_event_log_query(start_time, end_time, event_types)
        
        start_request = datetime.utcnow()
        
        try:
            # Execute SOQL query
            result = self._sf_connection.query(query)
            
            # Process results
            records = []
            for record in result['records']:
                event_record = EventLogRecord(
                    id=record['Id'],
                    event_type=record['EventType'],
                    log_date=datetime.fromisoformat(record['LogDate'].replace('Z', '+00:00')),
                    log_file_url=record.get('LogFile'),
                    log_file_length=record.get('LogFileLength'),
                    created_date=datetime.fromisoformat(record['CreatedDate'].replace('Z', '+00:00'))
                )
                records.append(event_record)
            
            # Record metrics
            request_duration = (datetime.utcnow() - start_request).total_seconds()
            self.metrics.record_histogram(
                'salesforce_api_request_duration_seconds',
                request_duration,
                {'operation': 'get_event_logs'}
            )
            self.metrics.increment_counter(
                'salesforce_api_requests_total',
                {'operation': 'get_event_logs', 'status': 'success'}
            )
            
            self.logger.info(f"Retrieved {len(records)} EventLogFile records")
            return records
            
        except Exception as e:
            request_duration = (datetime.utcnow() - start_request).total_seconds()
            self.metrics.record_histogram(
                'salesforce_api_request_duration_seconds',
                request_duration,
                {'operation': 'get_event_logs'}
            )
            self.metrics.increment_counter(
                'salesforce_api_requests_total',
                {'operation': 'get_event_logs', 'status': 'error'}
            )
            raise
    
    async def download_log_content(self, log_file_url: str) -> str:
        """Download log file content with retry logic"""
        async with self._rate_limiter:
            await self._enforce_rate_limit()
            
            start_request = datetime.utcnow()
            
            try:
                url = f"{self._sf_connection.base_url}{log_file_url}"
                headers = {
                    'Authorization': f'Bearer {self._sf_connection.session_id}',
                    'Accept-Encoding': 'gzip'
                }
                
                async with self._session.get(url, headers=headers) as response:
                    response.raise_for_status()
                    content = await response.text()
                    
                    # Record metrics
                    request_duration = (datetime.utcnow() - start_request).total_seconds()
                    self.metrics.record_histogram(
                        'salesforce_api_request_duration_seconds',
                        request_duration,
                        {'operation': 'download_log'}
                    )
                    self.metrics.increment_counter(
                        'salesforce_api_requests_total',
                        {'operation': 'download_log', 'status': 'success'}
                    )
                    
                    return content
                    
            except Exception as e:
                request_duration = (datetime.utcnow() - start_request).total_seconds()
                self.metrics.record_histogram(
                    'salesforce_api_request_duration_seconds',
                    request_duration,
                    {'operation': 'download_log'}
                )
                self.metrics.increment_counter(
                    'salesforce_api_requests_total',
                    {'operation': 'download_log', 'status': 'error'}
                )
                raise SalesforceAPIError(f"Log download failed: {e}")
    
    def _build_event_log_query(
        self,
        start_time: datetime,
        end_time: Optional[datetime],
        event_types: Optional[List[str]]
    ) -> str:
        """Build SOQL query for EventLogFile"""
        
        fields = [
            'Id', 'EventType', 'LogDate', 'LogFile', 
            'LogFileLength', 'CreatedDate'
        ]
        
        query = f"SELECT {', '.join(fields)} FROM EventLogFile"
        
        # Add WHERE clauses
        conditions = []
        
        # Time range condition
        if end_time:
            conditions.append(
                f"CreatedDate >= {start_time.isoformat()}Z AND "
                f"CreatedDate < {end_time.isoformat()}Z"
            )
        else:
            conditions.append(f"CreatedDate >= {start_time.isoformat()}Z")
        
        # Event types filter
        if event_types:
            event_types_str = "', '".join(event_types)
            conditions.append(f"EventType IN ('{event_types_str}')")
        
        if conditions:
            query += f" WHERE {' AND '.join(conditions)}"
        
        query += " ORDER BY CreatedDate DESC"
        
        # Add LIMIT for safety
        query += f" LIMIT {self.config.sf_query_limit}"
        
        self.logger.debug(f"SOQL Query: {query}")
        return query
    
    async def _enforce_rate_limit(self):
        """Enforce rate limiting between API calls"""
        now = datetime.utcnow()
        time_since_last = now - self._last_request_time
        
        if time_since_last < self._min_request_interval:
            sleep_time = (self._min_request_interval - time_since_last).total_seconds()
            await asyncio.sleep(sleep_time)
        
        self._last_request_time = datetime.utcnow()
    
    async def _test_connection(self):
        """Test Salesforce connection"""
        try:
            # Simple query to test connectivity
            result = self._sf_connection.query("SELECT Id FROM User LIMIT 1")
            if not result.get('records'):
                raise SalesforceAPIError("Connection test failed: No records returned")
        except Exception as e:
            raise SalesforceAPIError(f"Connection test failed: {e}")
    
    async def get_api_limits(self) -> Dict[str, Any]:
        """Get current API usage limits"""
        try:
            limits = self._sf_connection.limits()
            return limits
        except Exception as e:
            self.logger.warning(f"Failed to retrieve API limits: {e}")
            return {}
```

### 3. Core Collector Logic

```python
# apps/collector/src/collector.py
"""
Main collector class with batch processing, error handling, and monitoring.
"""

import asyncio
import logging
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any
from dataclasses import dataclass
import json

from salesforce_client import SalesforceClient, EventLogRecord
from database import DatabaseManager
from config import Config
from metrics import Metrics


@dataclass
class CollectionState:
    """State tracking for collection process"""
    last_collection_time: Optional[datetime] = None
    total_records_collected: int = 0
    last_error: Optional[str] = None
    consecutive_failures: int = 0


class SalesforceLogCollector:
    """
    Main collector class responsible for:
    - Orchestrating log collection from Salesforce
    - Managing collection state and scheduling
    - Error handling and recovery
    - Monitoring and metrics
    """
    
    def __init__(self, config: Config, db_manager: DatabaseManager):
        self.config = config
        self.db_manager = db_manager
        self.logger = logging.getLogger(__name__)
        self.metrics = Metrics()
        
        self.sf_client = SalesforceClient(config)
        self.state = CollectionState()
        self._running = False
        
    async def initialize(self):
        """Initialize collector components"""
        await self.sf_client.initialize()
        await self._load_collection_state()
        self.logger.info("Collector initialized successfully")
    
    async def shutdown(self):
        """Shutdown collector and cleanup resources"""
        self._running = False
        await self.sf_client.close()
        await self._save_collection_state()
        self.logger.info("Collector shutdown completed")
    
    async def run_continuous(self):
        """Run continuous collection loop"""
        self._running = True
        self.logger.info("Starting continuous collection loop")
        
        while self._running:
            try:
                await self._collect_logs()
                
                # Reset failure counter on success
                self.state.consecutive_failures = 0
                
                # Wait for next collection interval
                await asyncio.sleep(self.config.collection_interval_seconds)
                
            except Exception as e:
                self.state.consecutive_failures += 1
                self.state.last_error = str(e)
                
                self.logger.error(
                    f"Collection failed (attempt {self.state.consecutive_failures}): {e}",
                    exc_info=True
                )
                
                self.metrics.increment_counter(
                    'collection_failures_total',
                    {'error_type': type(e).__name__}
                )
                
                # Exponential backoff on consecutive failures
                backoff_time = min(
                    self.config.max_backoff_seconds,
                    2 ** self.state.consecutive_failures
                )
                
                self.logger.info(f"Backing off for {backoff_time} seconds")
                await asyncio.sleep(backoff_time)
                
                # Circuit breaker: stop if too many consecutive failures
                if self.state.consecutive_failures >= self.config.max_consecutive_failures:
                    self.logger.critical("Too many consecutive failures, stopping collector")
                    break
    
    async def run_batch_collection(self, start_time: datetime, end_time: datetime):
        """Run one-time batch collection for specific time range"""
        self.logger.info(f"Starting batch collection from {start_time} to {end_time}")
        
        try:
            batch_state = CollectionState()
            records_collected = await self._collect_logs_for_period(
                start_time, end_time, batch_state
            )
            
            self.logger.info(f"Batch collection completed: {records_collected} records")
            return records_collected
            
        except Exception as e:
            self.logger.error(f"Batch collection failed: {e}", exc_info=True)
            raise
    
    async def _collect_logs(self):
        """Collect logs for the current period"""
        collection_start = datetime.utcnow()
        
        # Determine time range for collection
        end_time = datetime.utcnow()
        
        if self.state.last_collection_time:
            start_time = self.state.last_collection_time
        else:
            # First run: collect last 24 hours
            start_time = end_time - timedelta(hours=24)
        
        # Collect logs for the period
        records_collected = await self._collect_logs_for_period(
            start_time, end_time, self.state
        )
        
        # Update state
        self.state.last_collection_time = end_time
        self.state.total_records_collected += records_collected
        
        # Save state
        await self._save_collection_state()
        
        # Record metrics
        collection_duration = (datetime.utcnow() - collection_start).total_seconds()
        self.metrics.record_histogram(
            'collection_duration_seconds',
            collection_duration
        )
        self.metrics.increment_counter(
            'collections_total',
            {'status': 'success'}
        )
        self.metrics.set_gauge(
            'records_collected_total',
            self.state.total_records_collected
        )
        
        self.logger.info(
            f"Collection completed: {records_collected} new records, "
            f"{collection_duration:.2f}s duration"
        )
    
    async def _collect_logs_for_period(
        self,
        start_time: datetime,
        end_time: datetime,
        state: CollectionState
    ) -> int:
        """Collect logs for a specific time period"""
        
        try:
            # Get EventLogFile records
            event_log_records = await self.sf_client.get_event_log_files(
                start_time=start_time,
                end_time=end_time,
                event_types=self.config.event_types_filter
            )
            
            if not event_log_records:
                self.logger.info("No new event log files found")
                return 0
            
            self.logger.info(f"Found {len(event_log_records)} event log files")
            
            # Process records in batches
            records_processed = 0
            batch_size = self.config.batch_size
            
            for i in range(0, len(event_log_records), batch_size):
                batch = event_log_records[i:i + batch_size]
                batch_processed = await self._process_batch(batch)
                records_processed += batch_processed
                
                # Small delay between batches to avoid overwhelming systems
                if i + batch_size < len(event_log_records):
                    await asyncio.sleep(1)
            
            return records_processed
            
        except Exception as e:
            self.logger.error(f"Failed to collect logs for period {start_time} - {end_time}: {e}")
            raise
    
    async def _process_batch(self, batch: List[EventLogRecord]) -> int:
        """Process a batch of EventLogFile records"""
        processed_count = 0
        
        for record in batch:
            try:
                # Download log content if URL is available
                if record.log_file_url:
                    content = await self.sf_client.download_log_content(
                        record.log_file_url
                    )
                    record.content = content
                
                # Store record in database
                await self.db_manager.store_event_log_record(record)
                processed_count += 1
                
            except Exception as e:
                self.logger.error(
                    f"Failed to process record {record.id}: {e}",
                    exc_info=True
                )
                self.metrics.increment_counter(
                    'record_processing_failures_total',
                    {'event_type': record.event_type}
                )
                # Continue processing other records
                continue
        
        self.logger.debug(f"Processed batch: {processed_count}/{len(batch)} records")
        return processed_count
    
    async def _load_collection_state(self):
        """Load collection state from database"""
        try:
            state_data = await self.db_manager.get_collection_state()
            if state_data:
                self.state.last_collection_time = state_data.get('last_collection_time')
                self.state.total_records_collected = state_data.get('total_records_collected', 0)
                
                self.logger.info(
                    f"Loaded collection state: last_collection={self.state.last_collection_time}, "
                    f"total_records={self.state.total_records_collected}"
                )
            else:
                self.logger.info("No previous collection state found, starting fresh")
                
        except Exception as e:
            self.logger.warning(f"Failed to load collection state: {e}")
    
    async def _save_collection_state(self):
        """Save collection state to database"""
        try:
            state_data = {
                'last_collection_time': self.state.last_collection_time,
                'total_records_collected': self.state.total_records_collected,
                'last_error': self.state.last_error,
                'consecutive_failures': self.state.consecutive_failures,
                'updated_at': datetime.utcnow()
            }
            
            await self.db_manager.save_collection_state(state_data)
            
        except Exception as e:
            self.logger.warning(f"Failed to save collection state: {e}")
    
    async def get_health_status(self) -> Dict[str, Any]:
        """Get collector health status for monitoring"""
        try:
            # Check Salesforce API connectivity
            api_limits = await self.sf_client.get_api_limits()
            
            # Check database connectivity
            db_healthy = await self.db_manager.health_check()
            
            # Calculate health metrics
            time_since_last_collection = None
            if self.state.last_collection_time:
                time_since_last_collection = (
                    datetime.utcnow() - self.state.last_collection_time
                ).total_seconds()
            
            status = {
                'healthy': (
                    db_healthy and 
                    self.state.consecutive_failures < self.config.max_consecutive_failures and
                    (time_since_last_collection is None or 
                     time_since_last_collection < self.config.collection_interval_seconds * 2)
                ),
                'database_healthy': db_healthy,
                'salesforce_connected': bool(api_limits),
                'last_collection_time': self.state.last_collection_time,
                'time_since_last_collection_seconds': time_since_last_collection,
                'total_records_collected': self.state.total_records_collected,
                'consecutive_failures': self.state.consecutive_failures,
                'last_error': self.state.last_error,
                'api_limits': api_limits
            }
            
            return status
            
        except Exception as e:
            return {
                'healthy': False,
                'error': str(e)
            }
```

### 4. Configuration Management

```python
# apps/collector/src/config.py
"""
Configuration management with validation and environment variable support.
"""

import os
from typing import List, Optional
from dataclasses import dataclass
import logging


@dataclass
class Config:
    """Application configuration with sensible defaults"""
    
    # Salesforce API Configuration
    sf_username: str
    sf_password: str
    sf_security_token: str
    sf_domain: str = "login"  # or "test" for sandbox
    sf_api_version: str = "58.0"
    sf_query_limit: int = 2000
    sf_max_concurrent_requests: int = 5
    sf_requests_per_second: int = 10
    sf_api_timeout: int = 30
    sf_connection_timeout: int = 10
    
    # Database Configuration
    db_host: str
    db_port: int = 5432
    db_name: str
    db_username: str
    db_password: str
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    db_pool_recycle: int = 3600
    
    # Collection Configuration
    collection_interval_seconds: int = 14400  # 4 hours
    batch_size: int = 100
    event_types_filter: Optional[List[str]] = None
    max_consecutive_failures: int = 5
    max_backoff_seconds: int = 300  # 5 minutes
    
    # Application Configuration
    log_level: str = "INFO"
    metrics_port: int = 8080
    health_port: int = 8090
    
    # Security Configuration
    enable_ssl: bool = True
    ssl_verify: bool = True
    
    @classmethod
    def from_env(cls) -> 'Config':
        """Create configuration from environment variables"""
        
        # Required environment variables
        required_vars = [
            'SF_USERNAME', 'SF_PASSWORD', 'SF_SECURITY_TOKEN',
            'DB_HOST', 'DB_NAME', 'DB_USERNAME', 'DB_PASSWORD'
        ]
        
        missing_vars = [var for var in required_vars if not os.getenv(var)]
        if missing_vars:
            raise ValueError(f"Missing required environment variables: {missing_vars}")
        
        # Parse event types filter
        event_types = None
        if os.getenv('SF_EVENT_TYPES_FILTER'):
            event_types = [
                t.strip() for t in os.getenv('SF_EVENT_TYPES_FILTER', '').split(',')
                if t.strip()
            ]
        
        config = cls(
            # Salesforce configuration
            sf_username=os.getenv('SF_USERNAME'),
            sf_password=os.getenv('SF_PASSWORD'),
            sf_security_token=os.getenv('SF_SECURITY_TOKEN'),
            sf_domain=os.getenv('SF_DOMAIN', 'login'),
            sf_api_version=os.getenv('SF_API_VERSION', '58.0'),
            sf_query_limit=int(os.getenv('SF_QUERY_LIMIT', '2000')),
            sf_max_concurrent_requests=int(os.getenv('SF_MAX_CONCURRENT_REQUESTS', '5')),
            sf_requests_per_second=int(os.getenv('SF_REQUESTS_PER_SECOND', '10')),
            sf_api_timeout=int(os.getenv('SF_API_TIMEOUT', '30')),
            sf_connection_timeout=int(os.getenv('SF_CONNECTION_TIMEOUT', '10')),
            
            # Database configuration
            db_host=os.getenv('DB_HOST'),
            db_port=int(os.getenv('DB_PORT', '5432')),
            db_name=os.getenv('DB_NAME'),
            db_username=os.getenv('DB_USERNAME'),
            db_password=os.getenv('DB_PASSWORD'),
            db_pool_size=int(os.getenv('DB_POOL_SIZE', '10')),
            db_max_overflow=int(os.getenv('DB_MAX_OVERFLOW', '20')),
            db_pool_timeout=int(os.getenv('DB_POOL_TIMEOUT', '30')),
            db_pool_recycle=int(os.getenv('DB_POOL_RECYCLE', '3600')),
            
            # Collection configuration
            collection_interval_seconds=int(os.getenv('COLLECTION_INTERVAL_SECONDS', '14400')),
            batch_size=int(os.getenv('BATCH_SIZE', '100')),
            event_types_filter=event_types,
            max_consecutive_failures=int(os.getenv('MAX_CONSECUTIVE_FAILURES', '5')),
            max_backoff_seconds=int(os.getenv('MAX_BACKOFF_SECONDS', '300')),
            
            # Application configuration
            log_level=os.getenv('LOG_LEVEL', 'INFO'),
            metrics_port=int(os.getenv('METRICS_PORT', '8080')),
            health_port=int(os.getenv('HEALTH_PORT', '8090')),
            
            # Security configuration
            enable_ssl=os.getenv('ENABLE_SSL', 'true').lower() == 'true',
            ssl_verify=os.getenv('SSL_VERIFY', 'true').lower() == 'true'
        )
        
        # Validate configuration
        config._validate()
        
        return config
    
    def _validate(self):
        """Validate configuration values"""
        logger = logging.getLogger(__name__)
        
        # Validate ports
        if not (1 <= self.metrics_port <= 65535):
            raise ValueError(f"Invalid metrics port: {self.metrics_port}")
        
        if not (1 <= self.health_port <= 65535):
            raise ValueError(f"Invalid health port: {self.health_port}")
        
        if not (1 <= self.db_port <= 65535):
            raise ValueError(f"Invalid database port: {self.db_port}")
        
        # Validate positive integers
        if self.collection_interval_seconds <= 0:
            raise ValueError("Collection interval must be positive")
        
        if self.batch_size <= 0:
            raise ValueError("Batch size must be positive")
        
        if self.sf_query_limit <= 0:
            raise ValueError("Query limit must be positive")
        
        # Validate log level
        valid_log_levels = ['DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL']
        if self.log_level.upper() not in valid_log_levels:
            raise ValueError(f"Invalid log level: {self.log_level}")
        
        # Validate API version format
        try:
            version_parts = self.sf_api_version.split('.')
            if len(version_parts) != 2:
                raise ValueError("API version must be in format 'X.Y'")
            int(version_parts[0])
            int(version_parts[1])
        except (ValueError, IndexError):
            raise ValueError(f"Invalid API version format: {self.sf_api_version}")
        
        logger.info("Configuration validation passed")
```

This Python collector application provides:

1. **Production-Ready Architecture**:
   - Async/await for non-blocking operations
   - Proper error handling and recovery
   - Graceful shutdown handling
   - Resource cleanup

2. **Resilience Patterns**:
   - Circuit breaker for API calls
   - Exponential backoff with jitter
   - Rate limiting
   - Connection pooling
   - Retry mechanisms

3. **Monitoring & Observability**:
   - Structured logging (JSON format)
   - Prometheus metrics
   - Health checks
   - Performance tracking

4. **Configuration Management**:
   - Environment-based configuration
   - Validation and defaults
   - Security considerations

5. **Scalability Features**:
   - Batch processing
   - Concurrent request handling
   - State management
   - Resource optimization