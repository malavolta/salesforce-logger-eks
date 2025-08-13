#!/bin/bash

# Script para ejecutar el collector localmente

echo "🚀 Iniciando Salesforce Logs Collector en modo local..."

# Usar Python 3.12 para compatibilidad con asyncpg
PYTHON_CMD="python3.12"

# Verificar si Python 3.12 está instalado
if ! command -v $PYTHON_CMD &> /dev/null; then
    echo "❌ Python 3.12 no está instalado. Por favor instala Python 3.12"
    echo "   brew install python@3.12"
    exit 1
fi

# Verificar si existe el virtual environment
if [ ! -d "venv" ]; then
    echo "📦 Creando virtual environment con Python 3.12..."
    $PYTHON_CMD -m venv venv
fi

# Activar virtual environment
source venv/bin/activate

# Instalar dependencias
echo "📚 Instalando dependencias..."
pip install -q -r requirements.txt

# Cargar variables de entorno
export $(cat .env.local | grep -v '^#' | xargs)

# Verificar que los servicios de infraestructura estén corriendo
echo "🔍 Verificando servicios de infraestructura..."
nc -z localhost 15432 || echo "⚠️  PostgreSQL no está disponible en puerto 15432"
nc -z localhost 19090 || echo "⚠️  Prometheus no está disponible en puerto 19090"
nc -z localhost 13000 || echo "⚠️  Grafana no está disponible en puerto 13000"

echo ""
echo "🎯 Ejecutando collector..."
echo "   - API: http://localhost:18000"
echo "   - Health: http://localhost:18000/health"
echo "   - Metrics: http://localhost:18000/metrics"
echo ""

# Ejecutar el collector
python -m src.main