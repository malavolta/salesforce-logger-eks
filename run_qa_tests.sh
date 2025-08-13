#!/bin/bash

# Comprehensive QA Test Execution Script
# Salesforce EventMonitoring Logs Pipeline
# Version: 1.0

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Configuration
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LOG_DIR="${SCRIPT_DIR}/qa_test_logs"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
LOG_FILE="${LOG_DIR}/qa_test_run_${TIMESTAMP}.log"

# Test configuration
SKIP_SLOW_TESTS=${SKIP_SLOW_TESTS:-false}
RUN_PERFORMANCE_TESTS=${RUN_PERFORMANCE_TESTS:-true}
RUN_STRESS_TESTS=${RUN_STRESS_TESTS:-false}
PARALLEL_WORKERS=${PARALLEL_WORKERS:-4}
TEST_TIMEOUT=${TEST_TIMEOUT:-3600}

echo -e "${BLUE}======================================${NC}"
echo -e "${BLUE}  Salesforce Logs QA Test Suite      ${NC}"
echo -e "${BLUE}======================================${NC}"
echo -e "Timestamp: $(date)"
echo -e "Log file: ${LOG_FILE}"
echo -e ""

# Create log directory
mkdir -p "${LOG_DIR}"

# Function to log messages
log_message() {
    local level=$1
    local message=$2
    local timestamp=$(date '+%Y-%m-%d %H:%M:%S')
    echo -e "${timestamp} [${level}] ${message}" | tee -a "${LOG_FILE}"
}

# Function to run test category
run_test_category() {
    local category=$1
    local test_path=$2
    local markers=$3
    local description=$4
    
    echo -e "\n${BLUE}=== Testing: ${category} ===${NC}"
    echo -e "${description}"
    
    log_message "INFO" "Starting ${category} tests"
    
    local start_time=$(date +%s)
    local pytest_cmd="pytest ${test_path} -v --tb=short"
    
    if [[ -n "${markers}" ]]; then
        pytest_cmd="${pytest_cmd} -m \"${markers}\""
    fi
    
    if [[ "${SKIP_SLOW_TESTS}" == "true" ]]; then
        pytest_cmd="${pytest_cmd} -m \"not slow\""
    fi
    
    # Add timeout
    pytest_cmd="timeout ${TEST_TIMEOUT} ${pytest_cmd}"
    
    echo -e "${YELLOW}Command: ${pytest_cmd}${NC}"
    
    if eval "${pytest_cmd}" 2>&1 | tee -a "${LOG_FILE}"; then
        local end_time=$(date +%s)
        local duration=$((end_time - start_time))
        echo -e "${GREEN}✅ ${category} tests PASSED (${duration}s)${NC}"
        log_message "SUCCESS" "${category} tests completed successfully in ${duration}s"
        return 0
    else
        local end_time=$(date +%s)
        local duration=$((end_time - start_time))
        echo -e "${RED}❌ ${category} tests FAILED (${duration}s)${NC}"
        log_message "ERROR" "${category} tests failed after ${duration}s"
        return 1
    fi
}

# Function to check prerequisites
check_prerequisites() {
    echo -e "\n${BLUE}=== Checking Prerequisites ===${NC}"
    
    local all_good=true
    
    # Check Python and pytest
    if command -v python3 &> /dev/null; then
        echo -e "${GREEN}✅ Python3 found: $(python3 --version)${NC}"
    else
        echo -e "${RED}❌ Python3 not found${NC}"
        all_good=false
    fi
    
    if command -v pytest &> /dev/null; then
        echo -e "${GREEN}✅ Pytest found: $(pytest --version | head -1)${NC}"
    else
        echo -e "${RED}❌ Pytest not found${NC}"
        all_good=false
    fi
    
    # Check database connectivity
    if command -v psql &> /dev/null; then
        echo -e "${GREEN}✅ PostgreSQL client found${NC}"
        
        # Test database connection
        if PGPASSWORD="${DB_PASSWORD:-sfLogs2024Secure!}" psql -h "${DB_HOST:-localhost}" -p "${DB_PORT:-15432}" -U "${DB_USER:-sfadmin}" -d "${DB_NAME:-salesforce_logs_test}" -c "SELECT 1;" &> /dev/null; then
            echo -e "${GREEN}✅ Database connection successful${NC}"
        else
            echo -e "${YELLOW}⚠️ Database connection failed (tests may create mock database)${NC}"
        fi
    else
        echo -e "${YELLOW}⚠️ PostgreSQL client not found${NC}"
    fi
    
    # Check required Python packages
    local required_packages=("asyncpg" "pytest" "pytest-asyncio" "psutil" "prometheus_client")
    for package in "${required_packages[@]}"; do
        if python3 -c "import ${package}" 2>/dev/null; then
            echo -e "${GREEN}✅ ${package} package available${NC}"
        else
            echo -e "${RED}❌ ${package} package missing${NC}"
            all_good=false
        fi
    done
    
    # Check disk space
    local available_space=$(df "${SCRIPT_DIR}" | tail -1 | awk '{print $4}')
    if [[ ${available_space} -gt 1048576 ]]; then  # 1GB in KB
        echo -e "${GREEN}✅ Sufficient disk space available${NC}"
    else
        echo -e "${YELLOW}⚠️ Low disk space (performance tests may fail)${NC}"
    fi
    
    # Check memory
    local available_memory=$(free | grep ^Mem | awk '{print $7}')
    if [[ ${available_memory} -gt 1048576 ]]; then  # 1GB in KB
        echo -e "${GREEN}✅ Sufficient memory available${NC}"
    else
        echo -e "${YELLOW}⚠️ Low memory (stress tests may fail)${NC}"
    fi
    
    if [[ "${all_good}" == "false" ]]; then
        echo -e "\n${RED}❌ Some prerequisites are missing. Please install required dependencies.${NC}"
        echo -e "Install command: ${YELLOW}pip install -r requirements.txt${NC}"
        return 1
    fi
    
    return 0
}

# Function to setup test environment
setup_test_environment() {
    echo -e "\n${BLUE}=== Setting Up Test Environment ===${NC}"
    
    # Set test environment variables
    export TEST_MODE=true
    export DB_HOST=${DB_HOST:-localhost}
    export DB_PORT=${DB_PORT:-15432}
    export DB_NAME=${DB_NAME:-salesforce_logs_test}
    export DB_USER=${DB_USER:-sfadmin}
    export DB_PASSWORD=${DB_PASSWORD:-sfLogs2024Secure!}
    export METRICS_PORT=${METRICS_PORT:-18000}
    export LOG_LEVEL=${LOG_LEVEL:-INFO}
    
    echo -e "${GREEN}✅ Test environment variables set${NC}"
    
    # Clean up any previous test artifacts
    if [[ -d "__pycache__" ]]; then
        find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
        echo -e "${GREEN}✅ Python cache cleaned${NC}"
    fi
    
    if [[ -d ".pytest_cache" ]]; then
        rm -rf .pytest_cache
        echo -e "${GREEN}✅ Pytest cache cleaned${NC}"
    fi
}

# Function to run test suite
run_test_suite() {
    local total_tests=0
    local passed_tests=0
    local failed_tests=0
    local start_time=$(date +%s)
    
    echo -e "\n${BLUE}=== Starting QA Test Suite ===${NC}"
    log_message "INFO" "QA test suite execution started"
    
    # 1. Data Validation Tests
    if run_test_category "Data Validation" "tests/validation/" "" "Testing field mapping, timezone handling, and CSV parsing accuracy"; then
        ((passed_tests++))
    else
        ((failed_tests++))
    fi
    ((total_tests++))
    
    # 2. Security Tests
    if run_test_category "Security Validation" "tests/security/" "" "Testing SQL injection prevention, authentication, and input validation"; then
        ((passed_tests++))
    else
        ((failed_tests++))
    fi
    ((total_tests++))
    
    # 3. Error Handling Tests
    if run_test_category "Error Handling" "tests/error_handling/" "" "Testing error recovery, circuit breakers, and resilience"; then
        ((passed_tests++))
    else
        ((failed_tests++))
    fi
    ((total_tests++))
    
    # 4. Unit Tests
    if run_test_category "Unit Tests" "tests/unit/" "" "Testing individual components and functions"; then
        ((passed_tests++))
    else
        ((failed_tests++))
    fi
    ((total_tests++))
    
    # 5. Integration Tests (excluding slow tests unless specified)
    local integration_markers=""
    if [[ "${SKIP_SLOW_TESTS}" == "true" ]]; then
        integration_markers="not slow"
    fi
    
    if run_test_category "Integration Tests" "tests/integration/" "${integration_markers}" "Testing end-to-end pipeline integration"; then
        ((passed_tests++))
    else
        ((failed_tests++))
    fi
    ((total_tests++))
    
    # 6. Metrics Validation Tests
    if run_test_category "Metrics Validation" "tests/metrics/" "" "Testing Prometheus metrics accuracy and format compliance"; then
        ((passed_tests++))
    else
        ((failed_tests++))
    fi
    ((total_tests++))
    
    # 7. Performance Tests (if enabled)
    if [[ "${RUN_PERFORMANCE_TESTS}" == "true" ]]; then
        local perf_markers="not slow"
        if [[ "${RUN_STRESS_TESTS}" == "true" ]]; then
            perf_markers=""
        fi
        
        if run_test_category "Performance Tests" "tests/performance/" "${perf_markers}" "Testing system performance and scalability"; then
            ((passed_tests++))
        else
            ((failed_tests++))
        fi
        ((total_tests++))
    fi
    
    # Calculate results
    local end_time=$(date +%s)
    local total_duration=$((end_time - start_time))
    local success_rate=$((passed_tests * 100 / total_tests))
    
    # Print summary
    echo -e "\n${BLUE}=== QA Test Suite Summary ===${NC}"
    echo -e "Total test categories: ${total_tests}"
    echo -e "Passed: ${GREEN}${passed_tests}${NC}"
    echo -e "Failed: ${RED}${failed_tests}${NC}"
    echo -e "Success rate: ${success_rate}%"
    echo -e "Total duration: ${total_duration}s ($(($total_duration / 60))m $(($total_duration % 60))s)"
    echo -e "Log file: ${LOG_FILE}"
    
    log_message "INFO" "QA test suite completed: ${passed_tests}/${total_tests} passed (${success_rate}%)"
    
    # Return appropriate exit code
    if [[ ${failed_tests} -eq 0 ]]; then
        echo -e "\n${GREEN}🎉 ALL QA TESTS PASSED! System is ready for production.${NC}"
        return 0
    elif [[ ${success_rate} -ge 80 ]]; then
        echo -e "\n${YELLOW}⚠️ Most tests passed but some failures detected. Review failures before production.${NC}"
        return 1
    else
        echo -e "\n${RED}❌ Significant test failures detected. System is NOT ready for production.${NC}"
        return 2
    fi
}

# Function to generate test report
generate_test_report() {
    echo -e "\n${BLUE}=== Generating Test Report ===${NC}"
    
    local report_file="${LOG_DIR}/qa_test_report_${TIMESTAMP}.html"
    
    # Generate HTML report if pytest-html is available
    if python3 -c "import pytest_html" 2>/dev/null; then
        echo -e "Generating HTML test report..."
        pytest tests/ --html="${report_file}" --self-contained-html -m "not slow" 2>/dev/null || true
        
        if [[ -f "${report_file}" ]]; then
            echo -e "${GREEN}✅ HTML report generated: ${report_file}${NC}"
        fi
    fi
    
    # Generate coverage report if pytest-cov is available
    if python3 -c "import pytest_cov" 2>/dev/null; then
        echo -e "Generating coverage report..."
        local coverage_dir="${LOG_DIR}/coverage_${TIMESTAMP}"
        pytest tests/ --cov=src --cov-report=html:"${coverage_dir}" -m "not slow" 2>/dev/null || true
        
        if [[ -d "${coverage_dir}" ]]; then
            echo -e "${GREEN}✅ Coverage report generated: ${coverage_dir}/index.html${NC}"
        fi
    fi
}

# Function to cleanup after tests
cleanup_after_tests() {
    echo -e "\n${BLUE}=== Cleaning Up ===${NC}"
    
    # Clean up test database if specified
    if [[ "${CLEANUP_TEST_DB}" == "true" ]]; then
        echo -e "Cleaning test database..."
        PGPASSWORD="${DB_PASSWORD}" psql -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d "${DB_NAME}" -c "TRUNCATE TABLE api_calls, event_log_files, processing_runs RESTART IDENTITY CASCADE;" 2>/dev/null || true
    fi
    
    # Clean up temporary files
    find . -name "*.pyc" -delete 2>/dev/null || true
    find . -name "__pycache__" -type d -exec rm -rf {} + 2>/dev/null || true
    
    echo -e "${GREEN}✅ Cleanup completed${NC}"
}

# Function to display help
show_help() {
    echo "Usage: $0 [OPTIONS]"
    echo ""
    echo "QA Test Suite for Salesforce EventMonitoring Logs Pipeline"
    echo ""
    echo "Options:"
    echo "  --skip-slow         Skip slow-running tests (default: false)"
    echo "  --no-performance    Skip performance tests (default: false)"
    echo "  --run-stress        Include stress tests (500K+ records) (default: false)"
    echo "  --cleanup-db        Clean test database after completion (default: false)"
    echo "  --parallel N        Number of parallel workers (default: 4)"
    echo "  --timeout N         Test timeout in seconds (default: 3600)"
    echo "  --help             Show this help message"
    echo ""
    echo "Environment Variables:"
    echo "  DB_HOST            Database host (default: localhost)"
    echo "  DB_PORT            Database port (default: 15432)"
    echo "  DB_NAME            Database name (default: salesforce_logs_test)"
    echo "  DB_USER            Database user (default: sfadmin)"
    echo "  DB_PASSWORD        Database password (default: sfLogs2024Secure!)"
    echo "  METRICS_PORT       Metrics port (default: 18000)"
    echo ""
    echo "Examples:"
    echo "  $0                          # Run full test suite"
    echo "  $0 --skip-slow              # Run tests excluding slow performance tests"
    echo "  $0 --run-stress             # Run all tests including 500K+ record stress tests"
    echo "  $0 --no-performance         # Run only validation and integration tests"
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --skip-slow)
            SKIP_SLOW_TESTS=true
            shift
            ;;
        --no-performance)
            RUN_PERFORMANCE_TESTS=false
            shift
            ;;
        --run-stress)
            RUN_STRESS_TESTS=true
            shift
            ;;
        --cleanup-db)
            CLEANUP_TEST_DB=true
            shift
            ;;
        --parallel)
            PARALLEL_WORKERS="$2"
            shift 2
            ;;
        --timeout)
            TEST_TIMEOUT="$2"
            shift 2
            ;;
        --help)
            show_help
            exit 0
            ;;
        *)
            echo "Unknown option: $1"
            show_help
            exit 1
            ;;
    esac
done

# Main execution
main() {
    log_message "INFO" "QA test execution started with PID $$"
    
    # Check prerequisites
    if ! check_prerequisites; then
        log_message "ERROR" "Prerequisites check failed"
        exit 1
    fi
    
    # Setup test environment
    setup_test_environment
    
    # Run test suite
    local exit_code=0
    if ! run_test_suite; then
        exit_code=$?
    fi
    
    # Generate reports
    generate_test_report
    
    # Cleanup
    cleanup_after_tests
    
    log_message "INFO" "QA test execution completed with exit code ${exit_code}"
    
    # Final summary
    echo -e "\n${BLUE}=== Final Summary ===${NC}"
    echo -e "Configuration used:"
    echo -e "  Skip slow tests: ${SKIP_SLOW_TESTS}"
    echo -e "  Run performance tests: ${RUN_PERFORMANCE_TESTS}"
    echo -e "  Run stress tests: ${RUN_STRESS_TESTS}"
    echo -e "  Test timeout: ${TEST_TIMEOUT}s"
    echo -e ""
    echo -e "Results saved to: ${LOG_DIR}/"
    echo -e "Complete log: ${LOG_FILE}"
    
    exit ${exit_code}
}

# Run main function
main "$@"