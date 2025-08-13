-- ========================================
-- QUERIES PARA MONITOREO DE APIs CUSTOM
-- ========================================

-- 1. VER TODOS LOS LOGS DE LLAMADAS A APIs
-- Los eventos principales de API en Salesforce son:
-- - RestApi: Llamadas REST API (incluye APIs custom)
-- - API: Llamadas SOAP API
-- - BulkApi: Operaciones bulk
-- - MetadataApiOperation: Cambios de metadata

-- Todos los eventos de API (REST, SOAP, Bulk, etc)
SELECT 
    event_type,
    log_date,
    event_id,
    data->>'uri' as endpoint,
    data->>'method' as http_method,
    data->>'user_name' as user_name,
    data->>'source_ip' as source_ip,
    data->>'status_code' as status_code,
    data->>'cpu_time' as cpu_time,
    data->>'run_time' as run_time
FROM event_logs
WHERE event_type IN ('RestApi', 'API', 'BulkApi', 'MetadataApiOperation')
ORDER BY log_date DESC
LIMIT 100;

-- 2. LLAMADAS A APIs CUSTOM ESPECÍFICAMENTE
-- Las APIs custom generalmente tienen patrones como /services/apexrest/
SELECT 
    log_date,
    data->>'uri' as api_endpoint,
    data->>'method' as method,
    data->>'user_name' as user,
    data->>'status_code' as status,
    data->>'run_time' as runtime_ms,
    data->>'request_size' as request_size,
    data->>'response_size' as response_size
FROM event_logs
WHERE event_type = 'RestApi'
  AND data->>'uri' LIKE '%/services/apexrest/%'
ORDER BY log_date DESC;

-- 3. ESTADÍSTICAS DE USO DE APIs POR ENDPOINT
SELECT 
    data->>'uri' as endpoint,
    COUNT(*) as total_calls,
    AVG((data->>'run_time')::numeric) as avg_runtime_ms,
    MAX((data->>'run_time')::numeric) as max_runtime_ms,
    MIN((data->>'run_time')::numeric) as min_runtime_ms,
    COUNT(DISTINCT data->>'user_name') as unique_users
FROM event_logs
WHERE event_type IN ('RestApi', 'API')
GROUP BY data->>'uri'
ORDER BY total_calls DESC;

-- 4. APIs CON ERRORES (Status codes 4xx, 5xx)
SELECT 
    log_date,
    event_type,
    data->>'uri' as endpoint,
    data->>'status_code' as status,
    data->>'user_name' as user,
    data->>'error_message' as error,
    data->>'run_time' as runtime
FROM event_logs
WHERE event_type IN ('RestApi', 'API')
  AND (data->>'status_code')::int >= 400
ORDER BY log_date DESC;

-- 5. TOP USUARIOS POR CONSUMO DE API
SELECT 
    data->>'user_name' as user_name,
    COUNT(*) as api_calls,
    COUNT(DISTINCT data->>'uri') as unique_endpoints,
    AVG((data->>'run_time')::numeric) as avg_runtime,
    SUM((data->>'cpu_time')::numeric) as total_cpu_time
FROM event_logs
WHERE event_type IN ('RestApi', 'API', 'BulkApi')
GROUP BY data->>'user_name'
ORDER BY api_calls DESC
LIMIT 20;

-- 6. ANÁLISIS DE PERFORMANCE POR HORA DEL DÍA
SELECT 
    EXTRACT(HOUR FROM log_date) as hour,
    COUNT(*) as api_calls,
    AVG((data->>'run_time')::numeric) as avg_runtime,
    PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY (data->>'run_time')::numeric) as p95_runtime
FROM event_logs
WHERE event_type IN ('RestApi', 'API')
GROUP BY EXTRACT(HOUR FROM log_date)
ORDER BY hour;

-- 7. APIS MÁS LENTAS (P95 > 1000ms)
WITH api_stats AS (
    SELECT 
        data->>'uri' as endpoint,
        PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY (data->>'run_time')::numeric) as p95_runtime,
        COUNT(*) as total_calls
    FROM event_logs
    WHERE event_type IN ('RestApi', 'API')
    GROUP BY data->>'uri'
)
SELECT * FROM api_stats
WHERE p95_runtime > 1000
ORDER BY p95_runtime DESC;

-- 8. PATRONES DE USO DE API POR DÍA DE LA SEMANA
SELECT 
    TO_CHAR(log_date, 'Day') as day_of_week,
    COUNT(*) as api_calls,
    COUNT(DISTINCT data->>'user_name') as unique_users,
    AVG((data->>'run_time')::numeric) as avg_runtime
FROM event_logs
WHERE event_type IN ('RestApi', 'API')
GROUP BY TO_CHAR(log_date, 'Day'), EXTRACT(DOW FROM log_date)
ORDER BY EXTRACT(DOW FROM log_date);

-- 9. DETECCIÓN DE ANOMALÍAS - PICOS DE USO
WITH hourly_stats AS (
    SELECT 
        DATE_TRUNC('hour', log_date) as hour,
        COUNT(*) as api_calls
    FROM event_logs
    WHERE event_type IN ('RestApi', 'API')
    GROUP BY DATE_TRUNC('hour', log_date)
),
stats AS (
    SELECT 
        AVG(api_calls) as avg_calls,
        STDDEV(api_calls) as stddev_calls
    FROM hourly_stats
)
SELECT 
    h.hour,
    h.api_calls,
    ROUND(h.api_calls - s.avg_calls, 2) as deviation,
    CASE 
        WHEN h.api_calls > s.avg_calls + (2 * s.stddev_calls) THEN 'ANOMALY'
        WHEN h.api_calls > s.avg_calls + s.stddev_calls THEN 'HIGH'
        ELSE 'NORMAL'
    END as status
FROM hourly_stats h, stats s
WHERE h.api_calls > s.avg_calls + s.stddev_calls
ORDER BY h.hour DESC;

-- 10. SEGUIMIENTO DE RATE LIMITING
SELECT 
    DATE_TRUNC('minute', log_date) as minute,
    data->>'user_name' as user,
    COUNT(*) as requests_per_minute,
    CASE 
        WHEN COUNT(*) > 60 THEN 'POTENTIAL_RATE_LIMIT'
        ELSE 'OK'
    END as status
FROM event_logs
WHERE event_type IN ('RestApi', 'API')
  AND log_date >= CURRENT_TIMESTAMP - INTERVAL '1 hour'
GROUP BY DATE_TRUNC('minute', log_date), data->>'user_name'
HAVING COUNT(*) > 30
ORDER BY minute DESC, requests_per_minute DESC;

-- 11. APIS CUSTOM VS STANDARD
SELECT 
    CASE 
        WHEN data->>'uri' LIKE '%/services/apexrest/%' THEN 'Custom API'
        WHEN data->>'uri' LIKE '%/services/data/%' THEN 'Standard REST API'
        WHEN data->>'uri' LIKE '%/services/Soap/%' THEN 'SOAP API'
        ELSE 'Other'
    END as api_type,
    COUNT(*) as total_calls,
    AVG((data->>'run_time')::numeric) as avg_runtime,
    COUNT(DISTINCT data->>'user_name') as unique_users
FROM event_logs
WHERE event_type IN ('RestApi', 'API')
GROUP BY api_type
ORDER BY total_calls DESC;

-- 12. BÚSQUEDA DE UN API ENDPOINT ESPECÍFICO
-- Reemplaza 'YourAPIName' con el nombre de tu API custom
SELECT 
    log_date,
    data->>'method' as method,
    data->>'uri' as full_endpoint,
    data->>'user_name' as user,
    data->>'status_code' as status,
    data->>'run_time' as runtime,
    data->>'request_size' as req_size,
    data->>'response_size' as resp_size,
    data::text as full_data -- Ver todos los campos JSON
FROM event_logs
WHERE event_type = 'RestApi'
  AND data->>'uri' LIKE '%YourAPIName%'
ORDER BY log_date DESC;