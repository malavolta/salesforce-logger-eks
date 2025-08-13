import asyncio
import structlog
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from prometheus_client import Counter, Histogram, Gauge, Info, Enum
import asyncpg

from src.config.settings import settings

logger = structlog.get_logger()


class ApiMetricsExporter:
    """
    Custom Prometheus metrics exporter for Salesforce API monitoring
    Provides detailed metrics about API calls, response times, and error rates
    """
    
    def __init__(self, db_pool: Optional[asyncpg.Pool] = None):
        self.db_pool = db_pool
        self._setup_metrics()
        self.last_update = datetime.utcnow()
        self.update_interval = 60  # Update metrics every 60 seconds
        
    def _setup_metrics(self):
        """Initialize all Prometheus metrics"""
        
        # API Calls Counter
        self.api_calls_total = Counter(
            'salesforce_api_calls_total',
            'Total number of Salesforce API calls',
            ['organization_id', 'event_type', 'method', 'endpoint', 'status_code', 'success']
        )
        
        # Response Time Histogram
        self.api_response_time = Histogram(
            'salesforce_api_response_time_seconds',
            'Response time of Salesforce API calls in seconds',
            ['organization_id', 'event_type', 'method', 'endpoint'],
            buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 25.0, 50.0, 100.0]
        )
        
        # Error Rate Gauge
        self.api_error_rate = Gauge(
            'salesforce_api_error_rate',
            'Error rate percentage for API calls by endpoint',
            ['organization_id', 'endpoint', 'time_window']
        )
        
        # Request Size Histogram
        self.api_request_size = Histogram(
            'salesforce_api_request_size_bytes',
            'Size of API requests in bytes',
            ['organization_id', 'event_type', 'endpoint'],
            buckets=[100, 500, 1000, 5000, 10000, 50000, 100000, 500000, 1000000]
        )
        
        # Response Size Histogram
        self.api_response_size = Histogram(
            'salesforce_api_response_size_bytes',
            'Size of API responses in bytes',
            ['organization_id', 'event_type', 'endpoint'],
            buckets=[100, 500, 1000, 5000, 10000, 50000, 100000, 500000, 1000000]
        )
        
        # Database Performance
        self.api_db_time = Histogram(
            'salesforce_api_db_time_microseconds',
            'Database time for API calls in microseconds',
            ['organization_id', 'event_type', 'endpoint'],
            buckets=[1000, 5000, 10000, 50000, 100000, 500000, 1000000, 5000000, 10000000]
        )
        
        # CPU Time
        self.api_cpu_time = Histogram(
            'salesforce_api_cpu_time_milliseconds',
            'CPU time for API calls in milliseconds',
            ['organization_id', 'event_type', 'endpoint'],
            buckets=[1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000]
        )
        
        # Active Users
        self.api_active_users = Gauge(
            'salesforce_api_active_users',
            'Number of active users making API calls',
            ['organization_id', 'time_window']
        )
        
        # Top Endpoints
        self.api_endpoint_rank = Gauge(
            'salesforce_api_endpoint_rank',
            'Ranking of API endpoints by call volume',
            ['organization_id', 'endpoint', 'rank']
        )
        
        # Data Transfer
        self.api_data_transfer = Counter(
            'salesforce_api_data_transfer_bytes_total',
            'Total bytes transferred (request + response)',
            ['organization_id', 'event_type', 'endpoint', 'direction']
        )
        
        # Processing Metrics
        self.processing_runs_total = Counter(
            'salesforce_processing_runs_total',
            'Total number of processing runs',
            ['status']
        )
        
        self.processing_duration = Histogram(
            'salesforce_processing_duration_seconds',
            'Duration of processing runs',
            ['status'],
            buckets=[1, 5, 10, 30, 60, 120, 300, 600, 1200, 3600]
        )
        
        self.records_processed_total = Counter(
            'salesforce_records_processed_total',
            'Total number of records processed',
            ['event_type', 'status']
        )
        
        # Health Metrics
        self.last_successful_collection = Gauge(
            'salesforce_last_successful_collection_timestamp',
            'Timestamp of last successful data collection'
        )
        
        self.collection_lag = Gauge(
            'salesforce_collection_lag_minutes',
            'Minutes since last successful collection'
        )
        
        # Event Log File Metrics
        self.event_log_files_processed = Counter(
            'salesforce_event_log_files_processed_total',
            'Total number of event log files processed',
            ['event_type', 'status']
        )
        
        # User Behavior Metrics
        self.api_calls_per_user = Histogram(
            'salesforce_api_calls_per_user',
            'Number of API calls per user',
            ['organization_id', 'time_window'],
            buckets=[1, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000]
        )
        
        # Client Application Metrics
        self.api_calls_by_client = Counter(
            'salesforce_api_calls_by_client_total',
            'API calls grouped by client application',
            ['organization_id', 'client_name', 'connected_app_id']
        )

    async def update_metrics_from_database(self):
        """
        Update all metrics by querying the database
        This should be called periodically to refresh metrics
        """
        if not self.db_pool:
            logger.warning("Database pool not available for metrics update")
            return
            
        try:
            logger.debug("Updating Prometheus metrics from database")
            
            # Update API call metrics
            await self._update_api_call_metrics()
            
            # Update response time metrics
            await self._update_response_time_metrics()
            
            # Update error rate metrics
            await self._update_error_rate_metrics()
            
            # Update user activity metrics
            await self._update_user_activity_metrics()
            
            # Update endpoint ranking metrics
            await self._update_endpoint_ranking_metrics()
            
            # Update processing metrics
            await self._update_processing_metrics()
            
            # Update health metrics
            await self._update_health_metrics()
            
            self.last_update = datetime.utcnow()
            logger.info("Successfully updated Prometheus metrics from database")
            
        except Exception as e:
            logger.error("Failed to update metrics from database", error=str(e))

    async def _update_api_call_metrics(self):
        """Update API call counters and histograms"""
        async with self.db_pool.acquire() as conn:
            # Get API call counts for last hour
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    event_type,
                    method,
                    endpoint_normalized,
                    status_code,
                    is_successful,
                    COUNT(*) as call_count,
                    AVG(response_time_seconds) as avg_response_time,
                    AVG(COALESCE(request_size, 0)) as avg_request_size,
                    AVG(COALESCE(response_size, 0)) as avg_response_size,
                    AVG(COALESCE(db_total_time, 0)) as avg_db_time,
                    AVG(COALESCE(cpu_time, 0)) as avg_cpu_time
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                GROUP BY organization_id, event_type, method, endpoint_normalized, 
                         status_code, is_successful
            """)
            
            for row in rows:
                labels = {
                    'organization_id': row['organization_id'],
                    'event_type': row['event_type'],
                    'method': row['method'] or 'unknown',
                    'endpoint': row['endpoint_normalized'] or 'unknown',
                    'status_code': str(row['status_code']) if row['status_code'] else 'unknown',
                    'success': 'true' if row['is_successful'] else 'false'
                }
                
                # Update counters (increment by count from last update)
                self.api_calls_total.labels(**labels).inc(row['call_count'])
                
                # Update histograms with average values
                if row['avg_response_time']:
                    self.api_response_time.labels(
                        organization_id=labels['organization_id'],
                        event_type=labels['event_type'],
                        method=labels['method'],
                        endpoint=labels['endpoint']
                    ).observe(row['avg_response_time'])
                
                if row['avg_request_size']:
                    self.api_request_size.labels(
                        organization_id=labels['organization_id'],
                        event_type=labels['event_type'],
                        endpoint=labels['endpoint']
                    ).observe(row['avg_request_size'])
                
                if row['avg_response_size']:
                    self.api_response_size.labels(
                        organization_id=labels['organization_id'],
                        event_type=labels['event_type'],
                        endpoint=labels['endpoint']
                    ).observe(row['avg_response_size'])

    async def _update_response_time_metrics(self):
        """Update response time percentile metrics"""
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    endpoint_normalized,
                    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY response_time_seconds) as p50,
                    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds) as p95,
                    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY response_time_seconds) as p99
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                  AND response_time_seconds IS NOT NULL
                GROUP BY organization_id, endpoint_normalized
            """)
            
            # Note: These would typically be separate Gauge metrics for percentiles
            # For now, we'll use the histogram which automatically calculates percentiles

    async def _update_error_rate_metrics(self):
        """Update error rate metrics"""
        async with self.db_pool.acquire() as conn:
            # Calculate error rates for different time windows
            for window, interval in [('1h', '1 hour'), ('24h', '24 hours')]:
                rows = await conn.fetch(f"""
                    SELECT 
                        organization_id,
                        endpoint_normalized,
                        COUNT(*) as total_calls,
                        COUNT(*) FILTER (WHERE NOT is_successful) as failed_calls,
                        ROUND(
                            (COUNT(*) FILTER (WHERE NOT is_successful)::DECIMAL / COUNT(*)) * 100, 2
                        ) as error_rate_percent
                    FROM api_calls 
                    WHERE timestamp >= NOW() - INTERVAL '{interval}'
                    GROUP BY organization_id, endpoint_normalized
                    HAVING COUNT(*) > 0
                """)
                
                for row in rows:
                    self.api_error_rate.labels(
                        organization_id=row['organization_id'],
                        endpoint=row['endpoint_normalized'] or 'unknown',
                        time_window=window
                    ).set(row['error_rate_percent'] or 0)

    async def _update_user_activity_metrics(self):
        """Update user activity metrics"""
        async with self.db_pool.acquire() as conn:
            # Active users in different time windows
            for window, interval in [('1h', '1 hour'), ('24h', '24 hours')]:
                rows = await conn.fetch(f"""
                    SELECT 
                        organization_id,
                        COUNT(DISTINCT user_id) as active_users
                    FROM api_calls 
                    WHERE timestamp >= NOW() - INTERVAL '{interval}'
                    GROUP BY organization_id
                """)
                
                for row in rows:
                    self.api_active_users.labels(
                        organization_id=row['organization_id'],
                        time_window=window
                    ).set(row['active_users'])
            
            # API calls per user distribution
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    user_id,
                    COUNT(*) as call_count
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                GROUP BY organization_id, user_id
            """)
            
            # Update histogram with user call counts
            for row in rows:
                self.api_calls_per_user.labels(
                    organization_id=row['organization_id'],
                    time_window='1h'
                ).observe(row['call_count'])

    async def _update_endpoint_ranking_metrics(self):
        """Update endpoint ranking metrics"""
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    endpoint_normalized,
                    COUNT(*) as call_count,
                    ROW_NUMBER() OVER (PARTITION BY organization_id ORDER BY COUNT(*) DESC) as rank
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '24 hours'
                  AND endpoint_normalized IS NOT NULL
                GROUP BY organization_id, endpoint_normalized
                ORDER BY organization_id, rank
                LIMIT 50
            """)
            
            for row in rows:
                self.api_endpoint_rank.labels(
                    organization_id=row['organization_id'],
                    endpoint=row['endpoint_normalized'],
                    rank=str(row['rank'])
                ).set(row['call_count'])

    async def _update_processing_metrics(self):
        """Update processing run metrics"""
        async with self.db_pool.acquire() as conn:
            # Processing runs summary
            rows = await conn.fetch("""
                SELECT 
                    status,
                    COUNT(*) as run_count,
                    AVG(EXTRACT(EPOCH FROM (completed_at - started_at))) as avg_duration
                FROM processing_runs 
                WHERE started_at >= NOW() - INTERVAL '24 hours'
                GROUP BY status
            """)
            
            for row in rows:
                self.processing_runs_total.labels(status=row['status']).inc(row['run_count'])
                
                if row['avg_duration']:
                    self.processing_duration.labels(status=row['status']).observe(row['avg_duration'])

    async def _update_health_metrics(self):
        """Update health and lag metrics"""
        async with self.db_pool.acquire() as conn:
            # Last successful collection
            row = await conn.fetchrow("""
                SELECT MAX(completed_at) as last_success
                FROM processing_runs 
                WHERE status = 'completed'
            """)
            
            if row and row['last_success']:
                timestamp = row['last_success'].timestamp()
                self.last_successful_collection.set(timestamp)
                
                # Calculate lag in minutes
                lag_minutes = (datetime.utcnow() - row['last_success']).total_seconds() / 60
                self.collection_lag.set(lag_minutes)

    async def record_api_call_real_time(self, api_call):
        """
        Record metrics for a single API call in real-time
        This can be called during processing to update metrics immediately
        """
        try:
            labels = {
                'organization_id': api_call.organization_id,
                'event_type': api_call.event_type,
                'method': api_call.method or 'unknown',
                'endpoint': api_call.get_endpoint_normalized() or 'unknown',
                'status_code': str(api_call.status_code) if api_call.status_code else 'unknown',
                'success': 'true' if api_call.is_successful() else 'false'
            }
            
            # Increment call counter
            self.api_calls_total.labels(**labels).inc()
            
            # Record response time
            response_time = api_call.get_response_time_seconds()
            if response_time:
                self.api_response_time.labels(
                    organization_id=labels['organization_id'],
                    event_type=labels['event_type'],
                    method=labels['method'],
                    endpoint=labels['endpoint']
                ).observe(response_time)
            
            # Record request/response sizes
            if api_call.request_size:
                self.api_request_size.labels(
                    organization_id=labels['organization_id'],
                    event_type=labels['event_type'],
                    endpoint=labels['endpoint']
                ).observe(api_call.request_size)
            
            if api_call.response_size:
                self.api_response_size.labels(
                    organization_id=labels['organization_id'],
                    event_type=labels['event_type'],
                    endpoint=labels['endpoint']
                ).observe(api_call.response_size)
                
        except Exception as e:
            logger.warning("Failed to record real-time metrics", error=str(e))

    async def start_periodic_update(self):
        """Start periodic metric updates"""
        logger.info("Starting periodic metrics updates", interval=self.update_interval)
        
        while True:
            try:
                await self.update_metrics_from_database()
                await asyncio.sleep(self.update_interval)
            except Exception as e:
                logger.error("Error in periodic metrics update", error=str(e))
                await asyncio.sleep(30)  # Shorter retry interval

    def get_metrics_summary(self) -> Dict[str, Any]:
        """Get a summary of current metrics for health checks"""
        return {
            'last_update': self.last_update.isoformat(),
            'update_interval_seconds': self.update_interval,
            'metrics_available': True
        }