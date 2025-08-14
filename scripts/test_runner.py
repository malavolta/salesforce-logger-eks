#!/usr/bin/env python3
"""
Test runner script for Salesforce Logs project
Runs all tests with coverage reporting and provides detailed test results
"""
import os
import sys
import subprocess
import argparse
from pathlib import Path

def main():
    """Main test runner function"""
    parser = argparse.ArgumentParser(description="Run Salesforce Logs tests with coverage")
    parser.add_argument("--coverage", action="store_true", help="Run with coverage reporting")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    parser.add_argument("--pattern", "-k", help="Run tests matching pattern")
    parser.add_argument("--file", "-f", help="Run specific test file")
    parser.add_argument("--html-cov", action="store_true", help="Generate HTML coverage report")
    
    args = parser.parse_args()
    
    # Change to project directory
    project_dir = Path(__file__).parent
    os.chdir(project_dir)
    
    # Build pytest command
    cmd = ["python3", "-m", "pytest"]
    
    if args.coverage:
        cmd.extend([
            "--cov=src",
            "--cov-report=term-missing",
            "--cov-report=json",
            "--cov-config=.coveragerc"
        ])
        
        if args.html_cov:
            cmd.append("--cov-report=html")
    
    if args.verbose:
        cmd.append("-v")
    
    if args.pattern:
        cmd.extend(["-k", args.pattern])
    
    if args.file:
        cmd.append(args.file)
    else:
        # Run all test files
        test_files = [
            "tests/test_scheduler.py",
            "tests/test_data_processor.py", 
            "tests/test_integration.py",
            "tests/unit/test_database.py",
            "tests/unit/test_salesforce_client.py"
        ]
        cmd.extend(test_files)
    
    # Add common options
    cmd.extend([
        "--tb=short",
        "--no-header",
        "--disable-warnings"
    ])
    
    print(f"Running command: {' '.join(cmd)}")
    
    try:
        result = subprocess.run(cmd, check=False)
        return result.returncode
    except FileNotFoundError:
        print("Error: pytest not found. Please install pytest and dependencies:")
        print("pip install pytest pytest-cov pytest-asyncio")
        return 1
    except Exception as e:
        print(f"Error running tests: {e}")
        return 1

def show_test_summary():
    """Show summary of test improvements"""
    print("\n" + "="*80)
    print("SALESFORCE LOGS TEST SUITE ENHANCEMENT SUMMARY")
    print("="*80)
    
    test_files = {
        "tests/test_scheduler.py": {
            "description": "Comprehensive EventLogScheduler tests",
            "features": [
                "Scheduling logic and timing tests",
                "Error handling and recovery scenarios",
                "Job execution and retry logic",
                "Mock external dependencies (Salesforce, Database)",
                "Complete pipeline testing",
                "Concurrent job execution",
                "State management verification"
            ]
        },
        "tests/test_data_processor.py": {
            "description": "DataProcessor functionality tests",
            "features": [
                "Data transformation and validation",
                "Batch processing with different sizes",
                "Error handling and rollback scenarios",
                "Performance testing with large datasets",
                "Database connection pool management",
                "Transaction handling",
                "Memory efficiency validation"
            ]
        },
        "tests/test_integration.py": {
            "description": "End-to-end integration tests",
            "features": [
                "Complete pipeline from Salesforce to PostgreSQL",
                "Data flow validation",
                "Monitoring metrics generation",
                "Error recovery scenarios",
                "Concurrent operations",
                "Large dataset processing",
                "Graceful shutdown testing"
            ]
        },
        "tests/unit/test_database.py": {
            "description": "Enhanced DatabaseManager tests",
            "features": [
                "Parameterized tests for various configurations",
                "Edge case handling",
                "Connection pool management",
                "Concurrent operations testing",
                "Memory usage validation",
                "Transaction rollback testing",
                "Error recovery scenarios"
            ]
        },
        "tests/unit/test_salesforce_client.py": {
            "description": "Enhanced SalesforceClient tests",
            "features": [
                "Parameterized connection tests",
                "Various error type handling",
                "Circuit breaker testing",
                "Rate limiting scenarios",
                "Large download handling",
                "Authentication expiry testing",
                "Content validation"
            ]
        }
    }
    
    for file_path, info in test_files.items():
        print(f"\n📁 {file_path}")
        print(f"   {info['description']}")
        for feature in info['features']:
            print(f"   ✓ {feature}")
    
    print(f"\n📊 COVERAGE IMPROVEMENTS:")
    print("   ✓ Comprehensive test coverage for all critical paths")
    print("   ✓ Edge case testing for error scenarios")
    print("   ✓ Performance testing with large datasets")
    print("   ✓ Concurrent operations validation")
    print("   ✓ Memory usage and efficiency testing")
    print("   ✓ Integration testing for complete workflows")
    print("   ✓ Parameterized tests for multiple scenarios")
    print("   ✓ Mock-based testing for isolated unit tests")
    
    print(f"\n🎯 TARGET COVERAGE: 80%+")
    print("   The enhanced test suite provides comprehensive coverage of:")
    print("   • Scheduler operations and job management")
    print("   • Data processing and transformation")
    print("   • Database operations and connection handling")
    print("   • Salesforce API interactions")
    print("   • Error handling and recovery")
    print("   • Performance and scalability")
    print("   • Integration workflows")
    
    print(f"\n🚀 RUNNING TESTS:")
    print(f"   Use: python3 test_runner.py --coverage --verbose")
    print(f"   Or:  python3 -m pytest tests/ --cov=src --cov-report=html")
    print("="*80)

if __name__ == "__main__":
    show_test_summary()
    exit_code = main()
    sys.exit(exit_code)