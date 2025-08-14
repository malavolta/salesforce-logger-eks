"""
Enhanced Prometheus Metrics Exporter with Business Metrics and SLA Monitoring
Provides comprehensive monitoring for Salesforce API usage patterns and business intelligence
"""
import asyncio
import structlog
import json
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timedelta
from prometheus_client import (
    Counter, Histogram, Gauge, Info, Enum, Summary,
    CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
)
import asyncpg
from dataclasses import dataclass
from enum import Enum as PyEnum

from src.config.settings import settings

logger = structlog.get_logger()


class SLAStatus(PyEnum):
    """SLA compliance status"""
    HEALTHY = "healthy"
    WARNING = "warning"
    CRITICAL = "critical"
    UNKNOWN = "unknown"


@dataclass
class SLAThresholds:
    """SLA threshold definitions"""
    availability_percent: float = 99.9
    response_time_p95_ms: float = 1000.0
    response_time_p99_ms: float = 2500.0
    error_rate_percent: float = 1.0
    data_freshness_minutes: float = 15.0


class EnhancedMetricsExporter:
    """
    Enhanced Prometheus metrics exporter with business intelligence and SLA monitoring
    """
    
    def __init__(self, db_pool: Optional[asyncpg.Pool] = None, custom_registry: Optional[CollectorRegistry] = None):
        self.db_pool = db_pool
        self.registry = custom_registry or CollectorRegistry()
        self.sla_thresholds = SLAThresholds()
        self._setup_enhanced_metrics()
        self.last_update = datetime.utcnow()
        self.update_interval = 30  # More frequent updates for SLA monitoring
        self._running = False
        
    def _setup_enhanced_metrics(self):
        """Initialize enhanced Prometheus metrics with business focus"""
        
        # === SLA and Service Level Metrics ===
        self.sla_availability = Gauge(
            'salesforce_sla_availability_percent',
            'Service availability percentage',
            ['organization_id', 'service', 'time_window'],
            registry=self.registry
        )
        
        self.sla_response_time_p95 = Gauge(
            'salesforce_sla_response_time_p95_milliseconds',
            '95th percentile response time in milliseconds',
            ['organization_id', 'service', 'endpoint'],
            registry=self.registry
        )
        
        self.sla_response_time_p99 = Gauge(
            'salesforce_sla_response_time_p99_milliseconds',
            '99th percentile response time in milliseconds',
            ['organization_id', 'service', 'endpoint'],
            registry=self.registry
        )
        
        self.sla_error_rate = Gauge(
            'salesforce_sla_error_rate_percent',
            'Service error rate percentage',
            ['organization_id', 'service', 'time_window'],
            registry=self.registry
        )
        
        self.sla_compliance_status = Enum(
            'salesforce_sla_compliance_status',
            'SLA compliance status',
            ['organization_id', 'service', 'metric_type'],
            states=['healthy', 'warning', 'critical', 'unknown'],
            registry=self.registry
        )
        
        # === Business Intelligence Metrics ===
        self.business_api_calls_rate = Gauge(
            'salesforce_business_api_calls_per_minute',
            'Business API calls per minute',
            ['organization_id', 'api_category', 'user_type'],
            registry=self.registry
        )
        
        self.business_data_volume = Gauge(
            'salesforce_business_data_volume_mb_per_hour',
            'Data volume processed in MB per hour',
            ['organization_id', 'data_type', 'direction'],
            registry=self.registry
        )
        
        self.business_user_activity = Gauge(
            'salesforce_business_active_users',
            'Number of active users by category',
            ['organization_id', 'user_type', 'activity_level', 'time_window'],
            registry=self.registry
        )
        
        self.business_api_adoption = Gauge(
            'salesforce_business_api_adoption_percent',
            'API adoption percentage by feature',
            ['organization_id', 'api_feature', 'user_segment'],
            registry=self.registry
        )
        
        # === Performance and Capacity Metrics ===
        self.performance_throughput = Gauge(
            'salesforce_performance_throughput_ops_per_second',
            'Operations per second by service',
            ['organization_id', 'service_type', 'operation'],
            registry=self.registry
        )
        
        self.performance_capacity_utilization = Gauge(
            'salesforce_performance_capacity_utilization_percent',
            'Capacity utilization percentage',
            ['organization_id', 'resource_type', 'limit_type'],
            registry=self.registry
        )
        
        self.performance_queue_depth = Gauge(
            'salesforce_performance_queue_depth',
            'Processing queue depth',
            ['organization_id', 'queue_type', 'priority'],
            registry=self.registry
        )
        
        # === Cost and Resource Optimization ===
        self.cost_api_calls_by_price_tier = Counter(
            'salesforce_cost_api_calls_by_price_tier_total',
            'API calls grouped by pricing tier',
            ['organization_id', 'price_tier', 'api_type'],
            registry=self.registry
        )
        
        self.cost_estimated_monthly = Gauge(
            'salesforce_cost_estimated_monthly_dollars',
            'Estimated monthly cost in dollars',
            ['organization_id', 'cost_category'],
            registry=self.registry
        )
        
        # === Security and Compliance Metrics ===
        self.security_failed_authentications = Counter(
            'salesforce_security_failed_authentications_total',
            'Failed authentication attempts',
            ['organization_id', 'source_ip', 'user_type'],
            registry=self.registry
        )
        
        self.security_suspicious_activity = Counter(
            'salesforce_security_suspicious_activity_total',
            'Suspicious activity events',
            ['organization_id', 'activity_type', 'severity'],
            registry=self.registry
        )
        
        self.compliance_audit_events = Counter(
            'salesforce_compliance_audit_events_total',
            'Compliance audit events',
            ['organization_id', 'event_type', 'compliance_framework'],
            registry=self.registry
        )
        
        # === Data Quality and Monitoring ===
        self.data_quality_completeness = Gauge(
            'salesforce_data_quality_completeness_percent',
            'Data completeness percentage',
            ['organization_id', 'data_source', 'field_group'],
            registry=self.registry
        )
        
        self.data_freshness_lag = Gauge(
            'salesforce_data_freshness_lag_minutes',
            'Data freshness lag in minutes',
            ['organization_id', 'data_source', 'processing_stage'],
            registry=self.registry
        )
        
        self.data_processing_errors = Counter(
            'salesforce_data_processing_errors_total',
            'Data processing errors',
            ['organization_id', 'error_type', 'severity', 'data_source'],
            registry=self.registry
        )
        
        # Additional Data Quality Metrics
        self.data_completeness_percentage = Gauge(
            'salesforce_data_completeness_percentage',
            'Percentage of non-null fields in records',
            ['organization_id', 'event_type', 'field_name'],
            registry=self.registry
        )
        
        self.data_volume_anomaly_score = Gauge(
            'salesforce_data_volume_anomaly_score',
            'Data volume anomaly score (0-1, higher = more anomalous)',
            ['organization_id', 'event_type', 'time_window'],
            registry=self.registry
        )
        
        self.processing_success_rate = Gauge(
            'salesforce_processing_success_rate',
            'Processing success rate percentage',
            ['organization_id', 'pipeline_stage', 'time_window'],
            registry=self.registry
        )
        
        self.duplicate_records_total = Counter(
            'salesforce_duplicate_records_total',
            'Total number of duplicate records detected',
            ['organization_id', 'event_type', 'duplicate_type'],
            registry=self.registry
        )
        
        self.schema_validation_failures_total = Counter(
            'salesforce_schema_validation_failures_total',
            'Total number of schema validation failures',
            ['organization_id', 'event_type', 'validation_rule'],
            registry=self.registry
        )
        
        self.data_quality_score = Gauge(
            'salesforce_data_quality_score',
            'Overall data quality score (0-1)',
            ['organization_id', 'metric_type'],
            registry=self.registry
        )
        
        self.records_baseline_hourly = Gauge(
            'salesforce_records_baseline_hourly',
            'Baseline hourly record count for anomaly detection',
            ['organization_id', 'event_type'],
            registry=self.registry
        )
        
        self.records_baseline_5min = Gauge(
            'salesforce_records_baseline_5min',
            'Baseline 5-minute record count for anomaly detection',
            ['organization_id', 'event_type'],
            registry=self.registry
        )
        
        self.uptime_percentage_24h = Gauge(
            'salesforce_uptime_percentage_24h',
            'System uptime percentage over 24 hours',
            ['organization_id', 'service_component'],
            registry=self.registry
        )
        
        # Circuit Breaker Metrics
        self.circuit_breaker_state = Gauge(
            'circuit_breaker_state',
            'Circuit breaker state (0=closed, 1=open, 2=half-open)',
            ['service', 'circuit_name'],
            registry=self.registry
        )
        
        # === User Experience Metrics ===
        self.ux_page_load_time = Histogram(
            'salesforce_ux_page_load_time_seconds',
            'Page load times from user perspective',
            ['organization_id', 'page_type', 'user_segment'],
            buckets=[0.1, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 30.0],
            registry=self.registry
        )
        
        self.ux_feature_usage = Counter(
            'salesforce_ux_feature_usage_total',
            'Feature usage by users',
            ['organization_id', 'feature_name', 'user_segment', 'success'],
            registry=self.registry
        )
        
        # === Integration Health Metrics ===
        self.integration_health_score = Gauge(
            'salesforce_integration_health_score',
            'Integration health score (0-100)',
            ['organization_id', 'integration_name', 'component'],
            registry=self.registry
        )
        
        self.integration_sync_lag = Gauge(
            'salesforce_integration_sync_lag_minutes',
            'Integration synchronization lag in minutes',
            ['organization_id', 'integration_name', 'direction'],
            registry=self.registry
        )
        
        # === Custom Business Metrics ===
        self.custom_business_kpi = Gauge(
            'salesforce_custom_business_kpi_value',
            'Custom business KPI values',
            ['organization_id', 'kpi_name', 'dimension', 'unit'],
            registry=self.registry
        )
        
        # === System Health and Operations ===
        self.ops_collection_success_rate = Gauge(
            'salesforce_ops_collection_success_rate_percent',
            'Data collection success rate',
            ['organization_id', 'collector_type', 'time_window'],
            registry=self.registry
        )
        
        self.ops_processing_backlog = Gauge(
            'salesforce_ops_processing_backlog_items',
            'Number of items in processing backlog',
            ['organization_id', 'processing_type', 'priority'],
            registry=self.registry
        )
        
        self.ops_resource_utilization = Gauge(
            'salesforce_ops_resource_utilization_percent',
            'Resource utilization percentage',
            ['resource_type', 'instance', 'metric'],
            registry=self.registry
        )
        
        # === Alerting and Notifications ===
        self.alerting_active_alerts = Gauge(
            'salesforce_alerting_active_alerts',
            'Number of active alerts',
            ['organization_id', 'severity', 'category'],
            registry=self.registry
        )
        
        self.alerting_notification_success = Counter(
            'salesforce_alerting_notification_success_total',
            'Successful alert notifications',
            ['organization_id', 'channel', 'alert_type'],
            registry=self.registry
        )

    async def update_enhanced_metrics(self):
        """Update all enhanced metrics from database"""
        if not self.db_pool:
            logger.warning("Database pool not available for enhanced metrics update")
            return
            
        try:
            logger.debug("Updating enhanced Prometheus metrics")
            
            # Update all metric categories
            await asyncio.gather(
                self._update_sla_metrics(),
                self._update_business_intelligence_metrics(),
                self._update_performance_metrics(),
                self._update_security_metrics(),
                self._update_data_quality_metrics(),
                self._update_user_experience_metrics(),
                self._update_integration_health_metrics(),
                self._update_operational_metrics(),
                return_exceptions=True
            )
            
            self.last_update = datetime.utcnow()
            logger.info("Successfully updated enhanced Prometheus metrics")
            
        except Exception as e:
            logger.error("Failed to update enhanced metrics", error=str(e))

    async def _update_sla_metrics(self):
        """Update SLA monitoring metrics"""
        async with self.db_pool.acquire() as conn:
            # SLA Availability
            for window, interval in [('1h', '1 hour'), ('24h', '24 hours'), ('7d', '7 days')]:
                rows = await conn.fetch(f"""
                    SELECT 
                        organization_id,
                        'api' as service,
                        COUNT(*) as total_calls,
                        COUNT(*) FILTER (WHERE is_successful) as successful_calls,
                        ROUND((COUNT(*) FILTER (WHERE is_successful)::DECIMAL / COUNT(*)) * 100, 2) as availability_percent
                    FROM api_calls 
                    WHERE timestamp >= NOW() - INTERVAL '{interval}'
                    GROUP BY organization_id
                    HAVING COUNT(*) > 0
                """)
                
                for row in rows:
                    availability = row['availability_percent'] or 0
                    self.sla_availability.labels(
                        organization_id=row['organization_id'],
                        service=row['service'],
                        time_window=window
                    ).set(availability)
                    
                    # Set compliance status
                    if availability >= self.sla_thresholds.availability_percent:
                        status = SLAStatus.HEALTHY.value
                    elif availability >= self.sla_thresholds.availability_percent - 1.0:
                        status = SLAStatus.WARNING.value
                    else:
                        status = SLAStatus.CRITICAL.value
                        
                    self.sla_compliance_status.labels(
                        organization_id=row['organization_id'],
                        service=row['service'],
                        metric_type='availability'
                    ).state(status)
            
            # SLA Response Times
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    'api' as service,
                    endpoint_normalized,
                    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p95_ms,
                    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p99_ms
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                  AND response_time_seconds IS NOT NULL
                  AND endpoint_normalized IS NOT NULL
                GROUP BY organization_id, endpoint_normalized
            """)
            
            for row in rows:
                p95_ms = row['p95_ms'] or 0
                p99_ms = row['p99_ms'] or 0
                
                self.sla_response_time_p95.labels(
                    organization_id=row['organization_id'],
                    service=row['service'],
                    endpoint=row['endpoint_normalized']
                ).set(p95_ms)
                
                self.sla_response_time_p99.labels(
                    organization_id=row['organization_id'],
                    service=row['service'],
                    endpoint=row['endpoint_normalized']
                ).set(p99_ms)

    async def _update_business_intelligence_metrics(self):
        """Update business intelligence metrics"""
        async with self.db_pool.acquire() as conn:
            # API Calls Rate by Category
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    CASE 
                        WHEN endpoint_normalized LIKE '%/sobjects/%' THEN 'data_access'
                        WHEN endpoint_normalized LIKE '%/query%' THEN 'reporting'
                        WHEN endpoint_normalized LIKE '%/services/data%' THEN 'platform'
                        ELSE 'other'
                    END as api_category,
                    user_type,
                    COUNT(*) as call_count,
                    COUNT(*) / 60.0 as calls_per_minute
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                GROUP BY organization_id, api_category, user_type
            """)
            
            for row in rows:
                self.business_api_calls_rate.labels(
                    organization_id=row['organization_id'],
                    api_category=row['api_category'],
                    user_type=row['user_type'] or 'unknown'
                ).set(row['calls_per_minute'] or 0)
            
            # Data Volume
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    'api_data' as data_type,
                    SUM(COALESCE(request_size, 0)) / (1024.0 * 1024.0) as request_mb,
                    SUM(COALESCE(response_size, 0)) / (1024.0 * 1024.0) as response_mb
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                GROUP BY organization_id
            """)
            
            for row in rows:
                self.business_data_volume.labels(
                    organization_id=row['organization_id'],
                    data_type=row['data_type'],
                    direction='inbound'
                ).set(row['request_mb'] or 0)
                
                self.business_data_volume.labels(
                    organization_id=row['organization_id'],
                    data_type=row['data_type'],
                    direction='outbound'
                ).set(row['response_mb'] or 0)
            
            # User Activity Segmentation
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    user_type,
                    CASE 
                        WHEN call_count >= 100 THEN 'heavy'
                        WHEN call_count >= 20 THEN 'moderate'
                        WHEN call_count >= 5 THEN 'light'
                        ELSE 'minimal'
                    END as activity_level,
                    COUNT(*) as user_count
                FROM (
                    SELECT 
                        organization_id,
                        user_type,
                        user_id,
                        COUNT(*) as call_count
                    FROM api_calls 
                    WHERE timestamp >= NOW() - INTERVAL '1 hour'
                    GROUP BY organization_id, user_type, user_id
                ) user_activity
                GROUP BY organization_id, user_type, activity_level
            """)
            
            for row in rows:
                self.business_user_activity.labels(
                    organization_id=row['organization_id'],
                    user_type=row['user_type'] or 'unknown',
                    activity_level=row['activity_level'],
                    time_window='1h'
                ).set(row['user_count'])

    async def _update_performance_metrics(self):
        """Update performance and capacity metrics"""
        async with self.db_pool.acquire() as conn:
            # Throughput metrics
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    event_type as service_type,
                    CASE 
                        WHEN method IS NOT NULL THEN method
                        WHEN method_name IS NOT NULL THEN method_name
                        ELSE 'unknown'
                    END as operation,
                    COUNT(*) / 3600.0 as ops_per_second
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                GROUP BY organization_id, event_type, operation
            """)
            
            for row in rows:
                self.performance_throughput.labels(
                    organization_id=row['organization_id'],
                    service_type=row['service_type'],
                    operation=row['operation']
                ).set(row['ops_per_second'] or 0)

    async def _update_security_metrics(self):
        """Update security and compliance metrics"""
        async with self.db_pool.acquire() as conn:
            # Failed authentications (based on 401 errors)
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    client_ip::text as source_ip,
                    user_type,
                    COUNT(*) as failed_count
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                  AND status_code = 401
                GROUP BY organization_id, client_ip, user_type
            """)
            
            for row in rows:
                self.security_failed_authentications.labels(
                    organization_id=row['organization_id'],
                    source_ip=row['source_ip'] or 'unknown',
                    user_type=row['user_type'] or 'unknown'
                ).inc(row['failed_count'])

    async def _update_data_quality_metrics(self):
        """Update comprehensive data quality metrics"""
        async with self.db_pool.acquire() as conn:
            # Data freshness
            rows = await conn.fetch("""
                SELECT 
                    'api_logs' as data_source,
                    'collection' as processing_stage,
                    EXTRACT(EPOCH FROM (NOW() - MAX(timestamp))) / 60.0 as lag_minutes
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '24 hours'
            """)
            
            for row in rows:
                self.data_freshness_lag.labels(
                    organization_id='system',
                    data_source=row['data_source'],
                    processing_stage=row['processing_stage']
                ).set(row['lag_minutes'] or 0)
            
            # Data completeness by field
            field_completeness_queries = [
                ('uri', 'uri IS NOT NULL'),
                ('user_id', 'user_id IS NOT NULL'),
                ('session_key', 'session_key IS NOT NULL'),
                ('login_key', 'login_key IS NOT NULL'),
                ('client_ip', 'client_ip IS NOT NULL'),
                ('method', 'method IS NOT NULL'),
                ('endpoint_normalized', 'endpoint_normalized IS NOT NULL')
            ]
            
            for field_name, condition in field_completeness_queries:
                rows = await conn.fetch(f"""
                    SELECT 
                        organization_id,
                        event_type,
                        ROUND(
                            (COUNT(*) FILTER (WHERE {condition})::DECIMAL / COUNT(*)) * 100, 2
                        ) as completeness_percent
                    FROM api_calls 
                    WHERE timestamp >= NOW() - INTERVAL '1 hour'
                    GROUP BY organization_id, event_type
                    HAVING COUNT(*) > 0
                """)
                
                for row in rows:
                    self.data_completeness_percentage.labels(
                        organization_id=row['organization_id'],
                        event_type=row['event_type'],
                        field_name=field_name
                    ).set(row['completeness_percent'] or 0)
            
            # Data volume anomaly detection
            await self._calculate_volume_anomalies(conn)
            
            # Processing success rates
            await self._calculate_processing_success_rates(conn)
            
            # Duplicate record detection
            await self._detect_duplicate_records(conn)
            
            # Calculate overall data quality scores
            await self._calculate_data_quality_scores(conn)
            
            # Calculate baselines for anomaly detection
            await self._calculate_processing_baselines(conn)
            
            # Update uptime metrics
            await self._update_uptime_metrics(conn)

    async def _calculate_volume_anomalies(self, conn):
        """Calculate data volume anomaly scores"""
        # Get current hourly volume
        current_volume = await conn.fetch("""
            SELECT 
                organization_id,
                event_type,
                COUNT(*) as current_count
            FROM api_calls 
            WHERE timestamp >= NOW() - INTERVAL '1 hour'
            GROUP BY organization_id, event_type
        """)
        
        # Get historical average for the same hour of day over past 7 days
        for row in current_volume:
            historical_avg = await conn.fetchval("""
                SELECT AVG(hourly_count) as avg_count
                FROM (
                    SELECT COUNT(*) as hourly_count
                    FROM api_calls 
                    WHERE organization_id = $1 
                      AND event_type = $2
                      AND timestamp >= NOW() - INTERVAL '7 days'
                      AND timestamp < NOW() - INTERVAL '1 hour'
                      AND EXTRACT(HOUR FROM timestamp) = EXTRACT(HOUR FROM NOW())
                    GROUP BY DATE_TRUNC('hour', timestamp)
                ) hourly_stats
            """, row['organization_id'], row['event_type'])
            
            if historical_avg and historical_avg > 0:
                # Calculate anomaly score (absolute deviation from average)
                deviation = abs(row['current_count'] - historical_avg) / historical_avg
                anomaly_score = min(deviation, 1.0)  # Cap at 1.0
                
                self.data_volume_anomaly_score.labels(
                    organization_id=row['organization_id'],
                    event_type=row['event_type'],
                    time_window='1h'
                ).set(anomaly_score)

    async def _calculate_processing_success_rates(self, conn):
        """Calculate processing success rates"""
        for window, interval in [('1h', '1 hour'), ('24h', '24 hours')]:
            rows = await conn.fetch(f"""
                SELECT 
                    'system' as organization_id,
                    'data_collection' as pipeline_stage,
                    ROUND(
                        (COUNT(*) FILTER (WHERE status = 'completed')::DECIMAL / COUNT(*)) * 100, 2
                    ) as success_rate
                FROM processing_runs 
                WHERE started_at >= NOW() - INTERVAL '{interval}'
                HAVING COUNT(*) > 0
                
                UNION ALL
                
                SELECT 
                    organization_id,
                    'api_processing' as pipeline_stage,
                    ROUND(
                        (COUNT(*) FILTER (WHERE is_successful)::DECIMAL / COUNT(*)) * 100, 2
                    ) as success_rate
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '{interval}'
                GROUP BY organization_id
                HAVING COUNT(*) > 0
            """)
            
            for row in rows:
                self.processing_success_rate.labels(
                    organization_id=row['organization_id'],
                    pipeline_stage=row['pipeline_stage'],
                    time_window=window
                ).set(row['success_rate'] or 0)

    async def _detect_duplicate_records(self, conn):
        """Detect and count duplicate records"""
        # Check for duplicate API calls based on key fields
        rows = await conn.fetch("""
            SELECT 
                organization_id,
                event_type,
                'exact_match' as duplicate_type,
                COUNT(*) - COUNT(DISTINCT (organization_id, user_id, uri, timestamp, session_key)) as duplicate_count
            FROM api_calls 
            WHERE timestamp >= NOW() - INTERVAL '1 hour'
            GROUP BY organization_id, event_type
            HAVING COUNT(*) - COUNT(DISTINCT (organization_id, user_id, uri, timestamp, session_key)) > 0
        """)
        
        for row in rows:
            self.duplicate_records_total.labels(
                organization_id=row['organization_id'],
                event_type=row['event_type'],
                duplicate_type=row['duplicate_type']
            ).inc(row['duplicate_count'])

    async def _calculate_data_quality_scores(self, conn):
        """Calculate overall data quality scores"""
        # Calculate completeness score
        rows = await conn.fetch("""
            SELECT 
                organization_id,
                'completeness' as metric_type,
                AVG(
                    CASE WHEN uri IS NOT NULL THEN 1 ELSE 0 END +
                    CASE WHEN user_id IS NOT NULL THEN 1 ELSE 0 END +
                    CASE WHEN session_key IS NOT NULL THEN 1 ELSE 0 END +
                    CASE WHEN client_ip IS NOT NULL THEN 1 ELSE 0 END +
                    CASE WHEN method IS NOT NULL THEN 1 ELSE 0 END
                ) / 5.0 as quality_score
            FROM api_calls 
            WHERE timestamp >= NOW() - INTERVAL '1 hour'
            GROUP BY organization_id
        """)
        
        for row in rows:
            self.data_quality_score.labels(
                organization_id=row['organization_id'],
                metric_type=row['metric_type']
            ).set(row['quality_score'] or 0)
        
        # Calculate freshness score (inverse of lag)
        freshness_rows = await conn.fetch("""
            SELECT 
                'system' as organization_id,
                'freshness' as metric_type,
                GREATEST(0, 1.0 - (EXTRACT(EPOCH FROM (NOW() - MAX(timestamp))) / 3600.0 / 24.0)) as freshness_score
            FROM api_calls 
            WHERE timestamp >= NOW() - INTERVAL '24 hours'
        """)
        
        for row in freshness_rows:
            self.data_quality_score.labels(
                organization_id=row['organization_id'],
                metric_type=row['metric_type']
            ).set(row['freshness_score'] or 0)

    async def _calculate_processing_baselines(self, conn):
        """Calculate baseline processing volumes for anomaly detection"""
        # Hourly baseline
        rows = await conn.fetch("""
            SELECT 
                organization_id,
                event_type,
                AVG(hourly_count) as baseline_hourly
            FROM (
                SELECT 
                    organization_id,
                    event_type,
                    COUNT(*) as hourly_count
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '7 days'
                  AND timestamp < NOW() - INTERVAL '1 hour'
                GROUP BY organization_id, event_type, DATE_TRUNC('hour', timestamp)
            ) hourly_stats
            GROUP BY organization_id, event_type
        """)
        
        for row in rows:
            self.records_baseline_hourly.labels(
                organization_id=row['organization_id'],
                event_type=row['event_type']
            ).set(row['baseline_hourly'] or 0)
        
        # 5-minute baseline
        rows = await conn.fetch("""
            SELECT 
                organization_id,
                event_type,
                AVG(five_min_count) as baseline_5min
            FROM (
                SELECT 
                    organization_id,
                    event_type,
                    COUNT(*) as five_min_count
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '24 hours'
                  AND timestamp < NOW() - INTERVAL '5 minutes'
                GROUP BY organization_id, event_type, 
                         DATE_TRUNC('hour', timestamp) + 
                         INTERVAL '5 minutes' * FLOOR(EXTRACT(MINUTE FROM timestamp) / 5)
            ) five_min_stats
            GROUP BY organization_id, event_type
        """)
        
        for row in rows:
            self.records_baseline_5min.labels(
                organization_id=row['organization_id'],
                event_type=row['event_type']
            ).set(row['baseline_5min'] or 0)

    async def _update_uptime_metrics(self, conn):
        """Update system uptime metrics"""
        rows = await conn.fetch("""
            SELECT 
                'system' as organization_id,
                'data_collection' as service_component,
                ROUND(
                    (COUNT(*) FILTER (WHERE status = 'completed')::DECIMAL / 
                     GREATEST(COUNT(*), 1)) * 100, 2
                ) as uptime_percent
            FROM processing_runs 
            WHERE started_at >= NOW() - INTERVAL '24 hours'
        """)
        
        for row in rows:
            self.uptime_percentage_24h.labels(
                organization_id=row['organization_id'],
                service_component=row['service_component']
            ).set(row['uptime_percent'] or 0)

    async def _update_user_experience_metrics(self):
        """Update user experience metrics"""
        # Placeholder for UX metrics - would integrate with front-end monitoring
        pass

    async def _update_integration_health_metrics(self):
        """Update integration health metrics"""
        async with self.db_pool.acquire() as conn:
            # Calculate integration health score based on API success rates
            rows = await conn.fetch("""
                SELECT 
                    organization_id,
                    'salesforce_api' as integration_name,
                    'data_collection' as component,
                    ROUND(
                        (COUNT(*) FILTER (WHERE is_successful)::DECIMAL / COUNT(*)) * 100, 1
                    ) as health_score
                FROM api_calls 
                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                GROUP BY organization_id
                HAVING COUNT(*) > 0
            """)
            
            for row in rows:
                self.integration_health_score.labels(
                    organization_id=row['organization_id'],
                    integration_name=row['integration_name'],
                    component=row['component']
                ).set(row['health_score'] or 0)

    async def _update_operational_metrics(self):
        """Update operational metrics"""
        async with self.db_pool.acquire() as conn:
            # Collection success rate
            rows = await conn.fetch("""
                SELECT 
                    'system' as organization_id,
                    'event_logs' as collector_type,
                    status,
                    COUNT(*) as run_count
                FROM processing_runs 
                WHERE started_at >= NOW() - INTERVAL '24 hours'
                GROUP BY status
            """)
            
            total_runs = sum(row['run_count'] for row in rows)
            successful_runs = sum(row['run_count'] for row in rows if row['status'] == 'completed')
            
            if total_runs > 0:
                success_rate = (successful_runs / total_runs) * 100
                self.ops_collection_success_rate.labels(
                    organization_id='system',
                    collector_type='event_logs',
                    time_window='24h'
                ).set(success_rate)

    async def start_enhanced_monitoring(self):
        """Start the enhanced monitoring loop"""
        self._running = True
        logger.info("Starting enhanced metrics monitoring", interval=self.update_interval)
        
        while self._running:
            try:
                await self.update_enhanced_metrics()
                await asyncio.sleep(self.update_interval)
            except Exception as e:
                logger.error("Error in enhanced metrics monitoring", error=str(e))
                await asyncio.sleep(30)  # Shorter retry interval

    async def stop_enhanced_monitoring(self):
        """Stop the enhanced monitoring loop"""
        self._running = False
        logger.info("Stopped enhanced metrics monitoring")

    def get_sla_status_summary(self) -> Dict[str, Any]:
        """Get SLA status summary for dashboards"""
        return {
            'thresholds': {
                'availability_percent': self.sla_thresholds.availability_percent,
                'response_time_p95_ms': self.sla_thresholds.response_time_p95_ms,
                'response_time_p99_ms': self.sla_thresholds.response_time_p99_ms,
                'error_rate_percent': self.sla_thresholds.error_rate_percent,
                'data_freshness_minutes': self.sla_thresholds.data_freshness_minutes
            },
            'last_update': self.last_update.isoformat(),
            'monitoring_active': self._running
        }

    def export_metrics(self) -> Tuple[str, str]:
        """Export metrics in Prometheus format"""
        return generate_latest(self.registry), CONTENT_TYPE_LATEST

    async def record_custom_business_metric(self, org_id: str, kpi_name: str, 
                                          value: float, dimension: str = 'default', 
                                          unit: str = 'count'):
        """Record custom business KPI metrics"""
        try:
            self.custom_business_kpi.labels(
                organization_id=org_id,
                kpi_name=kpi_name,
                dimension=dimension,
                unit=unit
            ).set(value)
            
            logger.debug(
                "Recorded custom business metric",
                kpi_name=kpi_name,
                value=value,
                dimension=dimension,
                unit=unit
            )
        except Exception as e:
            logger.warning("Failed to record custom business metric", error=str(e))

    async def check_sla_violations(self) -> List[Dict[str, Any]]:
        """Check for SLA violations and return list of violations"""
        violations = []
        
        if not self.db_pool:
            return violations
            
        try:
            async with self.db_pool.acquire() as conn:
                # Check availability SLA
                rows = await conn.fetch("""
                    SELECT 
                        organization_id,
                        ROUND((COUNT(*) FILTER (WHERE is_successful)::DECIMAL / COUNT(*)) * 100, 2) as availability_percent
                    FROM api_calls 
                    WHERE timestamp >= NOW() - INTERVAL '1 hour'
                    GROUP BY organization_id
                    HAVING COUNT(*) > 10  -- Only check if we have sufficient data
                """)
                
                for row in rows:
                    availability = row['availability_percent'] or 0
                    if availability < self.sla_thresholds.availability_percent:
                        violations.append({
                            'organization_id': row['organization_id'],
                            'metric': 'availability',
                            'current_value': availability,
                            'threshold': self.sla_thresholds.availability_percent,
                            'severity': 'critical' if availability < self.sla_thresholds.availability_percent - 1.0 else 'warning'
                        })
                
                # Check response time SLA
                rows = await conn.fetch("""
                    SELECT 
                        organization_id,
                        endpoint_normalized,
                        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p95_ms
                    FROM api_calls 
                    WHERE timestamp >= NOW() - INTERVAL '1 hour'
                      AND response_time_seconds IS NOT NULL
                      AND endpoint_normalized IS NOT NULL
                    GROUP BY organization_id, endpoint_normalized
                    HAVING COUNT(*) > 10
                """)
                
                for row in rows:
                    p95_ms = row['p95_ms'] or 0
                    if p95_ms > self.sla_thresholds.response_time_p95_ms:
                        violations.append({
                            'organization_id': row['organization_id'],
                            'metric': 'response_time_p95',
                            'endpoint': row['endpoint_normalized'],
                            'current_value': p95_ms,
                            'threshold': self.sla_thresholds.response_time_p95_ms,
                            'severity': 'critical' if p95_ms > self.sla_thresholds.response_time_p95_ms * 2 else 'warning'
                        })
                        
        except Exception as e:
            logger.error("Failed to check SLA violations", error=str(e))
            
        return violations