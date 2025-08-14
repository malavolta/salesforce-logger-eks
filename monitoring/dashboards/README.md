# Nebula Logger Grafana Dashboard

This directory contains a comprehensive Grafana dashboard for monitoring Nebula Logger data stored in PostgreSQL.

## Files

- `nebula-logger-dashboard.json` - Complete Grafana dashboard configuration
- `nebula-logger-datasource.yml` - PostgreSQL datasource configuration
- `README.md` - This documentation file

## Dashboard Features

### 1. Error Analysis Panel
- **Error & Warning Count**: Real-time count of ERROR and WARN level entries
- **Error Frequency Over Time**: Time series graph showing error trends
- **Recent Errors & Warnings**: Table showing the most recent errors with details
- **Log Level Distribution**: Pie chart showing distribution of all logging levels

### 2. Log Activity Overview
- **Total Logs**: Count of log containers in nebula_log table
- **Total Log Entries**: Count of individual entries in nebula_log_entry table
- **Log Activity per Hour**: Histogram showing logging activity patterns
- **Average Entries per Log**: Performance metric showing log container efficiency

### 3. Error Details Table
- Filterable table with recent errors and warnings
- Color-coded by severity (ERROR=red, WARN=yellow)
- Sortable by timestamp (descending by default)
- Truncated messages for readability

### 4. Tag Analysis
- **Top 10 Most Used Tags**: Bar chart showing tag popularity
- Based on nebula_logger_tag and nebula_log_entry_tag relationships

### 5. Performance Metrics
- **Duration Metrics**: Average duration over time for entries with performance data
- Based on duration_milliseconds__c field when available

### 6. Log Timeline
- **Complete Log Timeline**: Comprehensive view of all log entries
- Filterable by all columns
- Shows timestamp, level, message, log ID, and exception details

## Setup Instructions

### 1. Configure PostgreSQL Datasource

Option A: Import the datasource configuration file
```bash
# Copy the datasource file to Grafana provisioning directory
cp nebula-logger-datasource.yml /etc/grafana/provisioning/datasources/
```

Option B: Manual configuration in Grafana UI
1. Go to Configuration > Data Sources
2. Add new PostgreSQL datasource
3. Configure connection:
   - **Name**: postgres-nebula
   - **Host**: localhost:15432
   - **Database**: salesforce_logs
   - **User**: sfadmin
   - **Password**: sfpass123
   - **SSL Mode**: disable

### 2. Import Dashboard

Option A: Import via Grafana UI
1. Go to Dashboards > Import
2. Upload the `nebula-logger-dashboard.json` file
3. Select the postgres-nebula datasource
4. Click Import

Option B: Copy to provisioning directory
```bash
# Copy dashboard to Grafana provisioning directory
cp nebula-logger-dashboard.json /etc/grafana/provisioning/dashboards/
```

### 3. Database Requirements

The dashboard assumes the following PostgreSQL tables exist with data:

- `nebula_log` - Main log containers
- `nebula_log_entry` - Individual log entries with:
  - `timestamp__c` (timestamp)
  - `logging_level__c` (ERROR, WARN, INFO, DEBUG)
  - `message__c` (log message)
  - `log__c` (foreign key to nebula_log)
  - `duration_milliseconds__c` (optional performance data)
  - `exception_type__c` (optional exception info)
  - `exception_message__c` (optional exception details)
- `nebula_logger_tag` - Available tags
- `nebula_log_entry_tag` - Tag associations

## Dashboard Configuration

### Time Range
- Default: Last 6 hours
- Configurable via time picker in top-right corner

### Auto-refresh
- Default: 5 seconds
- Options: 5s, 10s, 30s, 1m, 5m, 15m, 30m, 1h, 2h, 1d

### Theme
- Optimized for dark theme
- Works with light theme as well

### Responsive Layout
- Panels automatically adjust for different screen sizes
- Mobile-friendly design

## Key SQL Queries Used

### Error Count
```sql
SELECT COUNT(*) FROM nebula_log_entry 
WHERE logging_level__c IN ('ERROR', 'WARN')
```

### Log Level Distribution
```sql
SELECT logging_level__c, COUNT(*) 
FROM nebula_log_entry 
GROUP BY logging_level__c 
ORDER BY COUNT(*) DESC
```

### Tag Usage
```sql
SELECT t.name, COUNT(et.id) as usage_count 
FROM nebula_logger_tag t 
LEFT JOIN nebula_log_entry_tag et ON t.salesforce_id = et.tag__c 
GROUP BY t.name 
ORDER BY usage_count DESC
```

### Error Timeline
```sql
SELECT timestamp__c, logging_level__c, message__c, log__c 
FROM nebula_log_entry 
WHERE logging_level__c IN ('ERROR', 'WARN') 
ORDER BY timestamp__c DESC
```

## Troubleshooting

### Common Issues

1. **No data showing**
   - Verify PostgreSQL connection settings
   - Check that tables contain data
   - Confirm database user has SELECT permissions

2. **Time range issues**
   - Ensure timestamp__c field contains valid timestamps
   - Check timezone settings in both Grafana and PostgreSQL

3. **Dashboard not loading**
   - Verify datasource UID matches "postgres-nebula"
   - Check Grafana logs for import errors

4. **Performance issues**
   - Consider adding indexes on timestamp__c and logging_level__c
   - Limit large queries with appropriate time ranges

### Optimization Recommendations

1. **Database Indexes**
```sql
CREATE INDEX idx_nebula_log_entry_timestamp ON nebula_log_entry(timestamp__c);
CREATE INDEX idx_nebula_log_entry_level ON nebula_log_entry(logging_level__c);
CREATE INDEX idx_nebula_log_entry_log_id ON nebula_log_entry(log__c);
```

2. **Query Performance**
   - Use appropriate time ranges to limit data volume
   - Consider materialized views for complex aggregations
   - Monitor query performance in PostgreSQL logs

3. **Dashboard Performance**
   - Adjust refresh intervals based on data update frequency
   - Use query caching in Grafana when appropriate
   - Limit the number of rows returned in table panels

## Support

For issues specific to this dashboard:
1. Check the Grafana server logs
2. Verify PostgreSQL connectivity
3. Ensure all required database tables exist and contain data
4. Confirm datasource configuration matches your environment

For Nebula Logger specific questions, refer to the Nebula Logger documentation.