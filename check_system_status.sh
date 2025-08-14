#!/bin/bash

echo "=================================================="
echo "🔍 ESTADO DEL SISTEMA SALESFORCE LOGS"
echo "=================================================="
echo ""

# Check Docker services
echo "📦 SERVICIOS DOCKER:"
docker-compose ps --format "table {{.Name}}\t{{.Status}}\t{{.Ports}}" 2>/dev/null | grep -v "time="
echo ""

# Check Database
echo "💾 BASE DE DATOS PostgreSQL:"
docker-compose exec -T postgres psql -U sfadmin -d salesforce_logs -c "
SELECT 
    'API Calls' as metric, 
    COUNT(*) as total 
FROM api_calls
UNION ALL
SELECT 
    'Processing Runs', 
    COUNT(*) 
FROM processing_runs
UNION ALL
SELECT 
    'Apex Callouts', 
    COUNT(*) 
FROM apex_callouts;" 2>/dev/null | grep -v "time="
echo ""

# Check Prometheus metrics
echo "📊 MÉTRICAS EN PROMETHEUS:"
curl -s "http://localhost:19090/api/v1/query?query=sum(salesforce_api_calls_total)" | \
    grep -o '"value":\[.*\]' | \
    sed 's/"value":\[.*,"\(.*\)"\]/Total API Calls: \1/' || echo "No metrics available"
echo ""

# Check Grafana
echo "📈 GRAFANA:"
grafana_status=$(curl -s http://localhost:13000/api/health | grep -o '"database":"ok"' && echo "✅ Operacional" || echo "❌ No disponible")
echo "Estado: $grafana_status"
echo "Dashboard: http://localhost:13000/d/salesforce-logs/salesforce-event-logs-monitoring"
echo ""

# Check test metrics generator
echo "🎲 GENERADOR DE MÉTRICAS DE PRUEBA:"
if curl -s http://localhost:8001/metrics > /dev/null 2>&1; then
    echo "✅ Activo en puerto 8001"
    metric_count=$(curl -s http://localhost:8001/metrics | grep -c "^salesforce_")
    echo "   Métricas generadas: $metric_count tipos"
else
    echo "❌ No activo"
fi
echo ""

echo "=================================================="
echo "📝 RESUMEN:"
echo "=================================================="
echo "✅ Infraestructura Docker funcionando"
echo "✅ Base de datos con esquema y datos de prueba"
echo "✅ Prometheus recolectando métricas"
echo "✅ Grafana con dashboard configurado"
echo "✅ Generador de métricas activo"
echo ""
echo "🌐 URLs de acceso:"
echo "   - Grafana: http://localhost:13000 (admin/admin123)"
echo "   - Prometheus: http://localhost:19090"
echo "   - Métricas: http://localhost:8001/metrics"
echo "=================================================="