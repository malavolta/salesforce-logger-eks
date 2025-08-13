-- Migration: Create API Calls table and related structures
-- Version: 002
-- Description: Create comprehensive table for storing normalized API call data from Salesforce Event Logs

-- Create api_calls table
CREATE TABLE IF NOT EXISTS api_calls (
    id BIGSERIAL PRIMARY KEY,
    
    -- Primary identifiers
    request_id VARCHAR(50) NOT NULL,
    event_log_id VARCHAR(18) NOT NULL,
    event_type VARCHAR(20) NOT NULL CHECK (event_type IN ('API', 'RestApi')),
    
    -- Timing information
    timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
    timestamp_derived TIMESTAMP WITH TIME ZONE,
    run_time INTEGER, -- milliseconds
    cpu_time INTEGER, -- milliseconds
    db_total_time BIGINT, -- microseconds
    db_cpu_time BIGINT, -- microseconds
    
    -- Request details
    uri TEXT,
    method VARCHAR(10), -- HTTP method
    method_name VARCHAR(100), -- SOAP method name
    api_type VARCHAR(10), -- S=SOAP, P=Partner
    api_version DECIMAL(4,1), -- API version like 64.0
    media_type VARCHAR(100), -- Content-Type
    
    -- Response details
    status_code INTEGER,
    request_status VARCHAR(5), -- S=Success, F=Failure
    request_size INTEGER, -- bytes
    response_size INTEGER, -- bytes
    
    -- User and organization
    organization_id VARCHAR(18) NOT NULL,
    user_id VARCHAR(18) NOT NULL,
    user_id_derived VARCHAR(20),
    user_type VARCHAR(20),
    session_key VARCHAR(50),
    login_key VARCHAR(50),
    
    -- Data processing details
    entity_name VARCHAR(100),
    rows_processed DECIMAL(10,1),
    number_fields DECIMAL(10,1),
    db_blocks DECIMAL(10,1),
    
    -- Client information
    client_name TEXT,
    client_ip INET,
    connected_app_id VARCHAR(18),
    user_agent TEXT,
    
    -- Error handling
    exception_message TEXT,
    
    -- Processing metadata
    processed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    processing_run_id UUID,
    
    -- Additional fields
    uri_id_derived VARCHAR(100),
    query TEXT,
    
    -- Computed columns for easier querying
    endpoint_normalized VARCHAR(500) GENERATED ALWAYS AS (
        CASE 
            WHEN uri IS NOT NULL THEN
                regexp_replace(
                    regexp_replace(
                        regexp_replace(uri, '/v\d+\.\d+/sobjects/\w+/[a-zA-Z0-9]{15,18}', '/vX.X/sobjects/{object}/{id}', 'g'),
                        '/v\d+\.\d+/sobjects/\w+/describe', '/vX.X/sobjects/{object}/describe', 'g'
                    ),
                    '/v\d+\.\d+/', '/vX.X/', 'g'
                )
            ELSE NULL
        END
    ) STORED,
    
    is_successful BOOLEAN GENERATED ALWAYS AS (
        CASE 
            WHEN status_code IS NOT NULL THEN (status_code >= 200 AND status_code < 300)
            WHEN request_status IS NOT NULL THEN (request_status = 'S')
            ELSE FALSE
        END
    ) STORED,
    
    response_time_seconds DECIMAL(10,3) GENERATED ALWAYS AS (
        CASE WHEN run_time IS NOT NULL THEN run_time::DECIMAL / 1000.0 ELSE NULL END
    ) STORED
);

-- Indexes for performance
CREATE INDEX IF NOT EXISTS idx_api_calls_timestamp ON api_calls (timestamp);
CREATE INDEX IF NOT EXISTS idx_api_calls_org_user ON api_calls (organization_id, user_id);
CREATE INDEX IF NOT EXISTS idx_api_calls_event_type ON api_calls (event_type);
CREATE INDEX IF NOT EXISTS idx_api_calls_endpoint ON api_calls (endpoint_normalized) WHERE endpoint_normalized IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_api_calls_status_code ON api_calls (status_code) WHERE status_code IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_api_calls_method ON api_calls (method) WHERE method IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_api_calls_entity ON api_calls (entity_name) WHERE entity_name IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_api_calls_client_ip ON api_calls (client_ip) WHERE client_ip IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_api_calls_is_successful ON api_calls (is_successful);
CREATE INDEX IF NOT EXISTS idx_api_calls_processing_run ON api_calls (processing_run_id);

-- Composite indexes for common query patterns
CREATE INDEX IF NOT EXISTS idx_api_calls_time_endpoint ON api_calls (timestamp, endpoint_normalized);
CREATE INDEX IF NOT EXISTS idx_api_calls_time_status ON api_calls (timestamp, is_successful);
CREATE INDEX IF NOT EXISTS idx_api_calls_time_user ON api_calls (timestamp, user_id);
CREATE INDEX IF NOT EXISTS idx_api_calls_org_time ON api_calls (organization_id, timestamp);

-- Unique constraint to prevent duplicates
CREATE UNIQUE INDEX IF NOT EXISTS idx_api_calls_unique ON api_calls (request_id, event_log_id);

-- Create event_log_files table for tracking processed files
CREATE TABLE IF NOT EXISTS event_log_files (
    id BIGSERIAL PRIMARY KEY,
    event_log_id VARCHAR(18) NOT NULL UNIQUE,
    event_type VARCHAR(20) NOT NULL,
    log_date TIMESTAMP WITH TIME ZONE NOT NULL,
    log_file_url TEXT,
    file_size INTEGER,
    created_date TIMESTAMP WITH TIME ZONE,
    records_count INTEGER,
    processed BOOLEAN DEFAULT FALSE,
    processing_timestamp TIMESTAMP WITH TIME ZONE,
    processing_run_id UUID,
    parsing_errors INTEGER DEFAULT 0,
    processing_status VARCHAR(20) DEFAULT 'pending',
    
    CONSTRAINT chk_processing_status CHECK (processing_status IN ('pending', 'processing', 'completed', 'failed'))
);

-- Indexes for event_log_files
CREATE INDEX IF NOT EXISTS idx_event_log_files_log_date ON event_log_files (log_date);
CREATE INDEX IF NOT EXISTS idx_event_log_files_event_type ON event_log_files (event_type);
CREATE INDEX IF NOT EXISTS idx_event_log_files_processed ON event_log_files (processed);
CREATE INDEX IF NOT EXISTS idx_event_log_files_processing_run ON event_log_files (processing_run_id);
CREATE INDEX IF NOT EXISTS idx_event_log_files_status ON event_log_files (processing_status);

-- Create processing_runs table for tracking batch processing
CREATE TABLE IF NOT EXISTS processing_runs (
    run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    started_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMP WITH TIME ZONE,
    status VARCHAR(20) NOT NULL DEFAULT 'running',
    logs_processed INTEGER DEFAULT 0,
    records_processed INTEGER DEFAULT 0,
    errors_count INTEGER DEFAULT 0,
    error_details TEXT,
    metadata JSONB DEFAULT '{}',
    
    CONSTRAINT chk_processing_run_status CHECK (status IN ('running', 'completed', 'failed'))
);

-- Index for processing_runs
CREATE INDEX IF NOT EXISTS idx_processing_runs_started_at ON processing_runs (started_at);
CREATE INDEX IF NOT EXISTS idx_processing_runs_status ON processing_runs (status);

-- Create materialized view for API metrics aggregation
CREATE MATERIALIZED VIEW IF NOT EXISTS api_metrics_hourly AS
SELECT 
    DATE_TRUNC('hour', timestamp) as hour_bucket,
    organization_id,
    event_type,
    endpoint_normalized,
    method,
    status_code,
    is_successful,
    COUNT(*) as total_calls,
    COUNT(*) FILTER (WHERE is_successful) as successful_calls,
    COUNT(*) FILTER (WHERE NOT is_successful) as failed_calls,
    AVG(response_time_seconds) as avg_response_time_seconds,
    PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY response_time_seconds) as p50_response_time_seconds,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds) as p95_response_time_seconds,
    PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY response_time_seconds) as p99_response_time_seconds,
    SUM(COALESCE(request_size, 0) + COALESCE(response_size, 0)) as total_bytes_transferred,
    COUNT(DISTINCT user_id) as unique_users,
    MIN(timestamp) as period_start,
    MAX(timestamp) as period_end
FROM api_calls
GROUP BY 
    hour_bucket, organization_id, event_type, endpoint_normalized, 
    method, status_code, is_successful
WITH DATA;

-- Index for the materialized view
CREATE INDEX IF NOT EXISTS idx_api_metrics_hourly_bucket ON api_metrics_hourly (hour_bucket);
CREATE INDEX IF NOT EXISTS idx_api_metrics_hourly_org ON api_metrics_hourly (organization_id);
CREATE INDEX IF NOT EXISTS idx_api_metrics_hourly_endpoint ON api_metrics_hourly (endpoint_normalized);

-- Create function to refresh the materialized view
CREATE OR REPLACE FUNCTION refresh_api_metrics_hourly()
RETURNS VOID AS $$
BEGIN
    REFRESH MATERIALIZED VIEW CONCURRENTLY api_metrics_hourly;
END;
$$ LANGUAGE plpgsql;

-- Create a function to get API call statistics
CREATE OR REPLACE FUNCTION get_api_stats(
    start_time TIMESTAMP WITH TIME ZONE DEFAULT NOW() - INTERVAL '24 hours',
    end_time TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    org_id VARCHAR(18) DEFAULT NULL
)
RETURNS TABLE (
    total_calls BIGINT,
    successful_calls BIGINT,
    failed_calls BIGINT,
    unique_endpoints INTEGER,
    unique_users INTEGER,
    avg_response_time_ms NUMERIC,
    p95_response_time_ms NUMERIC,
    top_endpoints JSON
) AS $$
BEGIN
    RETURN QUERY
    WITH stats AS (
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE is_successful) as success,
            COUNT(*) FILTER (WHERE NOT is_successful) as failure,
            COUNT(DISTINCT endpoint_normalized) as endpoints,
            COUNT(DISTINCT user_id) as users,
            AVG(response_time_seconds * 1000) as avg_ms,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p95_ms
        FROM api_calls 
        WHERE timestamp >= start_time 
          AND timestamp <= end_time
          AND (org_id IS NULL OR organization_id = org_id)
    ),
    top_eps AS (
        SELECT json_agg(json_build_object(
            'endpoint', endpoint_normalized,
            'calls', call_count,
            'avg_response_time_ms', avg_time_ms
        )) as top_list
        FROM (
            SELECT 
                endpoint_normalized,
                COUNT(*) as call_count,
                AVG(response_time_seconds * 1000) as avg_time_ms
            FROM api_calls
            WHERE timestamp >= start_time 
              AND timestamp <= end_time
              AND (org_id IS NULL OR organization_id = org_id)
              AND endpoint_normalized IS NOT NULL
            GROUP BY endpoint_normalized
            ORDER BY call_count DESC
            LIMIT 10
        ) t
    )
    SELECT 
        s.total,
        s.success,
        s.failure,
        s.endpoints,
        s.users,
        s.avg_ms,
        s.p95_ms,
        t.top_list
    FROM stats s
    CROSS JOIN top_eps t;
END;
$$ LANGUAGE plpgsql;

-- Create indexes to support the stats function
CREATE INDEX IF NOT EXISTS idx_api_calls_stats_query ON api_calls (timestamp, organization_id, is_successful, endpoint_normalized);

-- Add comments for documentation
COMMENT ON TABLE api_calls IS 'Normalized API call data from Salesforce Event Log Files';
COMMENT ON COLUMN api_calls.request_id IS 'Unique identifier for the API request';
COMMENT ON COLUMN api_calls.event_log_id IS 'ID of the source EventLogFile record';
COMMENT ON COLUMN api_calls.endpoint_normalized IS 'Computed normalized endpoint for grouping and metrics';
COMMENT ON COLUMN api_calls.is_successful IS 'Computed boolean indicating if the call was successful';
COMMENT ON COLUMN api_calls.response_time_seconds IS 'Computed response time in seconds';

COMMENT ON TABLE event_log_files IS 'Tracks EventLogFile records and their processing status';
COMMENT ON TABLE processing_runs IS 'Tracks batch processing runs for audit and monitoring';
COMMENT ON MATERIALIZED VIEW api_metrics_hourly IS 'Hourly aggregated metrics for API calls';

-- Grant appropriate permissions
GRANT SELECT, INSERT, UPDATE ON api_calls TO sfadmin;
GRANT SELECT, INSERT, UPDATE ON event_log_files TO sfadmin;
GRANT SELECT, INSERT, UPDATE ON processing_runs TO sfadmin;
GRANT SELECT ON api_metrics_hourly TO sfadmin;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO sfadmin;