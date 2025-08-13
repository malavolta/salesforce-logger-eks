#!/usr/bin/env python3
"""
Test script for Salesforce Event Monitoring MVP
Tests all major components: scheduler, parser, database, metrics, and API endpoints
"""

import asyncio
import asyncpg
import requests
import json
import sys
import os
from datetime import datetime, timedelta
from typing import Dict, Any, List

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'src'))

from src.collector.scheduler import EventLogScheduler
from src.collector.event_log_parser import EventLogParser
from src.services.data_processor import DataProcessor
from src.services.metrics_exporter import ApiMetricsExporter
from src.models.api_call import ApiCall
from src.config.settings import settings

# Test configuration
TEST_CONFIG = {
    'api_url': f'http://localhost:{settings.metrics_port}',
    'prometheus_url': f'http://localhost:9090',  # Default Prometheus port
    'test_mode': True,
    'timeout': 30
}

class MVPTester:
    """Comprehensive MVP testing suite"""
    
    def __init__(self):
        self.results = {
            'tests_run': 0,
            'tests_passed': 0,
            'tests_failed': 0,
            'details': []
        }
        self.scheduler = None
        self.data_processor = None
        
    def log_test_result(self, test_name: str, success: bool, message: str = "", details: Any = None):
        """Log test result"""
        self.results['tests_run'] += 1
        if success:
            self.results['tests_passed'] += 1
            status = "✅ PASS"
        else:
            self.results['tests_failed'] += 1
            status = "❌ FAIL"
        
        result = {
            'test': test_name,
            'status': status,
            'message': message,
            'details': details,
            'timestamp': datetime.utcnow().isoformat()
        }
        
        self.results['details'].append(result)
        print(f"{status}: {test_name} - {message}")
        
        if details and not success:
            print(f"   Details: {details}")

    async def test_database_connection(self):
        """Test PostgreSQL database connection and schema"""
        test_name = "Database Connection & Schema"
        
        try:
            # Override settings for local testing
            import os
            os.environ['DB_HOST'] = 'localhost'
            os.environ['DB_PORT'] = '15432'
            os.environ['DB_PASSWORD'] = 'sfpass123'
            
            # Create data processor
            self.data_processor = DataProcessor()
            await self.data_processor.create_pool()
            
            # Test basic connectivity
            async with self.data_processor.pool.acquire() as conn:
                result = await conn.fetchval("SELECT 1")
                assert result == 1
            
            # Test schema creation
            await self.data_processor.ensure_database_schema()
            
            # Verify tables exist
            async with self.data_processor.pool.acquire() as conn:
                tables = await conn.fetch("""
                    SELECT table_name FROM information_schema.tables 
                    WHERE table_schema = 'public' 
                    AND table_name IN ('api_calls', 'event_log_files', 'processing_runs')
                """)
                
                table_names = [row['table_name'] for row in tables]
                expected_tables = ['api_calls', 'event_log_files', 'processing_runs']
                
                for table in expected_tables:
                    assert table in table_names, f"Table {table} not found"
            
            self.log_test_result(test_name, True, "Database connection and schema validated")
            return True
            
        except Exception as e:
            self.log_test_result(test_name, False, f"Database test failed: {str(e)}")
            return False

    async def test_event_log_parser(self):
        """Test Event Log File parsing functionality"""
        test_name = "Event Log Parser"
        
        try:
            parser = EventLogParser()
            
            # Test RestApi parsing
            restapi_csv = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,METHOD,MEDIA_TYPE,STATUS_CODE,USER_AGENT,ROWS_PROCESSED,NUMBER_FIELDS,DB_BLOCKS,DB_CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CONNECTED_APP_ID,CLIENT_NAME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
RestApi,20250812123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,129,36,/services/data/v51.0/query,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,75600947,GET,application/json;charset=UTF-8,200,5400,1.0,1.0,14.0,0.0,0,178,ScratchOrgInfo,8881U0000023RdM,"""""",,,2025-08-12T12:32:15.544Z,0051U0000042tPbQAI,89.44.20.122,
RestApi,20250812123215.67,54g3xZdXjflNXBGPgO_Kkk,00D1U0000012Rk1,0051U0000042tPb,21,14,/services/data/v51.0/sobjects/Account,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,4252885,POST,application/json;charset=UTF-8,201,5400,1.0,1.0,11.0,0.0,156,298,Account,8881U0000023RdM,"""""",,,2025-08-12T12:32:15.673Z,0051U0000042tPbQAI,89.44.20.122,"""
            
            api_calls = parser.parse_csv_content(restapi_csv, 'TEST001', 'RestApi')
            
            assert len(api_calls) == 2, f"Expected 2 API calls, got {len(api_calls)}"
            assert api_calls[0].event_type == 'RestApi'
            assert api_calls[0].method == 'GET'
            assert api_calls[0].status_code == 200
            assert api_calls[0].is_successful()
            
            assert api_calls[1].method == 'POST'
            assert api_calls[1].status_code == 201
            assert api_calls[1].entity_name == 'Account'
            
            # Test API parsing
            api_csv = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,API_TYPE,API_VERSION,CLIENT_NAME,METHOD_NAME,ENTITY_NAME,ROWS_PROCESSED,REQUEST_SIZE,RESPONSE_SIZE,DB_BLOCKS,DB_CPU_TIME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
API,20250812214348.023,54gY2nGFwbDpdBGPgOXRyk,00D1U0000012Rk1,0051U0000042tPb,20,10,Api,nLGI1lqDIPOmcH5g,,Standard,,10148214,P,63.0,,get_user_info,,,557,1516,214,0,,,2025-08-12T21:43:48.025Z,0051U0000042tPbQAI,89.44.20.122,"""
            
            api_calls_api = parser.parse_csv_content(api_csv, 'TEST002', 'API')
            
            assert len(api_calls_api) == 1
            assert api_calls_api[0].event_type == 'API'
            assert api_calls_api[0].method_name == 'get_user_info'
            assert api_calls_api[0].api_type == 'P'
            
            self.log_test_result(test_name, True, f"Parsed {len(api_calls) + len(api_calls_api)} API calls successfully")
            return True
            
        except Exception as e:
            self.log_test_result(test_name, False, f"Parser test failed: {str(e)}")
            return False

    async def test_data_processing(self):
        """Test data processing and database insertion"""
        test_name = "Data Processing & Database Insertion"
        
        try:
            if not self.data_processor:
                self.data_processor = DataProcessor()
                await self.data_processor.create_pool()
            
            # Create test data
            test_api_calls = []
            for i in range(5):
                api_call = ApiCall(
                    request_id=f'TEST_REQ_{i:03d}',
                    event_log_id='TEST_ELF_001',
                    event_type='RestApi',
                    timestamp=datetime.utcnow() - timedelta(hours=1),
                    organization_id='00D1U0000012Rk1',
                    user_id='0051U0000042tPb',
                    uri=f'/services/data/v60.0/sobjects/Account/{i}',
                    method='GET',
                    status_code=200 if i < 4 else 500,  # One error
                    request_status='S' if i < 4 else 'F',
                    run_time=100 + i * 10,
                    cpu_time=50 + i * 5,
                    request_size=200,
                    response_size=500 + i * 100
                )
                test_api_calls.append(api_call)
            
            # Start processing run
            run_id = await self.data_processor.start_processing_run({
                'test': True,
                'test_name': 'MVP Test Run'
            })
            
            # Insert data
            result = await self.data_processor.bulk_insert_api_calls(test_api_calls, run_id)
            
            assert result.success or result.records_processed > 0
            assert result.records_processed == 5
            
            # Complete run
            await self.data_processor.complete_processing_run(
                run_id, 'completed', 1, 5, 0
            )
            
            # Verify data in database
            async with self.data_processor.pool.acquire() as conn:
                count = await conn.fetchval(
                    "SELECT COUNT(*) FROM api_calls WHERE processing_run_id = $1",
                    run_id
                )
                assert count == 5
            
            # Test stats function
            stats = await self.data_processor.get_api_call_stats(24)
            assert 'total_calls' in stats
            
            self.log_test_result(test_name, True, f"Processed {result.records_processed} records successfully")
            return True
            
        except Exception as e:
            self.log_test_result(test_name, False, f"Data processing test failed: {str(e)}")
            return False

    async def test_scheduler_initialization(self):
        """Test scheduler initialization and setup"""
        test_name = "Scheduler Initialization"
        
        try:
            # Force test mode
            settings.test_mode = True
            
            self.scheduler = EventLogScheduler()
            await self.scheduler.initialize()
            
            assert self.scheduler.data_processor is not None
            assert self.scheduler.metrics_exporter is not None
            
            # Test job scheduling
            status = self.scheduler.get_job_status()
            assert 'jobs' in status
            assert len(status['jobs']) > 0
            
            # Verify jobs are scheduled
            job_names = [job['name'] for job in status['jobs']]
            expected_jobs = ['Daily Event Log Collection', 'Metrics Refresh']
            
            for job_name in expected_jobs:
                assert job_name in job_names, f"Job '{job_name}' not found"
            
            self.log_test_result(test_name, True, f"Scheduler initialized with {len(status['jobs'])} jobs")
            return True
            
        except Exception as e:
            self.log_test_result(test_name, False, f"Scheduler test failed: {str(e)}")
            return False

    async def test_manual_collection(self):
        """Test manual collection trigger"""
        test_name = "Manual Collection Execution"
        
        try:
            if not self.scheduler:
                await self.test_scheduler_initialization()
            
            # Trigger manual collection
            success = await self.scheduler.trigger_manual_collection()
            
            assert success, "Manual collection should succeed in test mode"
            
            # Verify data was created
            if self.scheduler.data_processor:
                async with self.scheduler.data_processor.pool.acquire() as conn:
                    # Check for recent processing runs
                    recent_runs = await conn.fetchval("""
                        SELECT COUNT(*) FROM processing_runs 
                        WHERE started_at >= NOW() - INTERVAL '5 minutes'
                    """)
                    
                    # Should have at least one recent run
                    assert recent_runs > 0, "No recent processing runs found"
            
            self.log_test_result(test_name, True, "Manual collection executed successfully")
            return True
            
        except Exception as e:
            self.log_test_result(test_name, False, f"Manual collection test failed: {str(e)}")
            return False

    async def test_api_endpoints(self):
        """Test FastAPI endpoints"""
        test_name = "API Endpoints"
        
        try:
            base_url = TEST_CONFIG['api_url']
            timeout = TEST_CONFIG['timeout']
            
            # Test health endpoint
            response = requests.get(f"{base_url}/health", timeout=timeout)
            assert response.status_code in [200, 503], f"Health endpoint returned {response.status_code}"
            
            health_data = response.json()
            assert 'status' in health_data
            assert 'checks' in health_data
            
            # Test metrics endpoint
            response = requests.get(f"{base_url}/metrics", timeout=timeout)
            assert response.status_code == 200
            assert 'salesforce_' in response.text, "Prometheus metrics not found"
            
            # Test stats endpoint
            response = requests.get(f"{base_url}/stats", timeout=timeout)
            assert response.status_code == 200
            
            stats_data = response.json()
            assert 'scheduler' in stats_data or 'error' in stats_data
            
            # Test scheduler status
            response = requests.get(f"{base_url}/scheduler/status", timeout=timeout)
            assert response.status_code == 200
            
            self.log_test_result(test_name, True, "All API endpoints responding correctly")
            return True
            
        except Exception as e:
            self.log_test_result(test_name, False, f"API endpoints test failed: {str(e)}")
            return False

    async def test_metrics_export(self):
        """Test Prometheus metrics export"""
        test_name = "Metrics Export"
        
        try:
            if not self.data_processor:
                self.data_processor = DataProcessor()
                await self.data_processor.create_pool()
            
            metrics_exporter = ApiMetricsExporter(self.data_processor.pool)
            
            # Test metrics update (should not fail even with no data)
            await metrics_exporter.update_metrics_from_database()
            
            # Test metrics summary
            summary = metrics_exporter.get_metrics_summary()
            assert 'last_update' in summary
            assert 'metrics_available' in summary
            assert summary['metrics_available'] == True
            
            self.log_test_result(test_name, True, "Metrics export system working correctly")
            return True
            
        except Exception as e:
            self.log_test_result(test_name, False, f"Metrics export test failed: {str(e)}")
            return False

    async def test_complete_flow(self):
        """Test complete end-to-end flow"""
        test_name = "Complete End-to-End Flow"
        
        try:
            # This test combines everything
            success = True
            
            # 1. Initialize scheduler
            if not self.scheduler:
                await self.test_scheduler_initialization()
                success &= self.results['details'][-1]['status'] == "✅ PASS"
            
            # 2. Run collection
            if success:
                await self.test_manual_collection() 
                success &= self.results['details'][-1]['status'] == "✅ PASS"
            
            # 3. Check API endpoints
            if success:
                await self.test_api_endpoints()
                success &= self.results['details'][-1]['status'] == "✅ PASS"
            
            if success:
                self.log_test_result(test_name, True, "Complete end-to-end flow successful")
            else:
                self.log_test_result(test_name, False, "End-to-end flow had failures")
                
            return success
            
        except Exception as e:
            self.log_test_result(test_name, False, f"End-to-end flow test failed: {str(e)}")
            return False

    async def run_all_tests(self):
        """Run all tests in sequence"""
        print("🚀 Starting Salesforce Event Monitoring MVP Tests")
        print("=" * 60)
        
        # Force test mode and local database configuration
        os.environ['TEST_MODE'] = 'true'
        os.environ['DB_HOST'] = 'localhost'
        os.environ['DB_PORT'] = '15432'
        os.environ['DB_PASSWORD'] = 'sfpass123'
        os.environ['METRICS_PORT'] = '18000'
        
        # Reload settings with new environment variables
        from src.config.settings import Settings
        global settings
        settings = Settings()
        settings.test_mode = True
        
        # Run tests in logical order
        test_sequence = [
            self.test_database_connection,
            self.test_event_log_parser,
            self.test_data_processing,
            self.test_scheduler_initialization,
            self.test_manual_collection,
            self.test_api_endpoints,
            self.test_metrics_export,
            self.test_complete_flow
        ]
        
        for test_func in test_sequence:
            try:
                await test_func()
            except Exception as e:
                test_name = test_func.__name__.replace('test_', '').replace('_', ' ').title()
                self.log_test_result(test_name, False, f"Unexpected error: {str(e)}")
            
            print()  # Add spacing between tests

    def print_final_results(self):
        """Print final test results"""
        print("=" * 60)
        print("📊 FINAL TEST RESULTS")
        print("=" * 60)
        
        total = self.results['tests_run']
        passed = self.results['tests_passed'] 
        failed = self.results['tests_failed']
        success_rate = (passed / total * 100) if total > 0 else 0
        
        print(f"Total Tests: {total}")
        print(f"Passed: {passed} ✅")
        print(f"Failed: {failed} ❌")
        print(f"Success Rate: {success_rate:.1f}%")
        
        if failed > 0:
            print("\n❌ FAILED TESTS:")
            for detail in self.results['details']:
                if detail['status'] == "❌ FAIL":
                    print(f"  - {detail['test']}: {detail['message']}")
        
        print("\n🎯 NEXT STEPS:")
        if failed == 0:
            print("✅ All tests passed! Your MVP is ready for deployment.")
            print("   - Deploy to Kubernetes using the provided configurations")
            print("   - Monitor the Grafana dashboard for API metrics")
            print("   - Schedule will run automatically at 2 AM daily")
        else:
            print("❌ Some tests failed. Please address the issues above.")
            print("   - Check database connectivity and schema")
            print("   - Verify Salesforce credentials (if not in test mode)")
            print("   - Ensure all dependencies are installed")
        
        print("\n📈 MONITORING:")
        print(f"   - Health Check: {TEST_CONFIG['api_url']}/health")
        print(f"   - Metrics: {TEST_CONFIG['api_url']}/metrics")
        print(f"   - Stats: {TEST_CONFIG['api_url']}/stats")
        print(f"   - Scheduler: {TEST_CONFIG['api_url']}/scheduler/status")
        
        return failed == 0

    async def cleanup(self):
        """Cleanup resources"""
        try:
            if self.scheduler:
                await self.scheduler.stop()
            
            if self.data_processor:
                await self.data_processor.close()
                
            print("\n🧹 Cleanup completed")
            
        except Exception as e:
            print(f"\n⚠️  Cleanup warning: {str(e)}")


async def main():
    """Main test execution"""
    tester = MVPTester()
    
    try:
        await tester.run_all_tests()
        success = tester.print_final_results()
        
        # Exit with appropriate code
        sys.exit(0 if success else 1)
        
    except KeyboardInterrupt:
        print("\n\n⚠️  Tests interrupted by user")
        sys.exit(1)
        
    except Exception as e:
        print(f"\n\n💥 Test suite failed with unexpected error: {str(e)}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
        
    finally:
        await tester.cleanup()


if __name__ == "__main__":
    asyncio.run(main())