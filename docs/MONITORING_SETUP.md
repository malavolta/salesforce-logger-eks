# Monitoring & Observability Setup

## Grafana Dashboards Configuration

### 1. Salesforce Logs Overview Dashboard

```json
{
  "dashboard": {
    "id": null,
    "title": "Salesforce Logs Overview",
    "tags": ["salesforce", "logs", "overview"],
    "timezone": "UTC",
    "panels": [
      {
        "id": 1,
        "title": "Total Events Collected",
        "type": "stat",
        "targets": [
          {
            "expr": "sum(salesforce_total_records_collected)",
            "legendFormat": "Total Records"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "custom": {"displayMode": "basic"},
            "unit": "short"
          }
        },
        "gridPos": {"h": 8, "w": 6, "x": 0, "y": 0}
      },
      {
        "id": 2,
        "title": "Collection Rate (Events/Hour)",
        "type": "stat",
        "targets": [
          {
            "expr": "rate(salesforce_total_records_collected[1h]) * 3600",
            "legendFormat": "Events/Hour"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "custom": {"displayMode": "basic"},
            "unit": "reqps"
          }
        },
        "gridPos": {"h": 8, "w": 6, "x": 6, "y": 0}
      },
      {
        "id": 3,
        "title": "Collection Status",
        "type": "stat",
        "targets": [
          {
            "expr": "salesforce_collector_healthy",
            "legendFormat": "Healthy"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "thresholds"},
            "thresholds": {
              "steps": [
                {"color": "red", "value": 0},
                {"color": "green", "value": 1}
              ]
            },
            "mappings": [
              {"options": {"0": {"text": "Unhealthy"}}, "type": "value"},
              {"options": {"1": {"text": "Healthy"}}, "type": "value"}
            ]
          }
        },
        "gridPos": {"h": 8, "w": 6, "x": 12, "y": 0}
      },
      {
        "id": 4,
        "title": "API Rate Limit Usage",
        "type": "gauge",
        "targets": [
          {
            "expr": "salesforce_api_rate_limit_usage_percent",
            "legendFormat": "Usage %"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "thresholds"},
            "thresholds": {
              "steps": [
                {"color": "green", "value": 0},
                {"color": "yellow", "value": 70},
                {"color": "red", "value": 90}
              ]
            },
            "min": 0,
            "max": 100,
            "unit": "percent"
          }
        },
        "gridPos": {"h": 8, "w": 6, "x": 18, "y": 0}
      },
      {
        "id": 5,
        "title": "Events by Type (Last 24h)",
        "type": "piechart",
        "targets": [
          {
            "expr": "sum by (event_type) (increase(salesforce_events_collected_total[24h]))",
            "legendFormat": "{{event_type}}"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "custom": {"displayMode": "table"}
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 8}
      },
      {
        "id": 6,
        "title": "Collection Timeline",
        "type": "timeseries",
        "targets": [
          {
            "expr": "rate(salesforce_events_collected_total[5m]) * 300",
            "legendFormat": "{{event_type}}"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "custom": {"drawStyle": "line", "lineInterpolation": "linear"}
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 12, "y": 8}
      },
      {
        "id": 7,
        "title": "Error Rate",
        "type": "timeseries",
        "targets": [
          {
            "expr": "rate(salesforce_collection_failures_total[5m])",
            "legendFormat": "{{error_type}}"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "custom": {"drawStyle": "line", "lineInterpolation": "linear"}
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 16}
      },
      {
        "id": 8,
        "title": "API Response Times",
        "type": "timeseries",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, rate(salesforce_api_request_duration_seconds_bucket[5m]))",
            "legendFormat": "95th percentile"
          },
          {
            "expr": "histogram_quantile(0.50, rate(salesforce_api_request_duration_seconds_bucket[5m]))",
            "legendFormat": "50th percentile"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "custom": {"drawStyle": "line", "lineInterpolation": "linear"},
            "unit": "s"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 12, "y": 16}
      }
    ],
    "time": {"from": "now-24h", "to": "now"},
    "refresh": "30s"
  }
}
```

### 2. Performance & Infrastructure Dashboard

```json
{
  "dashboard": {
    "id": null,
    "title": "Salesforce Collector Performance",
    "tags": ["salesforce", "performance", "infrastructure"],
    "timezone": "UTC",
    "panels": [
      {
        "id": 1,
        "title": "Pod CPU Usage",
        "type": "timeseries",
        "targets": [
          {
            "expr": "rate(container_cpu_usage_seconds_total{namespace=\"salesforce-logs\", pod=~\"salesforce-collector.*\"}[5m]) * 100",
            "legendFormat": "{{pod}}"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "percent"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0}
      },
      {
        "id": 2,
        "title": "Pod Memory Usage",
        "type": "timeseries",
        "targets": [
          {
            "expr": "container_memory_usage_bytes{namespace=\"salesforce-logs\", pod=~\"salesforce-collector.*\"} / 1024 / 1024",
            "legendFormat": "{{pod}}"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "MiB"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 12, "y": 0}
      },
      {
        "id": 3,
        "title": "Database Connections",
        "type": "timeseries",
        "targets": [
          {
            "expr": "pg_stat_activity_count{datname=\"salesforce_logs\"}",
            "legendFormat": "Active Connections"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "short"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 8}
      },
      {
        "id": 4,
        "title": "Database Performance",
        "type": "timeseries",
        "targets": [
          {
            "expr": "rate(pg_stat_database_tup_inserted{datname=\"salesforce_logs\"}[5m])",
            "legendFormat": "Inserts/sec"
          },
          {
            "expr": "rate(pg_stat_database_tup_updated{datname=\"salesforce_logs\"}[5m])",
            "legendFormat": "Updates/sec"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "ops"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 12, "y": 8}
      },
      {
        "id": 5,
        "title": "Collection Duration",
        "type": "timeseries",
        "targets": [
          {
            "expr": "histogram_quantile(0.95, rate(salesforce_collection_duration_seconds_bucket[5m]))",
            "legendFormat": "95th percentile"
          },
          {
            "expr": "histogram_quantile(0.50, rate(salesforce_collection_duration_seconds_bucket[5m]))",
            "legendFormat": "Median"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "s"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 16}
      },
      {
        "id": 6,
        "title": "Network I/O",
        "type": "timeseries",
        "targets": [
          {
            "expr": "rate(container_network_receive_bytes_total{namespace=\"salesforce-logs\"}[5m])",
            "legendFormat": "Receive - {{pod}}"
          },
          {
            "expr": "rate(container_network_transmit_bytes_total{namespace=\"salesforce-logs\"}[5m])",
            "legendFormat": "Transmit - {{pod}}"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "Bps"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 12, "y": 16}
      }
    ],
    "time": {"from": "now-6h", "to": "now"},
    "refresh": "30s"
  }
}
```

### 3. Security & Audit Dashboard

```json
{
  "dashboard": {
    "id": null,
    "title": "Security & Audit Monitoring",
    "tags": ["salesforce", "security", "audit"],
    "timezone": "UTC",
    "panels": [
      {
        "id": 1,
        "title": "Failed Login Attempts",
        "type": "timeseries",
        "targets": [
          {
            "query": "SELECT time_bucket('5m', timestamp_field) AS time, COUNT(*) as failed_logins FROM event_log_records WHERE event_type = 'Login' AND status = 'FAILED' AND timestamp_field > NOW() - INTERVAL '24 hours' GROUP BY 1 ORDER BY 1",
            "datasource": "PostgreSQL"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "short"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 0}
      },
      {
        "id": 2,
        "title": "Unique IPs with Failed Logins",
        "type": "stat",
        "targets": [
          {
            "query": "SELECT COUNT(DISTINCT source_ip) as unique_ips FROM event_log_records WHERE event_type = 'Login' AND status = 'FAILED' AND timestamp_field > NOW() - INTERVAL '24 hours'",
            "datasource": "PostgreSQL"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "thresholds"},
            "thresholds": {
              "steps": [
                {"color": "green", "value": 0},
                {"color": "yellow", "value": 10},
                {"color": "red", "value": 50}
              ]
            }
          }
        },
        "gridPos": {"h": 8, "w": 6, "x": 12, "y": 0}
      },
      {
        "id": 3,
        "title": "API Errors by Type",
        "type": "piechart",
        "targets": [
          {
            "query": "SELECT event_type, COUNT(*) as error_count FROM event_log_records WHERE error_message IS NOT NULL AND timestamp_field > NOW() - INTERVAL '24 hours' GROUP BY event_type",
            "datasource": "PostgreSQL"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"}
          }
        },
        "gridPos": {"h": 8, "w": 6, "x": 18, "y": 0}
      },
      {
        "id": 4,
        "title": "Top Error Messages",
        "type": "table",
        "targets": [
          {
            "query": "SELECT error_message, COUNT(*) as count, COUNT(DISTINCT user_id) as affected_users FROM event_log_records WHERE error_message IS NOT NULL AND timestamp_field > NOW() - INTERVAL '24 hours' GROUP BY error_message ORDER BY count DESC LIMIT 10",
            "datasource": "PostgreSQL"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "custom": {"align": "left"}
          }
        },
        "gridPos": {"h": 8, "w": 24, "x": 0, "y": 8}
      },
      {
        "id": 5,
        "title": "Suspicious Activity",
        "type": "timeseries",
        "targets": [
          {
            "query": "SELECT time_bucket('1h', timestamp_field) AS time, COUNT(*) as events FROM event_log_records WHERE (event_type = 'LoginAs' OR (event_type = 'Login' AND username != user_id)) AND timestamp_field > NOW() - INTERVAL '7 days' GROUP BY 1 ORDER BY 1",
            "datasource": "PostgreSQL"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "short"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 0, "y": 16}
      },
      {
        "id": 6,
        "title": "Data Export Activity",
        "type": "timeseries",
        "targets": [
          {
            "query": "SELECT time_bucket('1h', timestamp_field) AS time, COUNT(*) as exports, SUM(rows_processed) as total_rows FROM event_log_records WHERE operation_type = 'EXPORT' AND timestamp_field > NOW() - INTERVAL '7 days' GROUP BY 1 ORDER BY 1",
            "datasource": "PostgreSQL"
          }
        ],
        "fieldConfig": {
          "defaults": {
            "color": {"mode": "palette-classic"},
            "unit": "short"
          }
        },
        "gridPos": {"h": 8, "w": 12, "x": 12, "y": 16}
      }
    ],
    "time": {"from": "now-24h", "to": "now"},
    "refresh": "1m"
  }
}
```

## Prometheus Metrics & Alerts

### 1. Application Metrics

```python
# apps/collector/src/metrics.py
"""
Prometheus metrics for the Salesforce collector application.
"""

import time
from typing import Dict, List, Optional
from prometheus_client import Counter, Histogram, Gauge, Info, start_http_server
import logging


class Metrics:
    """Centralized metrics collection for the application"""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Collection metrics
        self.records_collected = Counter(
            'salesforce_events_collected_total',
            'Total number of events collected from Salesforce',
            ['event_type', 'status']
        )
        
        self.collection_duration = Histogram(
            'salesforce_collection_duration_seconds',
            'Time spent collecting events from Salesforce',
            buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0, 300.0, 600.0]
        )
        
        self.collection_failures = Counter(
            'salesforce_collection_failures_total',
            'Total number of collection failures',
            ['error_type']
        )
        
        # API metrics
        self.api_requests = Counter(
            'salesforce_api_requests_total',
            'Total number of Salesforce API requests',
            ['operation', 'status']
        )
        
        self.api_request_duration = Histogram(
            'salesforce_api_request_duration_seconds',
            'Duration of Salesforce API requests',
            ['operation'],
            buckets=[0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0]
        )
        
        self.api_rate_limit_usage = Gauge(
            'salesforce_api_rate_limit_usage_percent',
            'Current API rate limit usage percentage'
        )
        
        # Database metrics
        self.database_operations = Counter(
            'salesforce_database_operations_total',
            'Total number of database operations',
            ['operation', 'status']
        )
        
        self.database_operation_duration = Histogram(
            'salesforce_database_operation_duration_seconds',
            'Duration of database operations',
            ['operation'],
            buckets=[0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5]
        )
        
        self.database_connections = Gauge(
            'salesforce_database_connections_active',
            'Number of active database connections'
        )
        
        # Application health metrics
        self.application_health = Gauge(
            'salesforce_collector_healthy',
            'Application health status (1 = healthy, 0 = unhealthy)'
        )
        
        self.last_successful_collection = Gauge(
            'salesforce_last_successful_collection_timestamp',
            'Timestamp of the last successful collection'
        )
        
        self.total_records_collected = Gauge(
            'salesforce_total_records_collected',
            'Total number of records collected since start'
        )
        
        # Application info
        self.application_info = Info(
            'salesforce_collector_info',
            'Application information'
        )
    
    def increment_counter(self, metric_name: str, labels: Dict[str, str]):
        """Increment a counter metric"""
        try:
            if hasattr(self, metric_name.replace('salesforce_', '').replace('_total', '')):
                counter = getattr(self, metric_name.replace('salesforce_', '').replace('_total', ''))
                counter.labels(**labels).inc()
        except Exception as e:
            self.logger.warning(f"Failed to increment counter {metric_name}: {e}")
    
    def record_histogram(self, metric_name: str, value: float, labels: Optional[Dict[str, str]] = None):
        """Record a histogram metric"""
        try:
            histogram_name = metric_name.replace('salesforce_', '').replace('_seconds', '')
            if hasattr(self, histogram_name):
                histogram = getattr(self, histogram_name)
                if labels:
                    histogram.labels(**labels).observe(value)
                else:
                    histogram.observe(value)
        except Exception as e:
            self.logger.warning(f"Failed to record histogram {metric_name}: {e}")
    
    def set_gauge(self, metric_name: str, value: float, labels: Optional[Dict[str, str]] = None):
        """Set a gauge metric"""
        try:
            gauge_name = metric_name.replace('salesforce_', '')
            if hasattr(self, gauge_name):
                gauge = getattr(self, gauge_name)
                if labels:
                    gauge.labels(**labels).set(value)
                else:
                    gauge.set(value)
        except Exception as e:
            self.logger.warning(f"Failed to set gauge {metric_name}: {e}")


class MetricsServer:
    """HTTP server for Prometheus metrics"""
    
    def __init__(self, port: int, collector=None, db_manager=None):
        self.port = port
        self.collector = collector
        self.db_manager = db_manager
        self.logger = logging.getLogger(__name__)
        self._server = None
    
    async def start(self):
        """Start the metrics HTTP server"""
        try:
            start_http_server(self.port)
            self.logger.info(f"Metrics server started on port {self.port}")
        except Exception as e:
            self.logger.error(f"Failed to start metrics server: {e}")
            raise
    
    async def stop(self):
        """Stop the metrics HTTP server"""
        # prometheus_client doesn't provide a way to stop the server
        # In production, this would be handled by the container lifecycle
        pass
```

### 2. Prometheus Rules & Alerts

```yaml
# monitoring/prometheus/rules/salesforce-alerts.yaml
groups:
- name: salesforce-collector-alerts
  rules:
  
  # High-level application health
  - alert: SalesforceCollectorDown
    expr: salesforce_collector_healthy == 0
    for: 5m
    labels:
      severity: critical
      service: salesforce-collector
    annotations:
      summary: "Salesforce collector is unhealthy"
      description: "The Salesforce log collector has been reporting unhealthy status for more than 5 minutes"
      runbook_url: "https://runbooks.example.com/salesforce-collector-down"
  
  # Collection failures
  - alert: SalesforceCollectionFailures
    expr: rate(salesforce_collection_failures_total[5m]) > 0.1
    for: 2m
    labels:
      severity: warning
      service: salesforce-collector
    annotations:
      summary: "High rate of collection failures"
      description: "Collection failure rate is {{ $value }} failures/second over the last 5 minutes"
  
  # API rate limiting
  - alert: SalesforceAPIRateLimitHigh
    expr: salesforce_api_rate_limit_usage_percent > 90
    for: 1m
    labels:
      severity: warning
      service: salesforce-collector
    annotations:
      summary: "Salesforce API rate limit usage is high"
      description: "API rate limit usage is at {{ $value }}%"
  
  # API errors
  - alert: SalesforceAPIErrors
    expr: rate(salesforce_api_requests_total{status="error"}[5m]) > 0.05
    for: 5m
    labels:
      severity: warning
      service: salesforce-collector
    annotations:
      summary: "High rate of Salesforce API errors"
      description: "API error rate is {{ $value }} errors/second"
  
  # Collection staleness
  - alert: SalesforceCollectionStale
    expr: time() - salesforce_last_successful_collection_timestamp > 28800  # 8 hours
    for: 0m
    labels:
      severity: critical
      service: salesforce-collector
    annotations:
      summary: "Salesforce collection is stale"
      description: "No successful collection in the last 8 hours"
  
  # Database issues
  - alert: SalesforceDatabaseConnectionsHigh
    expr: salesforce_database_connections_active > 80
    for: 5m
    labels:
      severity: warning
      service: salesforce-collector
    annotations:
      summary: "High number of database connections"
      description: "Active database connections: {{ $value }}"
  
  # Performance issues
  - alert: SalesforceCollectionSlow
    expr: histogram_quantile(0.95, rate(salesforce_collection_duration_seconds_bucket[10m])) > 1800  # 30 minutes
    for: 5m
    labels:
      severity: warning
      service: salesforce-collector
    annotations:
      summary: "Slow collection performance"
      description: "95th percentile collection time is {{ $value }} seconds"

- name: infrastructure-alerts
  rules:
  
  # Pod resource usage
  - alert: SalesforceCollectorHighCPU
    expr: rate(container_cpu_usage_seconds_total{namespace="salesforce-logs", pod=~"salesforce-collector.*"}[5m]) * 100 > 80
    for: 10m
    labels:
      severity: warning
      service: salesforce-collector
    annotations:
      summary: "High CPU usage on collector pod"
      description: "Pod {{ $labels.pod }} CPU usage is {{ $value }}%"
  
  - alert: SalesforceCollectorHighMemory
    expr: container_memory_usage_bytes{namespace="salesforce-logs", pod=~"salesforce-collector.*"} / container_spec_memory_limit_bytes > 0.9
    for: 5m
    labels:
      severity: warning
      service: salesforce-collector
    annotations:
      summary: "High memory usage on collector pod"
      description: "Pod {{ $labels.pod }} memory usage is {{ $value | humanizePercentage }}"
  
  # Database alerts
  - alert: PostgreSQLDown
    expr: pg_up{namespace="salesforce-logs"} == 0
    for: 1m
    labels:
      severity: critical
      service: postgresql
    annotations:
      summary: "PostgreSQL is down"
      description: "PostgreSQL database is not responding"
  
  - alert: PostgreSQLHighConnections
    expr: pg_stat_activity_count{datname="salesforce_logs"} / pg_settings_max_connections > 0.8
    for: 5m
    labels:
      severity: warning
      service: postgresql
    annotations:
      summary: "High number of PostgreSQL connections"
      description: "Connection usage is {{ $value | humanizePercentage }}"
  
  - alert: PostgreSQLReplicationLag
    expr: pg_replication_lag_seconds > 300  # 5 minutes
    for: 2m
    labels:
      severity: warning
      service: postgresql
    annotations:
      summary: "PostgreSQL replication lag is high"
      description: "Replication lag is {{ $value }} seconds"

- name: security-alerts
  rules:
  
  # Security monitoring based on database queries
  - alert: HighFailedLoginRate
    expr: increase(failed_logins_24h[1h]) > 100
    for: 0m
    labels:
      severity: warning
      service: security
    annotations:
      summary: "High rate of failed login attempts"
      description: "{{ $value }} failed login attempts in the last hour"
  
  - alert: SuspiciousLoginAsActivity
    expr: increase(login_as_events_1h[1h]) > 10
    for: 0m
    labels:
      severity: warning
      service: security
    annotations:
      summary: "High LoginAs activity detected"
      description: "{{ $value }} LoginAs events in the last hour"
  
  - alert: UnusualDataExportVolume
    expr: increase(data_export_rows_1h[1h]) > 1000000  # 1M rows
    for: 0m
    labels:
      severity: warning
      service: security
    annotations:
      summary: "High volume of data exports"
      description: "{{ $value }} rows exported in the last hour"
```

### 3. AlertManager Configuration

```yaml
# monitoring/alertmanager/config.yaml
global:
  smtp_smarthost: 'smtp.example.com:587'
  smtp_from: 'alerts@example.com'
  smtp_require_tls: true

# Templates
templates:
- '/etc/alertmanager/templates/*.tmpl'

# Routing
route:
  group_by: ['alertname', 'severity', 'service']
  group_wait: 30s
  group_interval: 5m
  repeat_interval: 4h
  receiver: 'default-receiver'
  routes:
  
  # Critical alerts go to PagerDuty immediately
  - match:
      severity: critical
    receiver: 'pagerduty-critical'
    group_wait: 10s
    repeat_interval: 1h
  
  # Security alerts have special handling
  - match:
      service: security
    receiver: 'security-team'
    group_wait: 5s
    repeat_interval: 2h
  
  # Database alerts
  - match:
      service: postgresql
    receiver: 'dba-team'
  
  # Warning alerts go to Slack
  - match:
      severity: warning
    receiver: 'slack-warnings'

# Receivers
receivers:
- name: 'default-receiver'
  email_configs:
  - to: 'devops@example.com'
    subject: '[{{ .Status | toUpper }}] {{ range .Alerts }}{{ .Annotations.summary }}{{ end }}'
    body: |
      {{ range .Alerts }}
      Alert: {{ .Annotations.summary }}
      Description: {{ .Annotations.description }}
      Labels: {{ range .Labels.SortedPairs }}{{ .Name }}={{ .Value }} {{ end }}
      {{ end }}

- name: 'pagerduty-critical'
  pagerduty_configs:
  - service_key: 'YOUR-PAGERDUTY-SERVICE-KEY'
    description: '{{ range .Alerts }}{{ .Annotations.summary }}{{ end }}'

- name: 'slack-warnings'
  slack_configs:
  - api_url: 'https://hooks.slack.com/services/YOUR/SLACK/WEBHOOK'
    channel: '#alerts-salesforce'
    title: 'Salesforce Collector Alert'
    text: |
      {{ range .Alerts }}
      *{{ .Annotations.summary }}*
      {{ .Annotations.description }}
      {{ end }}

- name: 'security-team'
  email_configs:
  - to: 'security@example.com'
    subject: '[SECURITY ALERT] {{ range .Alerts }}{{ .Annotations.summary }}{{ end }}'
    body: |
      Security alert detected in Salesforce logs:
      {{ range .Alerts }}
      Alert: {{ .Annotations.summary }}
      Description: {{ .Annotations.description }}
      Time: {{ .StartsAt }}
      {{ end }}

- name: 'dba-team'
  email_configs:
  - to: 'dba@example.com'
    subject: '[DATABASE] {{ range .Alerts }}{{ .Annotations.summary }}{{ end }}'

# Inhibit rules
inhibit_rules:
- source_match:
    severity: 'critical'
  target_match:
    severity: 'warning'
  equal: ['service', 'alertname']
```

### 4. Custom Metrics Collection

```python
# apps/monitoring/exporters/salesforce_exporter.py
"""
Custom Prometheus exporter for Salesforce-specific metrics from database.
"""

import asyncio
import logging
import time
from datetime import datetime, timedelta
from prometheus_client import CollectorRegistry, Gauge, start_http_server
import asyncpg
from config import Config


class SalesforceMetricsExporter:
    """Custom metrics exporter for Salesforce log analytics"""
    
    def __init__(self, config: Config):
        self.config = config
        self.logger = logging.getLogger(__name__)
        self.registry = CollectorRegistry()
        
        # Custom metrics
        self.failed_logins_24h = Gauge(
            'salesforce_failed_logins_24h_total',
            'Number of failed login attempts in last 24 hours',
            registry=self.registry
        )
        
        self.unique_users_active = Gauge(
            'salesforce_unique_users_active_24h',
            'Number of unique active users in last 24 hours',
            registry=self.registry
        )
        
        self.api_calls_by_type = Gauge(
            'salesforce_api_calls_by_type_1h',
            'API calls by type in last hour',
            ['api_type'],
            registry=self.registry
        )
        
        self.top_errors = Gauge(
            'salesforce_top_errors_count',
            'Count of top error messages',
            ['error_hash'],
            registry=self.registry
        )
        
        self.data_export_volume = Gauge(
            'salesforce_data_export_rows_1h',
            'Number of rows exported in last hour',
            registry=self.registry
        )
        
        self.login_as_events = Gauge(
            'salesforce_login_as_events_1h',
            'Number of LoginAs events in last hour',
            registry=self.registry
        )
    
    async def collect_metrics(self):
        """Collect custom metrics from database"""
        try:
            conn = await asyncpg.connect(
                host=self.config.db_host,
                port=self.config.db_port,
                database=self.config.db_name,
                user=self.config.db_username,
                password=self.config.db_password
            )
            
            try:
                # Failed logins in last 24h
                failed_logins = await conn.fetchval("""
                    SELECT COUNT(*) FROM salesforce_logs.event_log_records 
                    WHERE event_type = 'Login' AND status = 'FAILED' 
                    AND timestamp_field > NOW() - INTERVAL '24 hours'
                """)
                self.failed_logins_24h.set(failed_logins or 0)
                
                # Unique active users in last 24h
                unique_users = await conn.fetchval("""
                    SELECT COUNT(DISTINCT user_id) FROM salesforce_logs.event_log_records 
                    WHERE timestamp_field > NOW() - INTERVAL '24 hours'
                    AND user_id IS NOT NULL
                """)
                self.unique_users_active.set(unique_users or 0)
                
                # API calls by type in last hour
                api_calls = await conn.fetch("""
                    SELECT api_type, COUNT(*) as count 
                    FROM salesforce_logs.event_log_records 
                    WHERE api_type IS NOT NULL 
                    AND timestamp_field > NOW() - INTERVAL '1 hour'
                    GROUP BY api_type
                """)
                
                # Clear previous API type metrics
                self.api_calls_by_type.clear()
                for row in api_calls:
                    self.api_calls_by_type.labels(api_type=row['api_type']).set(row['count'])
                
                # Top errors
                top_errors = await conn.fetch("""
                    SELECT md5(error_message) as error_hash, COUNT(*) as count
                    FROM salesforce_logs.event_log_records 
                    WHERE error_message IS NOT NULL 
                    AND timestamp_field > NOW() - INTERVAL '1 hour'
                    GROUP BY error_message
                    ORDER BY count DESC
                    LIMIT 10
                """)
                
                self.top_errors.clear()
                for row in top_errors:
                    self.top_errors.labels(error_hash=row['error_hash']).set(row['count'])
                
                # Data export volume
                export_volume = await conn.fetchval("""
                    SELECT COALESCE(SUM(rows_processed), 0) 
                    FROM salesforce_logs.event_log_records 
                    WHERE operation_type = 'EXPORT' 
                    AND timestamp_field > NOW() - INTERVAL '1 hour'
                """)
                self.data_export_volume.set(export_volume or 0)
                
                # LoginAs events
                login_as_count = await conn.fetchval("""
                    SELECT COUNT(*) FROM salesforce_logs.event_log_records 
                    WHERE event_type = 'LoginAs' 
                    AND timestamp_field > NOW() - INTERVAL '1 hour'
                """)
                self.login_as_events.set(login_as_count or 0)
                
                self.logger.debug("Custom metrics collected successfully")
                
            finally:
                await conn.close()
                
        except Exception as e:
            self.logger.error(f"Failed to collect custom metrics: {e}")
    
    async def run_collector(self):
        """Run the metrics collector loop"""
        while True:
            try:
                await self.collect_metrics()
                await asyncio.sleep(60)  # Collect every minute
            except Exception as e:
                self.logger.error(f"Metrics collection error: {e}")
                await asyncio.sleep(60)
    
    def start_server(self, port: int):
        """Start the metrics HTTP server"""
        start_http_server(port, registry=self.registry)
        self.logger.info(f"Custom metrics server started on port {port}")


async def main():
    """Main entry point for the custom exporter"""
    config = Config.from_env()
    exporter = SalesforceMetricsExporter(config)
    
    # Start HTTP server
    exporter.start_server(8081)
    
    # Run collector
    await exporter.run_collector()


if __name__ == "__main__":
    asyncio.run(main())
```

This monitoring setup provides:

1. **Comprehensive Dashboards**: 
   - Business metrics and KPIs
   - Performance and infrastructure monitoring
   - Security and audit tracking

2. **Proactive Alerting**:
   - Multi-channel notifications (Email, Slack, PagerDuty)
   - Severity-based routing
   - Intelligent inhibition rules

3. **Custom Metrics**:
   - Business-specific monitoring
   - Security event tracking
   - Performance analytics

4. **Production-Ready Features**:
   - Scalable metric collection
   - Error handling and recovery
   - Configurable thresholds and timeouts