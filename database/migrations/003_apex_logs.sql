-- Migration: Add support for Apex Execution and Callout logs
-- Version: 3.0.0
-- Date: 2025-08-13

-- Table for Apex Execution logs
CREATE TABLE IF NOT EXISTS apex_executions (
    id SERIAL PRIMARY KEY,
    request_id VARCHAR(255) NOT NULL,
    event_log_id VARCHAR(255),
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    organization_id VARCHAR(255),
    user_id VARCHAR(255),
    
    -- Performance metrics
    run_time INTEGER,
    cpu_time INTEGER,
    exec_time INTEGER,
    db_total_time INTEGER,
    callout_time INTEGER,
    
    -- Execution context
    entry_point VARCHAR(500),
    quiddity VARCHAR(100),
    uri TEXT,
    
    -- Governor limits
    number_soql_queries INTEGER,
    number_dml_statements INTEGER,
    number_dml_rows INTEGER,
    
    -- Flags
    is_long_running_request BOOLEAN DEFAULT FALSE,
    
    -- Client info
    client_ip VARCHAR(45),
    session_key VARCHAR(255),
    
    -- Processing metadata
    processed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    processing_run_id UUID,
    
    -- Indexes for common queries
    CONSTRAINT apex_exec_unique UNIQUE (request_id, event_log_id)
);

-- Indexes for apex_executions
CREATE INDEX IF NOT EXISTS idx_apex_exec_timestamp ON apex_executions(timestamp);
CREATE INDEX IF NOT EXISTS idx_apex_exec_org ON apex_executions(organization_id);
CREATE INDEX IF NOT EXISTS idx_apex_exec_user ON apex_executions(user_id);
CREATE INDEX IF NOT EXISTS idx_apex_exec_entry_point ON apex_executions(entry_point);
CREATE INDEX IF NOT EXISTS idx_apex_exec_cpu_time ON apex_executions(cpu_time);
CREATE INDEX IF NOT EXISTS idx_apex_exec_run_time ON apex_executions(run_time);

-- Table for Apex Callout logs
CREATE TABLE IF NOT EXISTS apex_callouts (
    id SERIAL PRIMARY KEY,
    request_id VARCHAR(255) NOT NULL,
    event_log_id VARCHAR(255),
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    organization_id VARCHAR(255),
    user_id VARCHAR(255),
    
    -- Callout details
    url TEXT,
    method VARCHAR(10),
    type VARCHAR(50),
    
    -- Performance
    time INTEGER, -- Response time in ms
    run_time INTEGER,
    cpu_time INTEGER,
    
    -- Request/Response
    request_size INTEGER,
    response_size INTEGER,
    status_code INTEGER,
    success BOOLEAN,
    
    -- Client info
    client_ip VARCHAR(45),
    session_key VARCHAR(255),
    
    -- Processing metadata
    processed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    processing_run_id UUID,
    
    CONSTRAINT apex_callout_unique UNIQUE (request_id, event_log_id)
);

-- Indexes for apex_callouts
CREATE INDEX IF NOT EXISTS idx_apex_callout_timestamp ON apex_callouts(timestamp);
CREATE INDEX IF NOT EXISTS idx_apex_callout_url ON apex_callouts(url);
CREATE INDEX IF NOT EXISTS idx_apex_callout_method ON apex_callouts(method);
CREATE INDEX IF NOT EXISTS idx_apex_callout_status ON apex_callouts(status_code);
CREATE INDEX IF NOT EXISTS idx_apex_callout_success ON apex_callouts(success);
CREATE INDEX IF NOT EXISTS idx_apex_callout_time ON apex_callouts(time);

-- View for Apex performance metrics
CREATE OR REPLACE VIEW apex_performance_metrics AS
SELECT 
    DATE_TRUNC('hour', timestamp) as hour,
    entry_point,
    COUNT(*) as execution_count,
    AVG(run_time) as avg_run_time,
    AVG(cpu_time) as avg_cpu_time,
    AVG(db_total_time) as avg_db_time,
    MAX(run_time) as max_run_time,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY run_time) as p95_run_time,
    AVG(number_soql_queries) as avg_soql_queries,
    SUM(CASE WHEN is_long_running_request THEN 1 ELSE 0 END) as long_running_count
FROM apex_executions
GROUP BY DATE_TRUNC('hour', timestamp), entry_point;

-- View for Apex callout metrics
CREATE OR REPLACE VIEW apex_callout_metrics AS
SELECT 
    DATE_TRUNC('hour', timestamp) as hour,
    CASE 
        WHEN url LIKE '%salesforce.com%' THEN 'Salesforce'
        WHEN url LIKE '%google%' THEN 'Google'
        WHEN url LIKE '%aws%' THEN 'AWS'
        ELSE 'Other'
    END as service_category,
    method,
    COUNT(*) as callout_count,
    AVG(time) as avg_response_time,
    MAX(time) as max_response_time,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY time) as p95_response_time,
    SUM(CASE WHEN success THEN 1 ELSE 0 END)::FLOAT / COUNT(*) * 100 as success_rate,
    SUM(request_size) as total_request_bytes,
    SUM(response_size) as total_response_bytes
FROM apex_callouts
GROUP BY DATE_TRUNC('hour', timestamp), service_category, method;

-- Function to get Apex stats
CREATE OR REPLACE FUNCTION get_apex_stats(
    start_time TIMESTAMP WITH TIME ZONE,
    end_time TIMESTAMP WITH TIME ZONE,
    org_id VARCHAR DEFAULT NULL
)
RETURNS TABLE (
    total_executions BIGINT,
    avg_cpu_time NUMERIC,
    avg_db_time NUMERIC,
    total_soql_queries BIGINT,
    total_callouts BIGINT,
    callout_success_rate NUMERIC,
    top_entry_points JSONB
) AS $$
BEGIN
    RETURN QUERY
    WITH exec_stats AS (
        SELECT 
            COUNT(*) as exec_count,
            AVG(cpu_time) as avg_cpu,
            AVG(db_total_time) as avg_db,
            SUM(number_soql_queries) as total_soql
        FROM apex_executions
        WHERE timestamp BETWEEN start_time AND end_time
        AND (org_id IS NULL OR organization_id = org_id)
    ),
    callout_stats AS (
        SELECT 
            COUNT(*) as callout_count,
            SUM(CASE WHEN success THEN 1 ELSE 0 END)::FLOAT / NULLIF(COUNT(*), 0) * 100 as success_rate
        FROM apex_callouts
        WHERE timestamp BETWEEN start_time AND end_time
        AND (org_id IS NULL OR organization_id = org_id)
    ),
    top_entries AS (
        SELECT jsonb_agg(
            jsonb_build_object(
                'entry_point', entry_point,
                'count', count,
                'avg_cpu_time', avg_cpu_time
            )
        ) as entries
        FROM (
            SELECT 
                entry_point,
                COUNT(*) as count,
                AVG(cpu_time) as avg_cpu_time
            FROM apex_executions
            WHERE timestamp BETWEEN start_time AND end_time
            AND (org_id IS NULL OR organization_id = org_id)
            GROUP BY entry_point
            ORDER BY count DESC
            LIMIT 5
        ) t
    )
    SELECT 
        exec_stats.exec_count,
        ROUND(exec_stats.avg_cpu, 2),
        ROUND(exec_stats.avg_db, 2),
        exec_stats.total_soql,
        callout_stats.callout_count,
        ROUND(callout_stats.success_rate, 2),
        top_entries.entries
    FROM exec_stats, callout_stats, top_entries;
END;
$$ LANGUAGE plpgsql;

-- Grants
GRANT SELECT, INSERT, UPDATE ON apex_executions TO sfadmin;
GRANT SELECT, INSERT, UPDATE ON apex_callouts TO sfadmin;
GRANT SELECT ON apex_performance_metrics TO sfadmin;
GRANT SELECT ON apex_callout_metrics TO sfadmin;
GRANT EXECUTE ON FUNCTION get_apex_stats TO sfadmin;