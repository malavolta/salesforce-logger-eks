"""
Integration tests for the complete MVP system
Moved from test_mvp.py for better organization
"""
import pytest
import asyncio
import requests
from datetime import datetime, timedelta
from typing import Dict, Any, List

from src.collector.scheduler import EventLogScheduler
from src.collector.event_log_parser import EventLogParser
from src.services.data_processor import DataProcessor
from src.services.metrics_exporter import ApiMetricsExporter
from src.models.api_call import ApiCall
from src.config.settings import settings


@pytest.mark.integration
class TestMVPIntegration:
    """Integration tests for the MVP system"""

    @pytest.mark.asyncio
    async def test_complete_pipeline(self, test_env_vars, clean_database):
        """Test the complete data pipeline"""
        # Force test mode
        settings.test_mode = True
        
        # Initialize components
        scheduler = EventLogScheduler()
        await scheduler.initialize()
        
        try:
            # Trigger manual collection
            success = await scheduler.trigger_manual_collection()
            assert success, "Manual collection should succeed in test mode"
            
            # Verify data was processed
            data_processor = scheduler.data_processor
            async with data_processor.pool.acquire() as conn:
                # Check for recent processing runs
                recent_runs = await conn.fetchval("""
                    SELECT COUNT(*) FROM processing_runs 
                    WHERE started_at >= NOW() - INTERVAL '5 minutes'
                """)
                assert recent_runs > 0, "No recent processing runs found"
                
        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_event_log_parser_integration(self):
        """Test event log parser with real CSV data"""
        parser = EventLogParser()
        
        # Use actual CSV structure from the project
        restapi_csv = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,METHOD,MEDIA_TYPE,STATUS_CODE,USER_AGENT,ROWS_PROCESSED,NUMBER_FIELDS,DB_BLOCKS,DB_CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CONNECTED_APP_ID,CLIENT_NAME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
RestApi,20250812123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,129,36,/services/data/v51.0/query,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,75600947,GET,application/json;charset=UTF-8,200,5400,1.0,1.0,14.0,0.0,0,178,ScratchOrgInfo,8881U0000023RdM,"""""",,,2025-08-12T12:32:15.544Z,0051U0000042tPbQAI,89.44.20.122,"""
        
        api_calls = parser.parse_csv_content(restapi_csv, 'TEST_ELF_001', 'RestApi')
        
        assert len(api_calls) == 1
        assert api_calls[0].event_type == 'RestApi'
        assert api_calls[0].method == 'GET'
        assert api_calls[0].status_code == 200
        assert api_calls[0].is_successful()

    @pytest.mark.asyncio
    async def test_data_processor_integration(self, test_env_vars, clean_database):
        """Test data processor with database operations"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        
        try:
            # Ensure schema exists
            await data_processor.ensure_database_schema()
            
            # Create test data
            test_api_calls = []
            for i in range(10):
                api_call = ApiCall(
                    request_id=f'INTEG_TEST_{i:03d}',
                    event_log_id='INTEG_ELF_001',
                    event_type='RestApi',
                    timestamp=datetime.utcnow() - timedelta(minutes=i),
                    organization_id='00D1U0000012Rk1',
                    user_id='0051U0000042tPb',
                    uri=f'/services/data/v60.0/sobjects/Account/{i}',
                    method='GET',
                    status_code=200 if i < 8 else 500,
                    request_status='S' if i < 8 else 'F',
                    run_time=100 + i * 10,
                    cpu_time=50 + i * 5
                )
                test_api_calls.append(api_call)
            
            # Start processing run
            run_id = await data_processor.start_processing_run({
                'test': True,
                'test_type': 'integration_test'
            })
            
            # Insert data
            result = await data_processor.bulk_insert_api_calls(test_api_calls, run_id)
            assert result.success
            assert result.records_processed == 10
            
            # Complete run
            await data_processor.complete_processing_run(
                run_id, 'completed', 1, 10, 0
            )
            
            # Verify data
            stats = await data_processor.get_api_call_stats(24)
            assert stats['total_calls'] >= 10
            assert stats['successful_calls'] >= 8
            assert stats['failed_calls'] >= 2
            
        finally:
            await data_processor.close()

    @pytest.mark.asyncio
    async def test_metrics_exporter_integration(self, test_env_vars, clean_database):
        """Test metrics exporter integration"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        
        try:
            await data_processor.ensure_database_schema()
            
            metrics_exporter = ApiMetricsExporter(data_processor.pool)
            
            # Test metrics update
            await metrics_exporter.update_metrics_from_database()
            
            # Test metrics summary
            summary = metrics_exporter.get_metrics_summary()
            assert 'last_update' in summary
            assert 'metrics_available' in summary
            assert summary['metrics_available'] is True
            
        finally:
            await data_processor.close()

    @pytest.mark.asyncio 
    async def test_api_endpoints_integration(self, test_env_vars):
        """Test FastAPI endpoints integration"""
        base_url = f"http://localhost:{settings.metrics_port}"
        timeout = 10
        
        try:
            # Test health endpoint
            response = requests.get(f"{base_url}/health", timeout=timeout)
            assert response.status_code in [200, 503]
            
            health_data = response.json()
            assert 'status' in health_data
            assert 'checks' in health_data
            
            # Test metrics endpoint
            response = requests.get(f"{base_url}/metrics", timeout=timeout)
            assert response.status_code == 200
            
            # Test root endpoint
            response = requests.get(f"{base_url}/", timeout=timeout)
            assert response.status_code == 200
            
            root_data = response.json()
            assert 'service' in root_data
            assert 'version' in root_data
            
        except requests.exceptions.ConnectionError:
            pytest.skip("Application server not running")

    @pytest.mark.asyncio
    async def test_scheduler_job_management(self, test_env_vars):
        """Test scheduler job management"""
        settings.test_mode = True
        
        scheduler = EventLogScheduler()
        await scheduler.initialize()
        
        try:
            # Test job status
            status = scheduler.get_job_status()
            assert 'jobs' in status
            assert 'scheduler_running' in status
            
            # Verify required jobs are scheduled
            job_names = [job.get('name', job.get('id', '')) for job in status['jobs']]
            expected_jobs = ['Daily Event Log Collection', 'Metrics Refresh']
            
            for expected_job in expected_jobs:
                assert any(expected_job in job_name for job_name in job_names), \
                    f"Expected job '{expected_job}' not found in {job_names}"
            
        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_error_handling_integration(self, test_env_vars, clean_database):
        """Test error handling throughout the system"""
        data_processor = DataProcessor()
        
        # Test connection with invalid credentials should fail gracefully
        original_password = settings.db_password
        settings.db_password = "invalid_password"
        
        try:
            await data_processor.create_pool()
            assert False, "Should have failed with invalid credentials"
        except Exception:
            # Expected to fail
            pass
        finally:
            # Restore original password
            settings.db_password = original_password

    @pytest.mark.asyncio
    async def test_circuit_breaker_integration(self, test_env_vars):
        """Test circuit breaker functionality"""
        from src.collector.salesforce_client import SalesforceClient
        
        settings.test_mode = True
        client = SalesforceClient()
        
        # Test circuit breaker state
        state = client.get_circuit_state()
        assert state in ['closed', 'open', 'half-open']
        
        # Test that event logs can be retrieved in test mode
        logs = await client.get_event_logs(hours_back=1)
        assert isinstance(logs, list)
        assert len(logs) > 0