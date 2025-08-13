# QA Testing Runbook
## Salesforce EventMonitoring Logs Pipeline

**Document Version:** 1.0  
**Last Updated:** August 13, 2025  
**Maintained By:** QA Team

---

## Quick Start Guide

### Prerequisites Checklist
- [ ] PostgreSQL database running and accessible
- [ ] Salesforce org with EventMonitoring enabled
- [ ] Python 3.9+ environment
- [ ] Required dependencies installed (`pip install -r requirements.txt`)
- [ ] Test database configured (`salesforce_logs_test`)
- [ ] Environment variables set

### Running All QA Tests
```bash
# Complete QA test suite (60-90 minutes)
./run_qa_tests.sh

# Quick smoke tests (5-10 minutes)
pytest tests/integration/test_complete_pipeline.py -v

# Performance stress tests (30-45 minutes)
pytest tests/performance/ -v -m "not slow"

# Full stress tests including 500K+ records (2-3 hours)
pytest tests/performance/ -v
```

---

## Test Categories and Execution

### 1. Data Validation Tests

#### Field Mapping Validation
```bash
# Test Salesforce to PostgreSQL field mapping
pytest tests/validation/test_field_mapping_validation.py -v

# Specific field type tests
pytest tests/validation/test_field_mapping_validation.py::TestFieldMappingValidation::test_numeric_field_precision_validation -v
```

**Expected Results:**
- All 32 Salesforce fields correctly mapped
- Unicode characters preserved
- Numeric precision maintained
- NULL values handled gracefully

**Troubleshooting:**
- Field mapping errors: Check database schema matches latest migration
- Unicode issues: Verify database encoding is UTF-8
- Precision loss: Review column data types in PostgreSQL

#### Timezone and Timestamp Validation
```bash
# Test timezone handling and timestamp precision
pytest tests/validation/test_timezone_timestamp_validation.py -v

# Specific DST transition tests
pytest tests/validation/test_timezone_timestamp_validation.py::TestTimezoneTimestampValidation::test_daylight_saving_time_transitions -v
```

**Expected Results:**
- <0.001s timestamp precision maintained
- DST transitions handled correctly
- UTC conversion accuracy validated
- Concurrent timestamp operations succeed

#### CSV Parsing Accuracy
```bash
# Test CSV parsing with edge cases
pytest tests/validation/test_csv_parsing_accuracy.py -v

# Unicode and special character tests
pytest tests/validation/test_csv_parsing_accuracy.py::TestCSVParsingAccuracy::test_unicode_and_encoding_handling -v
```

**Expected Results:**
- 99%+ CSV parsing success rate
- Malformed data handled gracefully
- Large fields processed safely
- Special characters preserved

### 2. Performance and Stress Tests

#### Extreme Load Testing
```bash
# WARNING: This test suite can take 2-3 hours and uses significant resources
pytest tests/performance/test_extreme_load_stress.py -v

# Individual stress tests
pytest tests/performance/test_extreme_load_stress.py::TestExtremeLoadStress::test_500k_records_bulk_insert_stress -v
pytest tests/performance/test_extreme_load_stress.py::TestExtremeLoadStress::test_concurrent_high_throughput_stress -v
```

**Expected Results:**
```
500K Records Test:
- Processing Rate: >1,000 records/second
- Peak Memory: <2GB
- Success Rate: >95%

Concurrent Test:
- 20 workers: >90% success rate
- Operations/second: >2,000
- Memory stable throughout
```

**Performance Thresholds:**
- **GREEN:** >1,250 records/sec, <1.5GB memory
- **YELLOW:** 800-1,250 records/sec, 1.5-2.5GB memory  
- **RED:** <800 records/sec, >2.5GB memory

#### Memory Profiling
```bash
# Memory usage analysis and leak detection
pytest tests/performance/test_memory_profiling.py -v

# Specific memory tests
pytest tests/performance/test_memory_profiling.py::TestMemoryProfiling::test_memory_leak_detection -v
pytest tests/performance/test_memory_profiling.py::TestMemoryProfiling::test_garbage_collection_effectiveness -v
```

**Expected Results:**
- Memory leak detection: 0 leaks found
- GC effectiveness: >70%
- Memory recovery rate: >90%
- Linear scaling confirmed (CV < 30%)

#### Connection Pool Stress Testing
```bash
# Database connection pool performance
pytest tests/performance/test_connection_pool_stress.py -v

# Specific pool tests
pytest tests/performance/test_connection_pool_stress.py::TestConnectionPoolStress::test_high_concurrency_connection_stress -v
```

**Expected Results:**
- 100 concurrent workers: >95% success rate
- Average connection time: <50ms
- Pool exhaustion recovery: <5s
- Error recovery rate: 100%

### 3. Metrics Validation Tests

#### Prometheus Metrics Accuracy
```bash
# Validate Prometheus metrics against database
pytest tests/metrics/test_prometheus_metrics_validation.py -v

# Specific metrics tests
pytest tests/metrics/test_prometheus_metrics_validation.py::TestPrometheusMetricsValidation::test_basic_prometheus_metrics_accuracy -v
```

**Expected Results:**
- Metrics accuracy: ±1 count difference from database
- Success rate precision: ±0.001
- Histogram buckets: 99%+ accuracy
- Format compliance: 100%

### 4. Security and Error Handling

#### Security Validation
```bash
# SQL injection and security tests
pytest tests/security/test_security_validation.py -v

# Input validation tests
pytest tests/security/test_security_validation.py::TestInputValidation::test_xss_prevention_in_responses -v
```

#### Error Recovery Testing
```bash
# Error handling and recovery tests
pytest tests/error_handling/test_error_recovery.py -v

# Network failure simulation
pytest tests/error_handling/test_error_recovery.py::TestErrorHandling::test_network_intermittency_handling -v
```

### 5. Integration and End-to-End Tests

#### Complete Pipeline Validation
```bash
# Full pipeline integration tests
pytest tests/integration/test_complete_pipeline.py -v

# End-to-end data flow
pytest tests/integration/test_complete_pipeline.py::TestCompletePipeline::test_end_to_end_data_flow -v
```

---

## Test Environment Management

### Database Setup for Testing

#### PostgreSQL Test Database
```sql
-- Create test database
CREATE DATABASE salesforce_logs_test;
CREATE USER sfadmin WITH PASSWORD 'sfLogs2024Secure!';
GRANT ALL PRIVILEGES ON DATABASE salesforce_logs_test TO sfadmin;

-- Connect to test database and run migrations
\c salesforce_logs_test
-- Run all migration files from database/migrations/
```

#### Test Database Cleanup
```bash
# Clean database between test runs
pytest tests/conftest.py::clean_database

# Manual cleanup
psql -d salesforce_logs_test -c "TRUNCATE TABLE api_calls, event_log_files, processing_runs RESTART IDENTITY CASCADE;"
```

### Environment Variables for Testing
```bash
# Required test environment variables
export TEST_MODE=true
export DB_HOST=localhost
export DB_PORT=15432
export DB_NAME=salesforce_logs_test
export DB_USER=sfadmin
export DB_PASSWORD=sfLogs2024Secure!
export METRICS_PORT=18000

# Optional test configuration
export LOG_LEVEL=DEBUG
export BATCH_SIZE=1000
export MAX_RETRIES=3
```

### Test Data Management

#### Sample Data Generation
```python
# Generate test data programmatically
from tests.fixtures.sample_data import create_sample_api_calls, create_performance_test_data

# Small dataset for unit tests
test_data = create_sample_api_calls(100, "TEST_ELF_001")

# Large dataset for performance tests
large_data = create_performance_test_data(10000)
```

#### Test Data Characteristics
- **Standard test data:** 100-1,000 records per test
- **Performance test data:** 10,000-1,000,000 records
- **Event types:** RestApi, API, Login, ApexCallout
- **Time range:** Last 24 hours to 30 days
- **Realistic distributions:** Status codes, response times, entity types

---

## Continuous Integration Integration

### GitHub Actions / CI Pipeline
```yaml
name: QA Test Suite
on: [push, pull_request]

jobs:
  qa-tests:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:14
        env:
          POSTGRES_PASSWORD: sfLogs2024Secure!
        options: >-
          --health-cmd pg_isready
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5

    steps:
    - uses: actions/checkout@v2
    - name: Setup Python
      uses: actions/setup-python@v2
      with:
        python-version: 3.9
    
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install pytest pytest-asyncio pytest-cov
    
    - name: Run QA test suite
      run: |
        # Quick tests for CI (exclude slow performance tests)
        pytest tests/ -v --tb=short -m "not slow" --cov=src
    
    - name: Upload coverage
      uses: codecov/codecov-action@v1
```

### Local Development Testing
```bash
# Pre-commit testing
pytest tests/unit/ -v                           # Fast unit tests (2-5 minutes)
pytest tests/integration/ -v -m "not slow"      # Integration tests (5-10 minutes)

# Full local testing
pytest tests/ -v -m "not slow"                  # All tests except extreme stress (20-30 minutes)

# Stress testing (run sparingly)
pytest tests/performance/ -v                    # Full performance suite (2-3 hours)
```

---

## Monitoring and Alerting During Testing

### Test Metrics to Monitor
```bash
# Monitor test execution metrics
watch -n 5 'ps aux | grep pytest | grep -v grep'

# Monitor system resources during tests
htop
iostat -x 1
free -h

# Monitor database connections during pool tests
psql -d salesforce_logs_test -c "SELECT count(*) FROM pg_stat_activity WHERE datname = 'salesforce_logs_test';"
```

### Performance Monitoring
```python
# Built-in performance monitoring in tests
class PerformanceMonitor:
    def monitor_test_execution(self):
        # Memory usage tracking
        # CPU utilization monitoring  
        # Database connection tracking
        # Response time measurement
```

### Test Failure Analysis
```bash
# Detailed test failure reporting
pytest tests/ -v --tb=long --capture=no

# Performance test result analysis
cat tests/performance/performance_test_results.json | jq '.'

# Coverage analysis
pytest tests/ --cov=src --cov-report=html
open htmlcov/index.html
```

---

## Troubleshooting Guide

### Common Test Failures

#### Database Connection Issues
**Symptoms:**
- Connection refused errors
- Pool exhaustion timeouts
- Authentication failures

**Solutions:**
```bash
# Check database status
systemctl status postgresql
pg_isready -h localhost -p 15432

# Verify test database exists
psql -l | grep salesforce_logs_test

# Check user permissions
psql -d salesforce_logs_test -c "\du"

# Reset test database
dropdb salesforce_logs_test && createdb salesforce_logs_test
```

#### Memory Issues During Stress Tests
**Symptoms:**
- Out of memory errors
- Slow performance degradation
- Process killed by system

**Solutions:**
```bash
# Increase system memory limits
ulimit -v unlimited

# Monitor memory usage
watch -n 1 'free -h'

# Reduce test dataset size temporarily
export STRESS_TEST_SIZE=50000  # Instead of 500000

# Run tests with memory profiling
python -m memory_profiler pytest tests/performance/test_memory_profiling.py
```

#### Test Data Inconsistencies
**Symptoms:**
- Assertion errors on counts
- Timestamp mismatches
- Field validation failures

**Solutions:**
```bash
# Clean test database completely
pytest tests/conftest.py::clean_database

# Regenerate test fixtures
rm -rf tests/fixtures/__pycache__
python -c "from tests.fixtures.sample_data import *; print('Fixtures reloaded')"

# Verify database schema is current
psql -d salesforce_logs_test -c "\dt"
```

#### Performance Test Timeouts
**Symptoms:**
- Tests hanging indefinitely
- Timeout exceptions
- Resource exhaustion

**Solutions:**
```bash
# Increase test timeouts
export PYTEST_TIMEOUT=3600  # 1 hour

# Run performance tests individually
pytest tests/performance/test_extreme_load_stress.py::TestExtremeLoadStress::test_500k_records_bulk_insert_stress -v -s

# Monitor system resources
top -p $(pgrep -f pytest)
```

### Emergency Procedures

#### Stop Runaway Tests
```bash
# Kill all pytest processes
pkill -f pytest

# Kill specific test processes
ps aux | grep "test_extreme_load" | awk '{print $2}' | xargs kill

# Clean up test database connections
psql -d salesforce_logs_test -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = 'salesforce_logs_test' AND pid <> pg_backend_pid();"
```

#### System Recovery After Failed Tests
```bash
# Clean up system resources
sync && echo 3 > /proc/sys/vm/drop_caches  # Clear cache (Linux)
docker system prune -f                      # Clean Docker resources

# Reset test environment
export TEST_MODE=true
source venv/bin/activate
pip install -r requirements.txt

# Verify system health
python -c "import asyncpg; print('Database driver OK')"
python -c "import prometheus_client; print('Metrics library OK')"
```

---

## Test Reporting and Documentation

### Test Report Generation
```bash
# Generate comprehensive test report
pytest tests/ --html=qa_test_report.html --self-contained-html

# Generate coverage report
pytest tests/ --cov=src --cov-report=html --cov-report=term

# Generate performance report
python tests/performance/generate_performance_report.py

# Generate metrics validation report
python tests/metrics/generate_metrics_report.py
```

### Custom Test Markers
```python
# Use custom markers for test categorization
@pytest.mark.slow         # Long-running tests
@pytest.mark.performance  # Performance tests
@pytest.mark.integration  # Integration tests  
@pytest.mark.security     # Security tests
@pytest.mark.smoke        # Smoke tests

# Run specific test categories
pytest -m "not slow"           # Skip slow tests
pytest -m "performance"       # Only performance tests
pytest -m "smoke"             # Only smoke tests
```

### Test Documentation Standards
```python
# Test documentation template
def test_feature_description(self):
    """
    Test Description: Brief description of what is being tested
    
    Test Steps:
    1. Setup test conditions
    2. Execute test actions
    3. Verify expected results
    
    Expected Results:
    - Specific measurable outcomes
    - Performance thresholds
    - Error handling validation
    
    Test Data:
    - Input data characteristics
    - Expected output format
    - Boundary conditions tested
    """
```

---

## Contact and Escalation

### QA Team Contacts
- **Lead QA Engineer:** Claude Code QA Team
- **Performance Specialist:** [Contact Info]
- **Security Tester:** [Contact Info]
- **DevOps Engineer:** [Contact Info]

### Escalation Procedures
1. **Level 1:** Test failures, document in issue tracker
2. **Level 2:** Performance degradation >20%, notify team lead
3. **Level 3:** Security vulnerabilities, immediate escalation
4. **Level 4:** System-wide failures, page on-call engineer

### Documentation Updates
This runbook should be updated:
- After major test suite changes
- When new test categories are added
- After production incidents
- Quarterly review cycle

---

**Document Control:**
- Version: 1.0
- Created: August 13, 2025
- Next Review: November 13, 2025
- Owner: QA Team