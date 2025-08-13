# 📊 Guía de Queries y Dashboards - Salesforce Logs

## 🗄️ Estructura de Datos

### 1. **Base de Datos PostgreSQL**

#### Tabla: `event_logs`
```sql
-- Campos principales:
- id: Identificador único
- event_id: ID único del evento de Salesforce
- event_type: Tipo de evento (Login, API, Report, etc.)
- log_date: Fecha/hora del evento
- log_file: Archivo de log original
- records_count: Cantidad de registros
- file_size: Tamaño del archivo
- data: Datos JSON del evento
- processed: Si fue procesado
- created_at: Cuando se insertó
```

#### Tabla: `processing_history`
```sql
-- Registro de cada ejecución del collector:
- run_id: ID único de la ejecución
- status: success/failed
- logs_processed: Cantidad procesada
- errors: Errores encontrados
- created_at: Fecha de ejecución
```

### 2. **Métricas de Prometheus**

```promql
# Métricas disponibles:
- salesforce_logs_collected_total{event_type="..."} # Total acumulado por tipo
- salesforce_collection_duration_seconds # Duración de recolección
- salesforce_processing_duration_seconds # Duración de procesamiento
- salesforce_errors_total{error_type="..."} # Errores por tipo
- database_pool_size # Conexiones activas
- circuit_breaker_state # Estado del circuit breaker
- last_collection_timestamp # Última recolección exitosa
```

## 📈 Queries SQL Útiles

### Análisis Básico
```sql
-- Total de logs por tipo de evento
SELECT 
    event_type, 
    COUNT(*) as total,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 2) as percentage
FROM event_logs
GROUP BY event_type
ORDER BY total DESC;

-- Actividad por hora del día
SELECT 
    EXTRACT(HOUR FROM log_date) as hour,
    COUNT(*) as events,
    COUNT(DISTINCT event_type) as unique_types
FROM event_logs
GROUP BY hour
ORDER BY hour;

-- Top 10 días con más actividad
SELECT 
    DATE(log_date) as day,
    COUNT(*) as total_events,
    SUM(file_size) as total_size_bytes
FROM event_logs
GROUP BY DATE(log_date)
ORDER BY total_events DESC
LIMIT 10;
```

### Análisis Temporal
```sql
-- Tendencia de eventos por día
SELECT 
    DATE(log_date) as date,
    event_type,
    COUNT(*) as count
FROM event_logs
WHERE log_date >= CURRENT_DATE - INTERVAL '7 days'
GROUP BY DATE(log_date), event_type
ORDER BY date, count DESC;

-- Comparación semana actual vs anterior
WITH current_week AS (
    SELECT event_type, COUNT(*) as current_count
    FROM event_logs
    WHERE log_date >= CURRENT_DATE - INTERVAL '7 days'
    GROUP BY event_type
),
previous_week AS (
    SELECT event_type, COUNT(*) as previous_count
    FROM event_logs
    WHERE log_date >= CURRENT_DATE - INTERVAL '14 days'
      AND log_date < CURRENT_DATE - INTERVAL '7 days'
    GROUP BY event_type
)
SELECT 
    COALESCE(c.event_type, p.event_type) as event_type,
    COALESCE(c.current_count, 0) as this_week,
    COALESCE(p.previous_count, 0) as last_week,
    ROUND(((COALESCE(c.current_count, 0) - COALESCE(p.previous_count, 0)) * 100.0 / 
           NULLIF(COALESCE(p.previous_count, 0), 0)), 2) as change_percent
FROM current_week c
FULL OUTER JOIN previous_week p ON c.event_type = p.event_type
ORDER BY this_week DESC;
```

### Análisis de Rendimiento
```sql
-- Estado del procesamiento
SELECT 
    DATE(created_at) as date,
    COUNT(*) as runs,
    SUM(CASE WHEN status = 'success' THEN 1 ELSE 0 END) as successful,
    SUM(logs_processed) as total_processed,
    AVG(logs_processed) as avg_per_run
FROM processing_history
GROUP BY DATE(created_at)
ORDER BY date DESC;

-- Eventos más grandes
SELECT 
    event_type,
    AVG(file_size) as avg_size,
    MAX(file_size) as max_size,
    AVG(records_count) as avg_records
FROM event_logs
GROUP BY event_type
ORDER BY avg_size DESC;
```

## 🎨 Queries de Prometheus para Grafana

### Gráficos de Línea de Tiempo
```promql
# Tasa de recolección por minuto
rate(salesforce_logs_collected_total[5m])

# Tasa de recolección por tipo de evento
sum by (event_type) (rate(salesforce_logs_collected_total[5m]))

# Tendencia de errores
rate(salesforce_errors_total[5m])
```

### Métricas de Estado
```promql
# Total de logs recolectados
sum(salesforce_logs_collected_total)

# Total por tipo de evento
sum by (event_type) (salesforce_logs_collected_total)

# Estado del circuit breaker (0=cerrado, 1=abierto, 2=medio-abierto)
circuit_breaker_state

# Tamaño del pool de conexiones
database_pool_size
```

### Percentiles de Rendimiento
```promql
# P95 de duración de recolección
histogram_quantile(0.95, rate(salesforce_collection_duration_seconds_bucket[5m]))

# P50 de duración de procesamiento
histogram_quantile(0.50, rate(salesforce_processing_duration_seconds_bucket[5m]))

# P99 de duración total
histogram_quantile(0.99, rate(salesforce_processing_duration_seconds_bucket[5m]))
```

## 🎯 Dashboards Recomendados

### 1. **Dashboard Operacional**
- Estado del sistema (UP/DOWN)
- Últimos errores
- Circuit breaker status
- Pool de conexiones
- Última recolección exitosa

### 2. **Dashboard de Volumen**
- Total de eventos por hora
- Top 10 tipos de eventos
- Comparación día actual vs promedio
- Tendencia semanal
- Distribución por tipo (pie chart)

### 3. **Dashboard de Rendimiento**
- Latencia de recolección (P50, P95, P99)
- Throughput (eventos/segundo)
- Tasa de error
- Duración de procesamiento
- Batch size promedio

### 4. **Dashboard de Análisis de Eventos**
- Eventos de Login (horarios pico)
- API calls por tipo
- Reports más ejecutados
- Errores de seguridad (TransactionSecurity)
- Actividad por día de la semana

### 5. **Dashboard de Capacidad**
- Crecimiento de datos (GB/día)
- Proyección de almacenamiento
- Eventos por archivo
- Tamaño promedio de eventos

## 🔧 Ejemplos de Alertas

### Prometheus Alert Rules
```yaml
groups:
  - name: salesforce_collector
    rules:
      - alert: CollectorDown
        expr: up{job="salesforce-collector"} == 0
        for: 5m
        annotations:
          summary: "Collector is down"
      
      - alert: HighErrorRate
        expr: rate(salesforce_errors_total[5m]) > 0.1
        for: 10m
        annotations:
          summary: "High error rate detected"
      
      - alert: CircuitBreakerOpen
        expr: circuit_breaker_state == 1
        for: 5m
        annotations:
          summary: "Circuit breaker is open"
      
      - alert: NoDataCollected
        expr: increase(salesforce_logs_collected_total[1h]) == 0
        for: 1h
        annotations:
          summary: "No data collected in the last hour"
```

## 💡 Tips de Optimización

1. **Índices recomendados para queries frecuentes:**
```sql
CREATE INDEX idx_event_logs_date_type ON event_logs(DATE(log_date), event_type);
CREATE INDEX idx_event_logs_hour ON event_logs(EXTRACT(HOUR FROM log_date));
```

2. **Vistas materializadas para reportes:**
```sql
CREATE MATERIALIZED VIEW daily_summary AS
SELECT 
    DATE(log_date) as date,
    event_type,
    COUNT(*) as count,
    SUM(file_size) as total_size,
    AVG(records_count) as avg_records
FROM event_logs
GROUP BY DATE(log_date), event_type;

-- Refrescar diariamente
REFRESH MATERIALIZED VIEW daily_summary;
```

3. **Particionamiento por fecha (ya implementado):**
- Las tablas se particionan automáticamente por mes
- Mejora el rendimiento de queries con filtros de fecha

## 📚 Recursos Adicionales

- [Prometheus Query Language](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Grafana Dashboard Best Practices](https://grafana.com/docs/grafana/latest/dashboards/)
- [PostgreSQL JSON Functions](https://www.postgresql.org/docs/current/functions-json.html)