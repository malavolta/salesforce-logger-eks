-- Migration: Performance Optimization for Large Scale Data Processing
-- Version: 004
-- Description: Implement partitioning, advanced indexing, and performance optimizations for 100,000+ records

-- Enable extensions for better performance
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;
CREATE EXTENSION IF NOT EXISTS btree_gin;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- Create partitioned table for api_calls (time-based partitioning)
-- This dramatically improves query performance on large datasets
DO $$
BEGIN
    -- Check if we need to convert existing table to partitioned
    IF EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'api_calls' AND table_schema = 'public') THEN
        -- Create new partitioned table
        EXECUTE 'CREATE TABLE api_calls_partitioned (
            id BIGSERIAL,
            request_id VARCHAR(50) NOT NULL,
            event_log_id VARCHAR(18) NOT NULL,
            event_type VARCHAR(20) NOT NULL CHECK (event_type IN (''API'', ''RestApi'')),
            timestamp TIMESTAMP WITH TIME ZONE NOT NULL,
            timestamp_derived TIMESTAMP WITH TIME ZONE,
            run_time INTEGER,
            cpu_time INTEGER,
            db_total_time BIGINT,
            db_cpu_time BIGINT,
            uri TEXT,
            method VARCHAR(10),
            method_name VARCHAR(100),
            api_type VARCHAR(10),
            api_version DECIMAL(4,1),
            media_type VARCHAR(100),
            status_code INTEGER,
            request_status VARCHAR(5),
            request_size INTEGER,
            response_size INTEGER,
            organization_id VARCHAR(18) NOT NULL,
            user_id VARCHAR(18) NOT NULL,
            user_id_derived VARCHAR(20),
            user_type VARCHAR(20),
            session_key VARCHAR(50),
            login_key VARCHAR(50),
            entity_name VARCHAR(100),
            rows_processed DECIMAL(10,1),
            number_fields DECIMAL(10,1),
            db_blocks DECIMAL(10,1),
            client_name TEXT,
            client_ip INET,
            connected_app_id VARCHAR(18),
            user_agent TEXT,
            exception_message TEXT,
            processed_at TIMESTAMP WITH TIME ZONE NOT NULL DEFAULT NOW(),
            processing_run_id UUID,
            uri_id_derived VARCHAR(100),
            query TEXT,
            endpoint_normalized VARCHAR(500) GENERATED ALWAYS AS (
                CASE 
                    WHEN uri IS NOT NULL THEN
                        regexp_replace(
                            regexp_replace(
                                regexp_replace(uri, ''/v\d+\.\d+/sobjects/\w+/[a-zA-Z0-9]{15,18}'', ''/vX.X/sobjects/{object}/{id}'', ''g''),
                                ''/v\d+\.\d+/sobjects/\w+/describe'', ''/vX.X/sobjects/{object}/describe'', ''g''
                            ),
                            ''/v\d+\.\d+/'', ''/vX.X/'', ''g''
                        )
                    ELSE NULL
                END
            ) STORED,
            is_successful BOOLEAN GENERATED ALWAYS AS (
                CASE 
                    WHEN status_code IS NOT NULL THEN (status_code >= 200 AND status_code < 300)
                    WHEN request_status IS NOT NULL THEN (request_status = ''S'')
                    ELSE FALSE
                END
            ) STORED,
            response_time_seconds DECIMAL(10,3) GENERATED ALWAYS AS (
                CASE WHEN run_time IS NOT NULL THEN run_time::DECIMAL / 1000.0 ELSE NULL END
            ) STORED
        ) PARTITION BY RANGE (timestamp)';
        
        -- Create staging table for COPY operations
        EXECUTE 'CREATE TABLE IF NOT EXISTS api_calls_staging (LIKE api_calls_partitioned INCLUDING ALL)';
        
        RAISE NOTICE 'Created partitioned api_calls table structure';
    END IF;
END $$;

-- Function to create monthly partitions automatically
CREATE OR REPLACE FUNCTION create_monthly_partition(table_name TEXT, start_date DATE)
RETURNS VOID AS $$
DECLARE
    partition_name TEXT;
    end_date DATE;
BEGIN
    partition_name := table_name || '_' || to_char(start_date, 'YYYY_MM');
    end_date := start_date + INTERVAL '1 month';
    
    EXECUTE format('CREATE TABLE IF NOT EXISTS %I PARTITION OF %I 
                   FOR VALUES FROM (%L) TO (%L)',
                   partition_name, table_name, start_date, end_date);
    
    -- Create indexes on the partition
    EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON %I (timestamp, organization_id)',
                   'idx_' || partition_name || '_timestamp_org', partition_name);
    
    EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON %I (endpoint_normalized, is_successful) 
                   WHERE endpoint_normalized IS NOT NULL',
                   'idx_' || partition_name || '_endpoint_success', partition_name);
    
    EXECUTE format('CREATE INDEX IF NOT EXISTS %I ON %I (user_id, timestamp)',
                   'idx_' || partition_name || '_user_time', partition_name);
    
    RAISE NOTICE 'Created partition: %', partition_name;
END;
$$ LANGUAGE plpgsql;

-- Create partitions for current month and next 6 months
DO $$
DECLARE
    current_month DATE := date_trunc('month', CURRENT_DATE);
    i INTEGER;
BEGIN
    FOR i IN 0..6 LOOP
        PERFORM create_monthly_partition('api_calls_partitioned', current_month + (i || ' months')::INTERVAL);
    END LOOP;
END $$;

-- Create procedure to automatically create future partitions
CREATE OR REPLACE FUNCTION maintain_partitions()
RETURNS VOID AS $$
DECLARE
    max_partition_date DATE;
    target_date DATE;
BEGIN
    -- Find the latest partition
    SELECT MAX(schemaname||'.'||tablename) INTO max_partition_date
    FROM pg_tables 
    WHERE tablename LIKE 'api_calls_partitioned_%';
    
    -- Create partitions for next 3 months if needed
    target_date := date_trunc('month', CURRENT_DATE + INTERVAL '3 months');
    
    WHILE target_date > COALESCE(max_partition_date::DATE, CURRENT_DATE) LOOP
        PERFORM create_monthly_partition('api_calls_partitioned', target_date);
        target_date := target_date + INTERVAL '1 month';
    END LOOP;
END;
$$ LANGUAGE plpgsql;

-- Advanced indexing strategies for high-performance queries
-- Partial indexes for frequently queried data (last 30 days)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_recent_timestamp 
ON api_calls (timestamp DESC) 
WHERE timestamp >= NOW() - INTERVAL '30 days';

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_recent_errors 
ON api_calls (timestamp, endpoint_normalized, status_code) 
WHERE timestamp >= NOW() - INTERVAL '7 days' AND NOT is_successful;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_recent_slow 
ON api_calls (timestamp, endpoint_normalized, response_time_seconds) 
WHERE timestamp >= NOW() - INTERVAL '24 hours' AND response_time_seconds > 1.0;

-- Gin indexes for better text search performance
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_uri_gin 
ON api_calls USING gin(uri gin_trgm_ops) 
WHERE uri IS NOT NULL;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_exception_gin 
ON api_calls USING gin(exception_message gin_trgm_ops) 
WHERE exception_message IS NOT NULL;

-- Covering indexes for common query patterns
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_metrics_covering 
ON api_calls (timestamp, endpoint_normalized) 
INCLUDE (response_time_seconds, is_successful, status_code)
WHERE timestamp >= NOW() - INTERVAL '30 days';

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_user_analysis 
ON api_calls (user_id, timestamp) 
INCLUDE (endpoint_normalized, response_time_seconds, request_size, response_size)
WHERE timestamp >= NOW() - INTERVAL '7 days';

-- Optimize materialized view for better performance
DROP MATERIALIZED VIEW IF EXISTS api_metrics_hourly;

CREATE MATERIALIZED VIEW api_metrics_hourly AS
WITH hourly_stats AS (
    SELECT 
        DATE_TRUNC('hour', timestamp) as hour_bucket,
        organization_id,
        event_type,
        endpoint_normalized,
        method,
        CASE 
            WHEN status_code BETWEEN 200 AND 299 THEN 'success'
            WHEN status_code BETWEEN 400 AND 499 THEN 'client_error'
            WHEN status_code BETWEEN 500 AND 599 THEN 'server_error'
            ELSE 'unknown'
        END as status_category,
        COUNT(*) as total_calls,
        COUNT(*) FILTER (WHERE is_successful) as successful_calls,
        COUNT(*) FILTER (WHERE NOT is_successful) as failed_calls,
        AVG(response_time_seconds) as avg_response_time_seconds,
        PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY response_time_seconds) as p50_response_time_seconds,
        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds) as p95_response_time_seconds,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY response_time_seconds) as p99_response_time_seconds,
        SUM(COALESCE(request_size, 0)) as total_request_bytes,
        SUM(COALESCE(response_size, 0)) as total_response_bytes,
        COUNT(DISTINCT user_id) as unique_users,
        COUNT(DISTINCT client_ip) as unique_ips,
        MIN(timestamp) as period_start,
        MAX(timestamp) as period_end,
        -- Error analysis
        COUNT(*) FILTER (WHERE response_time_seconds > 5.0) as slow_calls,
        COUNT(*) FILTER (WHERE response_time_seconds > 10.0) as very_slow_calls,
        array_agg(DISTINCT exception_message) FILTER (WHERE exception_message IS NOT NULL) as error_messages
    FROM api_calls
    WHERE timestamp >= NOW() - INTERVAL '90 days'  -- Only keep 90 days for performance
    GROUP BY 
        hour_bucket, organization_id, event_type, endpoint_normalized, 
        method, status_category
)
SELECT 
    hour_bucket,
    organization_id,
    event_type,
    endpoint_normalized,
    method,
    status_category,
    total_calls,
    successful_calls,
    failed_calls,
    ROUND(avg_response_time_seconds::NUMERIC, 4) as avg_response_time_seconds,
    ROUND(p50_response_time_seconds::NUMERIC, 4) as p50_response_time_seconds,
    ROUND(p95_response_time_seconds::NUMERIC, 4) as p95_response_time_seconds,
    ROUND(p99_response_time_seconds::NUMERIC, 4) as p99_response_time_seconds,
    total_request_bytes,
    total_response_bytes,
    unique_users,
    unique_ips,
    period_start,
    period_end,
    slow_calls,
    very_slow_calls,
    error_messages,
    -- Computed metrics
    ROUND((failed_calls::NUMERIC / NULLIF(total_calls, 0)) * 100, 2) as error_rate_percent,
    ROUND(total_request_bytes::NUMERIC / NULLIF(total_calls, 0), 0) as avg_request_size_bytes,
    ROUND(total_response_bytes::NUMERIC / NULLIF(total_calls, 0), 0) as avg_response_size_bytes
FROM hourly_stats
WITH DATA;

-- Create optimized indexes for the materialized view
CREATE UNIQUE INDEX idx_api_metrics_hourly_unique 
ON api_metrics_hourly (hour_bucket, organization_id, event_type, endpoint_normalized, method, status_category);

CREATE INDEX idx_api_metrics_hourly_time_range 
ON api_metrics_hourly (hour_bucket DESC, organization_id);

CREATE INDEX idx_api_metrics_hourly_error_analysis 
ON api_metrics_hourly (hour_bucket, error_rate_percent DESC) 
WHERE error_rate_percent > 0;

CREATE INDEX idx_api_metrics_hourly_performance 
ON api_metrics_hourly (hour_bucket, p95_response_time_seconds DESC) 
WHERE p95_response_time_seconds > 1.0;

-- Enhanced statistics function with performance optimizations
CREATE OR REPLACE FUNCTION get_api_stats_optimized(
    start_time TIMESTAMP WITH TIME ZONE DEFAULT NOW() - INTERVAL '24 hours',
    end_time TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    org_id VARCHAR(18) DEFAULT NULL,
    endpoint_filter TEXT DEFAULT NULL
)
RETURNS TABLE (
    total_calls BIGINT,
    successful_calls BIGINT,
    failed_calls BIGINT,
    error_rate_percent NUMERIC,
    unique_endpoints INTEGER,
    unique_users INTEGER,
    avg_response_time_ms NUMERIC,
    p50_response_time_ms NUMERIC,
    p95_response_time_ms NUMERIC,
    p99_response_time_ms NUMERIC,
    total_bytes_transferred BIGINT,
    calls_per_minute NUMERIC,
    slow_calls_count BIGINT,
    top_endpoints JSON,
    error_distribution JSON,
    performance_breakdown JSON
) AS $$
BEGIN
    RETURN QUERY
    WITH base_stats AS (
        SELECT 
            COUNT(*) as total,
            COUNT(*) FILTER (WHERE is_successful) as success,
            COUNT(*) FILTER (WHERE NOT is_successful) as failure,
            COUNT(DISTINCT endpoint_normalized) as endpoints,
            COUNT(DISTINCT user_id) as users,
            AVG(response_time_seconds * 1000) as avg_ms,
            PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p50_ms,
            PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p95_ms,
            PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p99_ms,
            SUM(COALESCE(request_size, 0) + COALESCE(response_size, 0)) as total_bytes,
            COUNT(*) FILTER (WHERE response_time_seconds > 5.0) as slow_calls,
            EXTRACT(EPOCH FROM (end_time - start_time)) / 60.0 as duration_minutes
        FROM api_calls 
        WHERE timestamp >= start_time 
          AND timestamp <= end_time
          AND (org_id IS NULL OR organization_id = org_id)
          AND (endpoint_filter IS NULL OR endpoint_normalized ILIKE '%' || endpoint_filter || '%')
    ),
    top_endpoints_data AS (
        SELECT json_agg(json_build_object(
            'endpoint', endpoint_normalized,
            'calls', call_count,
            'avg_response_time_ms', ROUND(avg_time_ms, 2),
            'error_rate_percent', ROUND(error_rate, 2),
            'p95_response_time_ms', ROUND(p95_time_ms, 2)
        ) ORDER BY call_count DESC) as top_list
        FROM (
            SELECT 
                endpoint_normalized,
                COUNT(*) as call_count,
                AVG(response_time_seconds * 1000) as avg_time_ms,
                ROUND((COUNT(*) FILTER (WHERE NOT is_successful)::NUMERIC / COUNT(*)) * 100, 2) as error_rate,
                PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds * 1000) as p95_time_ms
            FROM api_calls
            WHERE timestamp >= start_time 
              AND timestamp <= end_time
              AND (org_id IS NULL OR organization_id = org_id)
              AND (endpoint_filter IS NULL OR endpoint_normalized ILIKE '%' || endpoint_filter || '%')
              AND endpoint_normalized IS NOT NULL
            GROUP BY endpoint_normalized
            ORDER BY call_count DESC
            LIMIT 10
        ) t
    ),
    error_dist AS (
        SELECT json_agg(json_build_object(
            'status_code', status_code,
            'count', error_count,
            'percentage', ROUND(percentage, 2)
        ) ORDER BY error_count DESC) as error_data
        FROM (
            SELECT 
                status_code,
                COUNT(*) as error_count,
                (COUNT(*)::NUMERIC / (SELECT total FROM base_stats)) * 100 as percentage
            FROM api_calls
            WHERE timestamp >= start_time 
              AND timestamp <= end_time
              AND (org_id IS NULL OR organization_id = org_id)
              AND (endpoint_filter IS NULL OR endpoint_normalized ILIKE '%' || endpoint_filter || '%')
              AND NOT is_successful
            GROUP BY status_code
            ORDER BY error_count DESC
            LIMIT 10
        ) e
    ),
    perf_breakdown AS (
        SELECT json_build_object(
            'fast_calls', COUNT(*) FILTER (WHERE response_time_seconds <= 1.0),
            'medium_calls', COUNT(*) FILTER (WHERE response_time_seconds > 1.0 AND response_time_seconds <= 5.0),
            'slow_calls', COUNT(*) FILTER (WHERE response_time_seconds > 5.0 AND response_time_seconds <= 10.0),
            'very_slow_calls', COUNT(*) FILTER (WHERE response_time_seconds > 10.0)
        ) as perf_data
        FROM api_calls
        WHERE timestamp >= start_time 
          AND timestamp <= end_time
          AND (org_id IS NULL OR organization_id = org_id)
          AND (endpoint_filter IS NULL OR endpoint_normalized ILIKE '%' || endpoint_filter || '%')
    )
    SELECT 
        s.total,
        s.success,
        s.failure,
        ROUND((s.failure::NUMERIC / NULLIF(s.total, 0)) * 100, 2),
        s.endpoints,
        s.users,
        ROUND(s.avg_ms, 2),
        ROUND(s.p50_ms, 2),
        ROUND(s.p95_ms, 2),
        ROUND(s.p99_ms, 2),
        s.total_bytes,
        ROUND(s.total / NULLIF(s.duration_minutes, 0), 2),
        s.slow_calls,
        t.top_list,
        e.error_data,
        p.perf_data
    FROM base_stats s
    CROSS JOIN top_endpoints_data t
    CROSS JOIN error_dist e
    CROSS JOIN perf_breakdown p;
END;
$$ LANGUAGE plpgsql;

-- Create function for automated maintenance
CREATE OR REPLACE FUNCTION perform_maintenance()
RETURNS TEXT AS $$
DECLARE
    result_text TEXT := '';
    old_partitions TEXT[];
    partition_name TEXT;
BEGIN
    -- Refresh materialized view
    REFRESH MATERIALIZED VIEW CONCURRENTLY api_metrics_hourly;
    result_text := result_text || 'Refreshed materialized view. ';
    
    -- Create future partitions
    PERFORM maintain_partitions();
    result_text := result_text || 'Maintained partitions. ';
    
    -- Clean up old partitions (older than 1 year)
    SELECT array_agg(schemaname||'.'||tablename) INTO old_partitions
    FROM pg_tables 
    WHERE tablename LIKE 'api_calls_partitioned_%'
    AND regexp_replace(tablename, 'api_calls_partitioned_(\d{4})_(\d{2})', '\1-\2-01')::DATE < NOW() - INTERVAL '1 year';
    
    FOREACH partition_name IN ARRAY old_partitions LOOP
        EXECUTE 'DROP TABLE IF EXISTS ' || partition_name;
        result_text := result_text || 'Dropped old partition: ' || partition_name || '. ';
    END LOOP;
    
    -- Update table statistics
    ANALYZE api_calls;
    ANALYZE api_metrics_hourly;
    result_text := result_text || 'Updated table statistics.';
    
    RETURN result_text;
END;
$$ LANGUAGE plpgsql;

-- Create automated maintenance job (requires pg_cron extension in production)
-- This would typically be set up separately in production
-- SELECT cron.schedule('api-maintenance', '0 2 * * *', 'SELECT perform_maintenance();');

-- Performance monitoring view
CREATE OR REPLACE VIEW performance_monitoring AS
SELECT 
    NOW() as snapshot_time,
    (SELECT COUNT(*) FROM api_calls WHERE timestamp >= NOW() - INTERVAL '24 hours') as calls_last_24h,
    (SELECT COUNT(*) FROM api_calls WHERE timestamp >= NOW() - INTERVAL '1 hour') as calls_last_1h,
    (SELECT AVG(response_time_seconds) FROM api_calls WHERE timestamp >= NOW() - INTERVAL '1 hour') as avg_response_time_1h,
    (SELECT PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY response_time_seconds) 
     FROM api_calls WHERE timestamp >= NOW() - INTERVAL '1 hour') as p95_response_time_1h,
    (SELECT COUNT(*) FROM api_calls WHERE timestamp >= NOW() - INTERVAL '1 hour' AND NOT is_successful) as errors_last_1h,
    (SELECT COUNT(DISTINCT user_id) FROM api_calls WHERE timestamp >= NOW() - INTERVAL '24 hours') as unique_users_24h,
    (SELECT COUNT(DISTINCT endpoint_normalized) FROM api_calls WHERE timestamp >= NOW() - INTERVAL '24 hours') as unique_endpoints_24h,
    pg_database_size(current_database()) as database_size_bytes,
    pg_total_relation_size('api_calls') as api_calls_table_size_bytes;

-- Grant permissions for the new objects
GRANT SELECT ON performance_monitoring TO sfadmin;
GRANT EXECUTE ON FUNCTION get_api_stats_optimized TO sfadmin;
GRANT EXECUTE ON FUNCTION perform_maintenance TO sfadmin;
GRANT EXECUTE ON FUNCTION maintain_partitions TO sfadmin;

-- Add comments for documentation
COMMENT ON FUNCTION create_monthly_partition IS 'Creates monthly partitions for the api_calls table';
COMMENT ON FUNCTION maintain_partitions IS 'Automatically maintains future partitions';
COMMENT ON FUNCTION get_api_stats_optimized IS 'Enhanced API statistics with performance optimizations';
COMMENT ON FUNCTION perform_maintenance IS 'Performs automated maintenance tasks';
COMMENT ON VIEW performance_monitoring IS 'Real-time performance monitoring metrics';

-- Performance tips for the application
COMMENT ON MATERIALIZED VIEW api_metrics_hourly IS 'Hourly aggregated metrics - refresh every 15 minutes for optimal performance. Use this for dashboards instead of querying api_calls directly.';

-- Commit the changes
COMMIT;