# Salesforce Logs Monitoring & Alerting

This directory contains the comprehensive monitoring and alerting configuration for the Salesforce Logs project. The setup includes Prometheus for metrics collection, AlertManager for intelligent alert routing, and Grafana for visualization.

## 🚀 Quick Start

### 1. Environment Setup

Copy the environment template and configure your settings:

```bash
cp monitoring/.env.example monitoring/.env
# Edit monitoring/.env with your specific configuration
```

### 2. Start the Monitoring Stack

```bash
# Start all monitoring services
docker-compose -f docker-compose.monitoring.yml up -d

# Check service health
docker-compose -f docker-compose.monitoring.yml ps
```

### 3. Access the Services

- **Grafana Dashboard**: http://localhost:3000 (admin/admin)
- **Prometheus**: http://localhost:9090
- **AlertManager**: http://localhost:9093
- **Application Metrics**: http://localhost:8000/metrics

## 📊 Monitoring Components

### Prometheus Configuration

**File**: `monitoring/prometheus.yml`

- **Scrape Interval**: 15 seconds
- **Evaluation Interval**: 15 seconds
- **Data Retention**: 15 days
- **Targets**:
  - Salesforce Collector (port 8000)
  - Node Exporter (port 9100)
  - PostgreSQL Exporter (port 9187)

### Alert Rules

**File**: `monitoring/prometheus/alerts.yml`

The alerting rules are organized into logical groups:

#### Critical Alerts (Immediate Response)
- **High Error Rate**: >5% API error rate over 2 minutes
- **Database Pool Exhaustion**: >80% connection pool usage
- **Slow Queries**: >5 second 95th percentile response time
- **Disk Space**: >80% disk usage
- **Memory Usage**: >90% memory usage
- **API Consecutive Failures**: 3+ consecutive failures
- **Data Staleness**: No new data in 24 hours
- **Circuit Breaker Open**: Circuit breaker triggered

#### Warning Alerts (Moderate Priority)
- **Moderate Error Rate**: 2-5% API error rate
- **Database Pool High**: 60-80% connection pool usage
- **Processing Lag**: 2-24 hours data lag
- **Data Quality Issues**: <95% quality score
- **Volume Anomalies**: >50% deviation from baseline
- **High CPU Usage**: >80% CPU usage

#### Data Quality Alerts
- **Data Incompleteness**: <95% field completeness
- **Duplicate Records**: >100 duplicates per hour
- **Schema Validation Failures**: Any validation errors
- **Critical Quality Issues**: <90% quality score

### Alert Routing

**File**: `monitoring/alertmanager/config.yml`

#### Routing Strategy

1. **Critical Alerts** → PagerDuty + Slack + Email (immediate)
2. **Warning Alerts** → Email (batched every 15 minutes)
3. **Info Alerts** → Log webhook (business hours only)

#### Team-Specific Routing

- **Database Issues** → DBA team PagerDuty
- **Security Issues** → Security team PagerDuty + Slack
- **Data Pipeline** → Data team Slack + Email
- **SLA Violations** → Management + Operations

#### Time-Based Routing

- **Business Hours** (9 AM - 5 PM, Mon-Fri): Standard escalation
- **After Hours**: Direct to on-call PagerDuty
- **Maintenance Windows**: Suppressed alerts

### Data Quality Metrics

The enhanced metrics exporter tracks comprehensive data quality:

#### Record Completeness
- Percentage of non-null fields per event type
- Field-level completeness tracking
- Threshold: 95% completeness required

#### Data Freshness
- Time since last successful data collection
- Processing lag by pipeline stage
- Threshold: 15 minutes for warnings, 24 hours for critical

#### Volume Anomalies
- Statistical anomaly detection based on historical patterns
- Compares current volume to 7-day baseline
- Threshold: 50% deviation triggers alerts

#### Processing Success Rates
- Success rate by pipeline stage
- API processing success rates
- Threshold: 90% success rate required

#### Duplicate Detection
- Exact match duplicate detection
- Based on key fields: organization_id, user_id, uri, timestamp, session_key
- Threshold: 100 duplicates per hour

#### Schema Validation
- Real-time schema validation failure tracking
- Validation rule breakdown
- Zero tolerance for schema failures

## 📈 Dashboards

### Alerts Dashboard

**File**: `monitoring/dashboards/alerts-dashboard.json`

The alerts dashboard provides:

1. **Alert Status Overview**
   - Total active alerts
   - Critical vs warning breakdown
   - Current data quality score

2. **Alert History**
   - 24-hour alert trends
   - Notification success rates
   - Alert volume by component

3. **Data Quality Visualization**
   - Completeness trends by field
   - Processing success rates
   - Volume anomaly scores

4. **Performance Metrics**
   - Error rate trends
   - Response time P95
   - System uptime

5. **Current Alert Details**
   - Live table of active alerts
   - Severity-based color coding
   - Direct links to runbooks

### Dashboard Features

- **Auto-refresh**: 30-second intervals
- **Time filtering**: 5 minutes to 30 days
- **Organization filtering**: Multi-org support
- **Severity filtering**: Filter by alert severity
- **Annotations**: Alert timeline overlay
- **Links**: Direct access to Prometheus and AlertManager

## 🔧 Configuration

### Environment Variables

Critical environment variables for alert routing:

```bash
# Email Configuration
SMTP_HOST=smtp.company.com:587
SMTP_USER=alerts@company.com
SMTP_PASSWORD=your_smtp_password

# Slack Integration
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/YOUR/SLACK/WEBHOOK

# PagerDuty Keys
PAGERDUTY_INTEGRATION_KEY=your_key_here
PAGERDUTY_DATABASE_KEY=database_team_key
PAGERDUTY_SECURITY_KEY=security_team_key

# Grafana Access
GRAFANA_URL=http://localhost:3000
```

### Alert Thresholds

Key thresholds configured to minimize alert fatigue:

| Metric | Warning | Critical | Duration |
|--------|---------|----------|----------|
| Error Rate | 2% | 5% | 2-5 minutes |
| Response Time | 2s | 5s | 3-5 minutes |
| DB Connections | 60% | 80% | 1-5 minutes |
| Memory Usage | 80% | 90% | 2-10 minutes |
| Data Lag | 2 hours | 24 hours | 10-15 minutes |
| Data Quality | 95% | 90% | 5-15 minutes |

### Inhibition Rules

Smart alert suppression prevents alert storms:

1. **Critical suppresses Warning** for same service
2. **Database down suppresses API alerts**
3. **Collector down suppresses data quality alerts**
4. **Circuit breaker open suppresses processing alerts**

## 🚨 Alert Response

### Critical Alert Response (< 5 minutes)

1. **Check Alert Details**: Review Grafana dashboard
2. **Verify Impact**: Check service health endpoints
3. **Follow Runbook**: Each alert includes runbook links
4. **Escalate if Needed**: Use PagerDuty escalation policies

### Warning Alert Response (< 30 minutes)

1. **Acknowledge Alert**: Email or Slack acknowledgment
2. **Investigate Root Cause**: Use monitoring data
3. **Plan Remediation**: Schedule fixes appropriately
4. **Monitor Trends**: Watch for pattern changes

### Common Alert Scenarios

#### High Error Rate
1. Check specific endpoints causing errors
2. Review recent deployments or changes
3. Verify external service dependencies
4. Scale resources if capacity issue

#### Data Quality Issues
1. Check data source health
2. Verify schema changes
3. Review processing pipeline logs
4. Validate data transformation logic

#### Performance Degradation
1. Check database performance metrics
2. Review query execution plans
3. Monitor resource utilization
4. Verify network connectivity

## 🔍 Troubleshooting

### Common Issues

#### Alerts Not Firing
```bash
# Check Prometheus rule evaluation
curl http://localhost:9090/api/v1/rules

# Verify metric availability
curl http://localhost:9090/api/v1/query?query=salesforce_api_calls_total

# Check AlertManager configuration
curl http://localhost:9093/api/v1/status
```

#### Missing Metrics
```bash
# Check collector health
curl http://localhost:8000/health

# Verify metrics endpoint
curl http://localhost:8000/metrics

# Check Prometheus targets
curl http://localhost:9090/api/v1/targets
```

#### Notification Issues
```bash
# Check AlertManager logs
docker logs salesforce-alertmanager

# Verify webhook URLs
curl -X POST $SLACK_WEBHOOK_URL -d '{"text":"test"}'

# Test email configuration
docker exec salesforce-alertmanager amtool config routes test
```

### Performance Tuning

#### Prometheus
- Increase retention for longer history: `--storage.tsdb.retention.time=30d`
- Adjust scrape intervals based on needs
- Use recording rules for complex queries

#### AlertManager
- Batch similar alerts: Adjust `group_interval`
- Reduce noise: Tune `repeat_interval`
- Optimize routing: Use efficient matchers

#### Grafana
- Enable query caching
- Use dashboard folders for organization
- Set appropriate auto-refresh intervals

## 📚 Integration Examples

### Custom Business Metrics

```python
from src.services.enhanced_metrics_exporter import EnhancedMetricsExporter

# Record custom KPI
await metrics_exporter.record_custom_business_metric(
    org_id="your_org",
    kpi_name="daily_active_users",
    value=1250,
    dimension="production",
    unit="count"
)
```

### Webhook Integration

```python
# Custom webhook for info alerts
import requests

def send_to_log_aggregator(alert_data):
    webhook_url = os.getenv('LOG_WEBHOOK_URL')
    response = requests.post(webhook_url, json=alert_data)
    return response.status_code == 200
```

### PagerDuty API

```python
# Custom escalation logic
import pypd

def escalate_to_manager(alert):
    pypd.api_key = os.getenv('PAGERDUTY_API_KEY')
    incident = pypd.Incident.create(
        incident_key=alert['fingerprint'],
        title=alert['summary'],
        service=pypd.Service.find_one(name='Salesforce Logs'),
        escalation_policy=pypd.EscalationPolicy.find_one(name='Manager Escalation')
    )
```

## 🔒 Security Considerations

### Sensitive Data
- Store credentials in environment variables
- Use Docker secrets for production
- Rotate API keys regularly

### Network Security
- Restrict access to monitoring ports
- Use HTTPS for external webhooks
- Implement authentication for dashboards

### Data Privacy
- Avoid logging sensitive user data
- Sanitize error messages
- Use data retention policies

## 📋 Maintenance

### Regular Tasks

#### Weekly
- Review alert trends and thresholds
- Check dashboard performance
- Verify backup and recovery procedures

#### Monthly
- Update monitoring tool versions
- Review and tune alert rules
- Analyze notification effectiveness

#### Quarterly
- Conduct alert response drills
- Review escalation procedures
- Update runbook documentation

### Capacity Planning

Monitor these metrics for scaling decisions:
- Prometheus storage growth
- AlertManager notification volume
- Grafana query performance
- Database connection pool usage

---

## 📞 Support

For monitoring issues or questions:
- **Slack**: #salesforce-logs-alerts
- **Email**: ops-team@company.com
- **Emergency**: Follow PagerDuty escalation policy
- **Documentation**: Update this README for any changes