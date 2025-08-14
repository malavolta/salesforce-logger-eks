-- Migration: Advanced Performance Indexes and Query Optimizations
-- Version: 006
-- Description: Comprehensive indexing strategy based on query analysis and performance optimization
-- Date: 2025-08-14

-- Enable extensions for advanced indexing
CREATE EXTENSION IF NOT EXISTS btree_gin;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

-- =============================================================================
-- FOREIGN KEY INDEXES
-- =============================================================================
-- These indexes are critical for JOIN performance and foreign key constraint checks

-- API Calls table foreign key indexes
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_event_log_fk 
ON api_calls (event_log_id) 
WHERE event_log_id IS NOT NULL;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_processing_run_fk 
ON api_calls (processing_run_id) 
WHERE processing_run_id IS NOT NULL;

-- Event log files foreign key indexes  
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_event_log_files_processing_run_fk 
ON event_log_files (processing_run_id) 
WHERE processing_run_id IS NOT NULL;

-- Apex executions foreign key indexes
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_event_log_fk 
ON apex_executions (event_log_id) 
WHERE event_log_id IS NOT NULL;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_processing_run_fk 
ON apex_executions (processing_run_id) 
WHERE processing_run_id IS NOT NULL;

-- Apex callouts foreign key indexes
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_callout_event_log_fk 
ON apex_callouts (event_log_id) 
WHERE event_log_id IS NOT NULL;

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_callout_processing_run_fk 
ON apex_callouts (processing_run_id) 
WHERE processing_run_id IS NOT NULL;

-- =============================================================================
-- WHERE CLAUSE OPTIMIZATION INDEXES
-- =============================================================================
-- Based on analysis of WHERE conditions in the codebase

-- Time-based filtering (most common WHERE condition)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_timestamp_range 
ON api_calls (timestamp DESC, organization_id) 
WHERE timestamp >= NOW() - INTERVAL '30 days';

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_timestamp_range 
ON apex_executions (timestamp DESC, organization_id) 
WHERE timestamp >= NOW() - INTERVAL '30 days';

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_callout_timestamp_range 
ON apex_callouts (timestamp DESC, organization_id) 
WHERE timestamp >= NOW() - INTERVAL '30 days';

-- Processing status filters
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_event_log_files_unprocessed 
ON event_log_files (processed, processing_status, log_date DESC) 
WHERE processed = FALSE OR processing_status = 'failed';

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_processing_runs_recent_status 
ON processing_runs (started_at DESC, status) 
WHERE started_at >= NOW() - INTERVAL '7 days';

-- Success/failure analysis indexes
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_error_analysis 
ON api_calls (timestamp DESC, is_successful, status_code, endpoint_normalized) 
WHERE NOT is_successful AND timestamp >= NOW() - INTERVAL '24 hours';

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_callout_success_analysis 
ON apex_callouts (timestamp DESC, success, status_code, url) 
WHERE NOT success AND timestamp >= NOW() - INTERVAL '24 hours';

-- Performance monitoring indexes
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_slow_queries 
ON api_calls (timestamp DESC, response_time_seconds, endpoint_normalized) 
WHERE response_time_seconds > 5.0 AND timestamp >= NOW() - INTERVAL '24 hours';

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_performance 
ON apex_executions (timestamp DESC, run_time, cpu_time, entry_point) 
WHERE (run_time > 10000 OR cpu_time > 5000) AND timestamp >= NOW() - INTERVAL '24 hours';

-- =============================================================================
-- JOIN OPTIMIZATION INDEXES
-- =============================================================================
-- Optimized for common JOIN patterns identified in queries

-- Multi-table analysis joins
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_join_optimization 
ON api_calls (organization_id, user_id, timestamp DESC) 
INCLUDE (endpoint_normalized, response_time_seconds, is_successful);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_join_optimization 
ON apex_executions (organization_id, user_id, timestamp DESC) 
INCLUDE (entry_point, run_time, cpu_time);

-- Event log processing joins
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_event_log_processing_join 
ON event_log_files (processing_run_id, event_type, log_date) 
INCLUDE (processed, processing_status, records_count);

-- =============================================================================
-- ORDER BY OPTIMIZATION INDEXES
-- =============================================================================
-- Based on ORDER BY clauses found in queries

-- Timestamp ordering (most common)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_timestamp_org_desc 
ON api_calls (timestamp DESC, organization_id, event_type);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_timestamp_desc 
ON apex_executions (timestamp DESC, organization_id);

CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_callout_timestamp_desc 
ON apex_callouts (timestamp DESC, organization_id);

-- Processing run ordering
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_processing_runs_started_desc 
ON processing_runs (started_at DESC, status);

-- Log date ordering
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_event_log_files_log_date_desc 
ON event_log_files (log_date DESC, event_type, processed);

-- =============================================================================
-- METRICS AND AGGREGATION INDEXES
-- =============================================================================
-- Optimized for GROUP BY and aggregation queries

-- API metrics aggregation
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_metrics_grouping 
ON api_calls (organization_id, endpoint_normalized, method, DATE_TRUNC('hour', timestamp)) 
INCLUDE (response_time_seconds, is_successful, request_size, response_size)
WHERE timestamp >= NOW() - INTERVAL '7 days';

-- User activity analysis
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_user_activity 
ON api_calls (organization_id, user_id, user_type, DATE_TRUNC('hour', timestamp)) 
INCLUDE (endpoint_normalized, is_successful)
WHERE timestamp >= NOW() - INTERVAL '24 hours';

-- Apex performance grouping
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_performance_grouping 
ON apex_executions (organization_id, entry_point, DATE_TRUNC('hour', timestamp)) 
INCLUDE (run_time, cpu_time, db_total_time, number_soql_queries)
WHERE timestamp >= NOW() - INTERVAL '7 days';

-- Client analysis
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_client_analysis 
ON api_calls (organization_id, client_ip, user_type) 
INCLUDE (timestamp, status_code)
WHERE timestamp >= NOW() - INTERVAL '24 hours' AND status_code = 401;

-- =============================================================================
-- TEXT SEARCH OPTIMIZATION INDEXES
-- =============================================================================
-- For searching URIs, error messages, and other text fields

-- URI pattern searching (existing, but ensuring it's optimized)
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_uri_pattern_search 
ON api_calls USING gin(uri gin_trgm_ops) 
WHERE uri IS NOT NULL AND LENGTH(uri) > 10;

-- Exception message searching
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_exception_search 
ON api_calls USING gin(exception_message gin_trgm_ops) 
WHERE exception_message IS NOT NULL;

-- User agent analysis
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_user_agent_search 
ON api_calls USING gin(user_agent gin_trgm_ops) 
WHERE user_agent IS NOT NULL;

-- Entry point pattern matching
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_apex_exec_entry_point_search 
ON apex_executions USING gin(entry_point gin_trgm_ops) 
WHERE entry_point IS NOT NULL;

-- =============================================================================
-- COMPOSITE FUNCTIONAL INDEXES
-- =============================================================================
-- Advanced indexes for complex query patterns

-- API call frequency analysis
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_frequency_analysis 
ON api_calls (organization_id, DATE_TRUNC('minute', timestamp), endpoint_normalized) 
WHERE timestamp >= NOW() - INTERVAL '2 hours';

-- Performance percentile calculations
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_percentile_calc 
ON api_calls (organization_id, endpoint_normalized, response_time_seconds) 
WHERE response_time_seconds IS NOT NULL AND timestamp >= NOW() - INTERVAL '24 hours';

-- Error rate calculations
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_error_rate 
ON api_calls (organization_id, endpoint_normalized, is_successful, timestamp) 
WHERE timestamp >= NOW() - INTERVAL '6 hours';

-- =============================================================================
-- CUSTOM OBJECTS PERFORMANCE INDEXES
-- =============================================================================
-- Optimized indexes for custom object tables

-- Processing run tracking for all custom objects
DO $$
DECLARE
    table_name TEXT;
BEGIN
    FOR table_name IN 
        SELECT tablename 
        FROM pg_tables 
        WHERE schemaname = 'custom_objects'
    LOOP
        -- Create processing run index for each custom object table
        EXECUTE format('CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_%I_processing_run 
                       ON custom_objects.%I (sf_processing_run_id, sf_extracted_at DESC)',
                       table_name, table_name);
        
        -- Create Salesforce ID lookup index
        EXECUTE format('CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_%I_sf_id_lookup 
                       ON custom_objects.%I (id) 
                       WHERE id IS NOT NULL',
                       table_name, table_name);
        
        -- Create extraction timestamp index
        EXECUTE format('CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_%I_extraction_time 
                       ON custom_objects.%I (sf_extracted_at DESC)',
                       table_name, table_name);
    END LOOP;
END $$;

-- =============================================================================
-- MATERIALIZED VIEW OPTIMIZATION
-- =============================================================================

-- Enhanced unique index for materialized view
DROP INDEX IF EXISTS idx_api_metrics_hourly_unique;
CREATE UNIQUE INDEX CONCURRENTLY idx_api_metrics_hourly_unique_v2 
ON api_metrics_hourly (hour_bucket, organization_id, 
                       COALESCE(event_type, ''), 
                       COALESCE(endpoint_normalized, ''), 
                       COALESCE(method, ''), 
                       COALESCE(status_category, ''));

-- Performance monitoring index
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_metrics_hourly_performance_monitoring 
ON api_metrics_hourly (hour_bucket DESC, organization_id) 
INCLUDE (total_calls, error_rate_percent, p95_response_time_seconds)
WHERE hour_bucket >= NOW() - INTERVAL '24 hours';

-- Error trending analysis
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_metrics_hourly_error_trending 
ON api_metrics_hourly (organization_id, hour_bucket DESC, error_rate_percent DESC) 
WHERE error_rate_percent > 5.0 AND hour_bucket >= NOW() - INTERVAL '7 days';

-- =============================================================================
-- COVERING INDEXES FOR COMMON QUERIES
-- =============================================================================
-- These indexes include frequently accessed columns to avoid table lookups

-- API call summary covering index
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_api_calls_summary_covering 
ON api_calls (timestamp DESC, organization_id) 
INCLUDE (event_type, endpoint_normalized, method, status_code, response_time_seconds, 
         user_id, request_size, response_size, is_successful)
WHERE timestamp >= NOW() - INTERVAL '7 days';

-- Processing run summary covering index
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_processing_runs_summary_covering 
ON processing_runs (started_at DESC, status) 
INCLUDE (completed_at, logs_processed, records_processed, errors_count);

-- Event log status covering index
CREATE INDEX CONCURRENTLY IF NOT EXISTS idx_event_log_files_status_covering 
ON event_log_files (log_date DESC, processing_status) 
INCLUDE (event_type, file_size, records_count, processed, parsing_errors);

-- =============================================================================
-- QUERY EXECUTION TIME MONITORING
-- =============================================================================

-- Create function to monitor slow queries
CREATE OR REPLACE FUNCTION monitor_slow_queries()
RETURNS TABLE (
    query_text TEXT,
    calls BIGINT,
    total_time DOUBLE PRECISION,
    mean_time DOUBLE PRECISION,
    max_time DOUBLE PRECISION,
    stddev_time DOUBLE PRECISION
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        s.query,
        s.calls,
        s.total_exec_time / 1000.0 as total_time_seconds,
        s.mean_exec_time / 1000.0 as mean_time_seconds,
        s.max_exec_time / 1000.0 as max_time_seconds,
        s.stddev_exec_time / 1000.0 as stddev_time_seconds
    FROM pg_stat_statements s
    WHERE s.mean_exec_time > 1000  -- Queries taking more than 1 second on average
    ORDER BY s.mean_exec_time DESC
    LIMIT 20;
END;
$$ LANGUAGE plpgsql;

-- Create function to get index usage statistics
CREATE OR REPLACE FUNCTION get_index_usage_stats()
RETURNS TABLE (
    schemaname TEXT,
    tablename TEXT,
    indexname TEXT,
    idx_tup_read BIGINT,
    idx_tup_fetch BIGINT,
    usage_ratio NUMERIC
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        s.schemaname,
        s.relname as tablename,
        i.indexrelname as indexname,
        s.idx_tup_read,
        s.idx_tup_fetch,
        CASE 
            WHEN s.idx_tup_read > 0 
            THEN ROUND((s.idx_tup_fetch::NUMERIC / s.idx_tup_read) * 100, 2)
            ELSE 0
        END as usage_ratio
    FROM pg_stat_user_tables s
    JOIN pg_stat_user_indexes i ON s.relid = i.relid
    WHERE s.schemaname IN ('public', 'custom_objects')
    ORDER BY s.idx_tup_read DESC;
END;
$$ LANGUAGE plpgsql;

-- Create function to analyze table statistics
CREATE OR REPLACE FUNCTION analyze_table_stats()
RETURNS TABLE (
    schemaname TEXT,
    tablename TEXT,
    n_tup_ins BIGINT,
    n_tup_upd BIGINT,
    n_tup_del BIGINT,
    n_live_tup BIGINT,
    n_dead_tup BIGINT,
    last_analyze TIMESTAMP WITH TIME ZONE,
    analyze_needed BOOLEAN
) AS $$
BEGIN
    RETURN QUERY
    SELECT 
        s.schemaname,
        s.relname as tablename,
        s.n_tup_ins,
        s.n_tup_upd,
        s.n_tup_del,
        s.n_live_tup,
        s.n_dead_tup,
        s.last_analyze,
        CASE 
            WHEN s.last_analyze IS NULL 
                OR s.last_analyze < NOW() - INTERVAL '1 day' 
                OR (s.n_tup_ins + s.n_tup_upd + s.n_tup_del) > s.n_live_tup * 0.1 
            THEN TRUE
            ELSE FALSE
        END as analyze_needed
    FROM pg_stat_user_tables s
    WHERE s.schemaname IN ('public', 'custom_objects')
    ORDER BY s.n_live_tup DESC;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- AUTOMATIC MAINTENANCE JOBS
-- =============================================================================

-- Enhanced maintenance function with better performance monitoring
CREATE OR REPLACE FUNCTION perform_enhanced_maintenance()
RETURNS TEXT AS $$
DECLARE
    result_text TEXT := '';
    maintenance_start TIMESTAMP := NOW();
    table_count INTEGER;
    index_count INTEGER;
BEGIN
    -- Update table statistics for all tables that need it
    FOR table_count IN 
        SELECT 1 FROM analyze_table_stats() WHERE analyze_needed = TRUE
    LOOP
        ANALYZE;
        result_text := result_text || 'Updated table statistics. ';
        EXIT; -- Only run ANALYZE once
    END LOOP;
    
    -- Refresh materialized view with better error handling
    BEGIN
        REFRESH MATERIALIZED VIEW CONCURRENTLY api_metrics_hourly;
        result_text := result_text || 'Refreshed materialized view. ';
    EXCEPTION WHEN OTHERS THEN
        REFRESH MATERIALIZED VIEW api_metrics_hourly;
        result_text := result_text || 'Refreshed materialized view (full refresh). ';
    END;
    
    -- Check for unused indexes (indexes with very low usage)
    SELECT COUNT(*) INTO index_count
    FROM get_index_usage_stats() 
    WHERE usage_ratio < 1.0 AND idx_tup_read > 1000;
    
    IF index_count > 0 THEN
        result_text := result_text || format('Found %s potentially unused indexes. ', index_count);
    END IF;
    
    -- Log maintenance completion
    result_text := result_text || format('Maintenance completed in %s seconds.',
                   EXTRACT(EPOCH FROM (NOW() - maintenance_start))::INTEGER);
    
    RETURN result_text;
END;
$$ LANGUAGE plpgsql;

-- =============================================================================
-- PERMISSIONS AND COMMENTS
-- =============================================================================

-- Grant execute permissions on monitoring functions
GRANT EXECUTE ON FUNCTION monitor_slow_queries() TO sfadmin;
GRANT EXECUTE ON FUNCTION get_index_usage_stats() TO sfadmin;
GRANT EXECUTE ON FUNCTION analyze_table_stats() TO sfadmin;
GRANT EXECUTE ON FUNCTION perform_enhanced_maintenance() TO sfadmin;

-- Add comprehensive comments
COMMENT ON FUNCTION monitor_slow_queries() IS 'Monitor queries taking more than 1 second on average';
COMMENT ON FUNCTION get_index_usage_stats() IS 'Analyze index usage patterns to identify unused indexes';
COMMENT ON FUNCTION analyze_table_stats() IS 'Check which tables need ANALYZE for optimal query planning';
COMMENT ON FUNCTION perform_enhanced_maintenance() IS 'Enhanced maintenance function with performance monitoring';

-- Document the indexing strategy
COMMENT ON SCHEMA public IS 'Comprehensive indexing strategy implemented:
1. Foreign key indexes for all relationships
2. WHERE clause optimization for common filters  
3. JOIN optimization for multi-table queries
4. ORDER BY optimization for sorting operations
5. Composite indexes for complex query patterns
6. Text search indexes using GIN and trigrams
7. Covering indexes to avoid table lookups
8. Partial indexes for frequently accessed recent data
9. Performance monitoring and maintenance functions';

-- =============================================================================
-- VALIDATION AND TESTING
-- =============================================================================

-- Create a view to monitor index effectiveness
CREATE OR REPLACE VIEW index_performance_monitor AS
SELECT 
    schemaname,
    tablename,
    indexname,
    idx_tup_read,
    idx_tup_fetch,
    CASE 
        WHEN idx_tup_read > 0 
        THEN ROUND((idx_tup_fetch::NUMERIC / idx_tup_read) * 100, 2)
        ELSE 0
    END as efficiency_percent,
    CASE 
        WHEN idx_tup_read < 100 THEN 'UNUSED'
        WHEN idx_tup_read < 1000 THEN 'LOW_USAGE'
        WHEN (idx_tup_fetch::NUMERIC / NULLIF(idx_tup_read, 0)) < 0.1 THEN 'INEFFICIENT'
        ELSE 'GOOD'
    END as status
FROM pg_stat_user_indexes
WHERE schemaname IN ('public', 'custom_objects')
ORDER BY idx_tup_read DESC;

GRANT SELECT ON index_performance_monitor TO sfladmin;

-- Log successful completion
DO $$
BEGIN
    RAISE NOTICE 'Performance indexes migration completed successfully';
    RAISE NOTICE 'Created comprehensive indexing strategy for optimal query performance';
    RAISE NOTICE 'Use SELECT * FROM index_performance_monitor; to monitor index effectiveness';
    RAISE NOTICE 'Use SELECT monitor_slow_queries(); to identify performance bottlenecks';
END $$;