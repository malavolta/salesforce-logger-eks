-- ================================================
-- QUERIES PARA ANÁLISIS DE APIs EN SALESFORCE
-- ================================================

-- 1. RESUMEN GENERAL DE TODAS LAS APIs
-- Muestra un resumen de todas las llamadas a APIs
SELECT 
    event_type as "Tipo de API",
    log_date::date as "Fecha",
    file_size as "Tamaño (bytes)",
    records_count as "Número de llamadas",
    ROUND(file_size::numeric / NULLIF(records_count, 0), 2) as "Bytes por llamada",
    data->>'CreatedDate' as "Fecha de creación del log"
FROM event_logs 
WHERE event_type IN ('API', 'RestApi', 'ApexCallout', 'MetadataApiOperation', 'ApiTotalUsage')
ORDER BY log_date DESC;

-- 2. TOTAL DE LLAMADAS POR TIPO DE API
-- Cuenta el total de registros (llamadas) por cada tipo de API
SELECT 
    event_type as "Tipo de API",
    COUNT(*) as "Archivos de log",
    SUM(records_count) as "Total de llamadas",
    SUM(file_size) as "Tamaño total (bytes)",
    ROUND(AVG(records_count), 0) as "Promedio llamadas por archivo"
FROM event_logs 
WHERE event_type IN ('API', 'RestApi', 'ApexCallout', 'MetadataApiOperation', 'ApiTotalUsage')
GROUP BY event_type
ORDER BY "Total de llamadas" DESC;

-- 3. APIS MÁS USADAS (por volumen de datos)
SELECT 
    event_type as "Tipo de API",
    file_size as "Tamaño del log",
    records_count as "Número de llamadas",
    CASE 
        WHEN file_size > 10000 THEN '🔴 Alto'
        WHEN file_size > 5000 THEN '🟡 Medio'
        ELSE '🟢 Bajo'
    END as "Volumen",
    log_date::date as "Fecha"
FROM event_logs 
WHERE event_type IN ('API', 'RestApi', 'ApexCallout', 'MetadataApiOperation')
ORDER BY file_size DESC;

-- 4. ANÁLISIS TEMPORAL DE APIS
-- Muestra la actividad de APIs por día
SELECT 
    DATE(log_date) as "Fecha",
    COUNT(DISTINCT event_type) as "Tipos de API usados",
    COUNT(*) as "Total de logs",
    SUM(records_count) as "Total llamadas",
    STRING_AGG(DISTINCT event_type, ', ') as "APIs usadas"
FROM event_logs 
WHERE event_type IN ('API', 'RestApi', 'ApexCallout', 'MetadataApiOperation', 'ApiTotalUsage')
GROUP BY DATE(log_date)
ORDER BY "Fecha" DESC;

-- 5. DETALLE DE APIS REST ESPECÍFICAMENTE
-- Enfocado en APIs REST que suelen incluir APIs custom
SELECT 
    'RestApi' as "Tipo",
    log_date as "Fecha y hora",
    records_count as "Llamadas REST",
    file_size as "Tamaño",
    ROUND(file_size::numeric / 1024, 2) as "Tamaño (KB)",
    data->>'Id' as "Event ID",
    data->>'LogFile' as "Archivo"
FROM event_logs 
WHERE event_type = 'RestApi'
ORDER BY log_date DESC;

-- 6. COMPARACIÓN DE APIS SOAP VS REST
SELECT 
    CASE 
        WHEN event_type = 'API' THEN 'SOAP API'
        WHEN event_type = 'RestApi' THEN 'REST API'
        WHEN event_type = 'ApexCallout' THEN 'Apex HTTP Callout'
        WHEN event_type = 'MetadataApiOperation' THEN 'Metadata API'
        ELSE event_type
    END as "Protocolo",
    COUNT(*) as "Logs",
    SUM(records_count) as "Total llamadas",
    ROUND(AVG(file_size), 0) as "Tamaño promedio"
FROM event_logs 
WHERE event_type IN ('API', 'RestApi', 'ApexCallout', 'MetadataApiOperation')
GROUP BY event_type;

-- 7. APEX CALLOUTS (Llamadas HTTP desde código Apex)
SELECT 
    log_date as "Fecha",
    records_count as "Número de callouts",
    file_size as "Tamaño del log",
    data->>'Id' as "ID del evento"
FROM event_logs 
WHERE event_type = 'ApexCallout'
ORDER BY records_count DESC;

-- 8. METADATA API (Cambios de configuración)
SELECT 
    log_date as "Fecha",
    records_count as "Operaciones de metadata",
    file_size as "Tamaño",
    data->>'CreatedDate' as "Creado en"
FROM event_logs 
WHERE event_type = 'MetadataApiOperation'
ORDER BY log_date DESC;

-- 9. RESUMEN TOTAL DE USO DE API
-- ApiTotalUsage da un resumen general del uso
SELECT 
    log_date::date as "Fecha",
    records_count as "Total de operaciones API",
    file_size as "Tamaño del resumen",
    ROUND(file_size::numeric / 1024, 2) as "Tamaño (KB)"
FROM event_logs 
WHERE event_type = 'ApiTotalUsage'
ORDER BY log_date DESC;

-- 10. BUSCAR PATRONES DE USO
-- Identifica picos o patrones inusuales
WITH api_stats AS (
    SELECT 
        event_type,
        AVG(records_count) as avg_calls,
        STDDEV(records_count) as stddev_calls,
        MAX(records_count) as max_calls,
        MIN(records_count) as min_calls
    FROM event_logs 
    WHERE event_type IN ('API', 'RestApi', 'ApexCallout')
    GROUP BY event_type
)
SELECT 
    e.event_type as "API",
    e.log_date::date as "Fecha",
    e.records_count as "Llamadas",
    ROUND(s.avg_calls, 0) as "Promedio normal",
    CASE 
        WHEN e.records_count > s.avg_calls + (2 * s.stddev_calls) THEN '⚠️ Muy alto'
        WHEN e.records_count > s.avg_calls + s.stddev_calls THEN '📈 Alto'
        WHEN e.records_count < s.avg_calls - s.stddev_calls THEN '📉 Bajo'
        ELSE '✓ Normal'
    END as "Estado"
FROM event_logs e
JOIN api_stats s ON e.event_type = s.event_type
WHERE e.event_type IN ('API', 'RestApi', 'ApexCallout')
ORDER BY e.log_date DESC;

-- 11. VISTA CONSOLIDADA DE TODAS LAS APIS
-- Una vista completa de toda la actividad de API
SELECT 
    event_type as "Tipo",
    log_date::date as "Fecha",
    TO_CHAR(log_date, 'HH24:MI') as "Hora",
    records_count as "Llamadas",
    file_size as "Bytes",
    CASE 
        WHEN event_type = 'RestApi' THEN 'APIs REST (incluye custom)'
        WHEN event_type = 'API' THEN 'APIs SOAP tradicionales'
        WHEN event_type = 'ApexCallout' THEN 'Llamadas HTTP desde Apex'
        WHEN event_type = 'MetadataApiOperation' THEN 'Cambios de configuración'
        WHEN event_type = 'ApiTotalUsage' THEN 'Resumen total de uso'
        ELSE 'Otro'
    END as "Descripción"
FROM event_logs 
WHERE event_type LIKE '%Api%' 
   OR event_type LIKE '%API%' 
   OR event_type = 'ApexCallout'
ORDER BY log_date DESC, records_count DESC;

-- 12. PARA GRAFANA - MÉTRICAS DE PROMETHEUS
-- Si quieres ver las métricas que Prometheus está recolectando
SELECT 
    event_type,
    COUNT(*) as logs_collected,
    MAX(created_at) as last_collection
FROM event_logs 
WHERE event_type IN ('API', 'RestApi', 'ApexCallout', 'MetadataApiOperation')
GROUP BY event_type;