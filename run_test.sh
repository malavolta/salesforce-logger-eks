#!/bin/bash

# Run MVP Tests with correct configuration

echo "🚀 Starting MVP Test Suite"
echo "=========================="

# Set environment variables for local testing
export TEST_MODE=true
export DB_HOST=localhost
export DB_PORT=15432
export DB_NAME=salesforce_logs
export DB_USER=sfadmin
export DB_PASSWORD=sfpass123
export DB_POOL_MIN=2
export DB_POOL_MAX=10
export LOG_LEVEL=INFO
export BATCH_SIZE=100
export METRICS_PORT=18000
export CIRCUIT_BREAKER_THRESHOLD=5
export CIRCUIT_BREAKER_TIMEOUT=60

# Salesforce test credentials (for test mode)
export SF_USERNAME=test
export SF_PASSWORD=test
export SF_TOKEN=test
export SF_DOMAIN=test

# Check if infrastructure is running
echo "Checking infrastructure..."
if ! docker ps | grep -q sf-postgres; then
    echo "❌ PostgreSQL is not running. Please run: docker-compose -f docker-compose.infra.yml up -d"
    exit 1
fi

echo "✅ Infrastructure is running"

# Activate virtual environment and run tests
if [ -d "venv" ]; then
    source venv/bin/activate
    echo "✅ Virtual environment activated"
else
    echo "❌ Virtual environment not found. Please create it first."
    exit 1
fi

# Run the test
echo "Running tests..."
python test_mvp.py

echo "=========================="
echo "Test completed!"