# 📊 Queries de Prometheus para Monitoreo de APIs en Grafana

## Métricas de APIs para Dashboards

### 1. Total de llamadas a APIs
```promql
# Total absoluto
sum(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"})

# Por tipo de API
sum by (event_type) (salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"})
```

### 2. Tasa de llamadas a APIs (requests/segundo)
```promql
# Tasa general
sum(rate(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}[5m]))

# Tasa por tipo
sum by (event_type) (rate(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}[5m]))
```

### 3. Comparación de uso de APIs
```promql
# Top 5 APIs más usadas
topk(5, sum by (event_type) (salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}))
```

### 4. Crecimiento de llamadas a APIs
```promql
# Incremento en la última hora
increase(salesforce_logs_collected_total{event_type="RestApi"}[1h])

# Incremento por tipo en las últimas 24h
sum by (event_type) (increase(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}[24h]))
```

### 5. Alertas sugeridas
```promql
# Spike de llamadas (50% más del promedio)
rate(salesforce_logs_collected_total{event_type="RestApi"}[5m]) > 1.5 * avg_over_time(rate(salesforce_logs_collected_total{event_type="RestApi"}[5m])[1h:5m])

# Sin llamadas a API en 30 minutos
increase(salesforce_logs_collected_total{event_type="RestApi"}[30m]) == 0
```

## Configuración de Variables en Grafana

### Variable: API Type
```promql
label_values(salesforce_logs_collected_total, event_type)
```

### Query con variable
```promql
sum(rate(salesforce_logs_collected_total{event_type="$api_type"}[5m]))
```

## Ejemplos de Paneles para Dashboard

### Panel 1: Gauge - Total API Calls Today
```promql
sum(increase(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}[1d]))
```

### Panel 2: Time Series - API Calls Rate
```promql
sum by (event_type) (rate(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}[5m]))
```

### Panel 3: Pie Chart - API Distribution
```promql
sum by (event_type) (salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"})
```

### Panel 4: Stat - Current Rate
```promql
sum(rate(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}[1m]))
```

### Panel 5: Bar Chart - Hourly Volume
```promql
sum by (event_type) (increase(salesforce_logs_collected_total{event_type=~".*Api.*|API|RestApi"}[1h]))
```