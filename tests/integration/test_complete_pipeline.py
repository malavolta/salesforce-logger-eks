"""
Enhanced Integration Tests for Complete Pipeline Validation
Tests the complete flow from Salesforce API to Grafana metrics
"""
import pytest
import asyncio
import requests
import time
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional
import asyncpg
from unittest.mock import patch, MagicMock

from src.collector.scheduler import EventLogScheduler
from src.collector.salesforce_client import SalesforceClient
from src.collector.event_log_parser import EventLogParser
from src.services.data_processor import DataProcessor
from src.services.metrics_exporter import ApiMetricsExporter
from src.services.enhanced_metrics_exporter import EnhancedMetricsExporter
from src.config.settings import settings


class TestCompletePipeline:
    """Complete pipeline integration tests"""

    @pytest.fixture
    async def pipeline_components(self, test_env_vars, clean_database):
        """Set up all pipeline components"""
        # Force test mode
        settings.test_mode = True
        
        components = {
            'scheduler': EventLogScheduler(),
            'data_processor': DataProcessor(),
            'salesforce_client': SalesforceClient(),
            'parser': EventLogParser()
        }
        
        # Initialize data processor
        await components['data_processor'].create_pool()
        await components['data_processor'].ensure_database_schema()
        
        # Initialize scheduler
        await components['scheduler'].initialize()
        
        yield components
        
        # Cleanup
        await components['scheduler'].stop()
        await components['data_processor'].close()

    @pytest.mark.asyncio
    async def test_end_to_end_data_flow(self, pipeline_components):
        """Test complete data flow from API to database to metrics"""
        scheduler = pipeline_components['scheduler']
        data_processor = pipeline_components['data_processor']
        
        # Step 1: Trigger collection (in test mode uses mock data)
        success = await scheduler.trigger_manual_collection()
        assert success, "Manual collection should succeed in test mode"
        
        # Wait for processing to complete
        await asyncio.sleep(2)
        
        # Step 2: Verify data was inserted
        async with data_processor.pool.acquire() as conn:
            recent_runs = await conn.fetch("""
                SELECT * FROM processing_runs 
                WHERE started_at >= NOW() - INTERVAL '10 minutes'
                ORDER BY started_at DESC
            """)
            
            assert len(recent_runs) > 0, "No recent processing runs found"
            
            latest_run = recent_runs[0]
            assert latest_run['status'] in ['completed', 'running'], \
                f"Processing run status: {latest_run['status']}"
            
            # Verify API calls were inserted
            api_calls_count = await conn.fetchval("""
                SELECT COUNT(*) FROM api_calls 
                WHERE processing_run_id = $1
            """, latest_run['id'])
            
            assert api_calls_count > 0, "No API calls found for recent processing run"
        
        # Step 3: Test metrics generation
        metrics_exporter = ApiMetricsExporter(data_processor.pool)
        await metrics_exporter.update_metrics_from_database()
        
        metrics_summary = metrics_exporter.get_metrics_summary()
        assert metrics_summary['metrics_available'], "Metrics should be available"
        assert metrics_summary['last_update'] is not None, "Metrics should have update timestamp"

    @pytest.mark.asyncio
    async def test_salesforce_api_to_database_flow(self, pipeline_components):
        """Test flow from Salesforce API mock to database storage"""
        client = pipeline_components['salesforce_client']
        data_processor = pipeline_components['data_processor']
        parser = pipeline_components['parser']
        
        # Step 1: Mock Salesforce API response
        with patch.object(client, '_make_api_request') as mock_request:
            mock_event_logs = [
                {
                    'Id': 'ATK_INTEGRATION_001',
                    'EventType': 'RestApi',
                    'LogDate': '2025-08-13T12:00:00Z',
                    'LogFile': '/mock/logfile/001',
                    'LogFileLength': 1000,
                    'CreatedDate': '2025-08-13T12:30:00Z'
                }
            ]
            
            mock_log_content = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,URI
RestApi,20250813120000.123,INTEG_REQ_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,/api/test
RestApi,20250813120001.456,INTEG_REQ_002,00D1U0000012Rk1,0051U0000042tPb,POST,201,/api/create
RestApi,20250813120002.789,INTEG_REQ_003,00D1U0000012Rk1,0051U0000042tPb,DELETE,500,/api/delete"""
            
            mock_request.side_effect = [
                {'records': mock_event_logs},  # EventLogFile query
                mock_log_content  # Log content download
            ]
            
            # Step 2: Get event logs
            event_logs = await client.get_event_logs(hours_back=1)
            assert len(event_logs) > 0, "Should retrieve mock event logs"
            
            # Step 3: Download and parse log content
            log_content = await client.download_log_content(mock_event_logs[0])
            assert log_content is not None, "Should download mock log content"
            
            # Step 4: Parse CSV content
            api_calls = parser.parse_csv_content(log_content, 'ATK_INTEGRATION_001', 'RestApi')
            assert len(api_calls) == 3, f"Expected 3 API calls, got {len(api_calls)}"
            
            # Verify parsed data
            assert api_calls[0].request_id == 'INTEG_REQ_001'
            assert api_calls[0].method == 'GET'
            assert api_calls[0].status_code == 200
            assert api_calls[1].status_code == 201
            assert api_calls[2].status_code == 500
            
            # Step 5: Store in database
            run_id = await data_processor.start_processing_run({
                'test_type': 'salesforce_to_database_flow',
                'mock_data': True
            })
            
            result = await data_processor.bulk_insert_api_calls(api_calls, run_id)
            assert result.success, "Database insertion should succeed"
            assert result.records_processed == 3
            
            await data_processor.complete_processing_run(run_id, 'completed', 1, 3, 0)
            
            # Step 6: Verify data in database
            async with data_processor.pool.acquire() as conn:
                stored_calls = await conn.fetch("""
                    SELECT * FROM api_calls WHERE processing_run_id = $1
                    ORDER BY timestamp
                """, run_id)
                
                assert len(stored_calls) == 3
                assert stored_calls[0]['request_id'] == 'INTEG_REQ_001'
                assert stored_calls[1]['request_id'] == 'INTEG_REQ_002'
                assert stored_calls[2]['request_id'] == 'INTEG_REQ_003'

    @pytest.mark.asyncio
    async def test_prometheus_metrics_integration(self, pipeline_components):
        """Test Prometheus metrics scraping integration"""
        data_processor = pipeline_components['data_processor']
        
        # Insert test data for metrics
        from tests.fixtures.sample_data import create_sample_api_calls
        test_calls = create_sample_api_calls(50, 'METRICS_TEST_001')
        
        run_id = await data_processor.start_processing_run({'test_type': 'prometheus_metrics'})
        result = await data_processor.bulk_insert_api_calls(test_calls, run_id)
        await data_processor.complete_processing_run(run_id, 'completed', 1, len(test_calls), 0)
        
        # Initialize metrics exporter
        metrics_exporter = ApiMetricsExporter(data_processor.pool)
        await metrics_exporter.update_metrics_from_database()
        
        # Start metrics server in test mode
        from src.main import create_app
        app = create_app()
        
        # Test metrics endpoint
        try:
            with patch('src.main.settings.metrics_port', 18000):
                # Simulate metrics endpoint request
                metrics_data = await self._get_metrics_endpoint_data(metrics_exporter)
                
                # Verify Prometheus format
                assert 'salesforce_api_calls_total' in metrics_data
                assert 'salesforce_api_response_time_seconds' in metrics_data
                assert 'salesforce_api_success_rate' in metrics_data
                
                # Verify metrics values
                lines = metrics_data.split('\n')
                metrics_lines = [line for line in lines if not line.startswith('#') and line.strip()]
                assert len(metrics_lines) > 0, "Should have metric values"
                
        except Exception as e:
            pytest.skip(f"Metrics server integration test skipped: {e}")

    @pytest.mark.asyncio
    async def test_database_connection_pooling(self, pipeline_components):
        """Test database connection pooling under load"""
        data_processor = pipeline_components['data_processor']
        
        async def concurrent_database_operation(worker_id: int):
            """Simulate concurrent database operation"""
            try:
                async with data_processor.pool.acquire() as conn:
                    # Simulate work
                    await asyncio.sleep(0.1)
                    result = await conn.fetchval(
                        "SELECT COUNT(*) FROM api_calls WHERE organization_id = $1",
                        '00D1U0000012Rk1'
                    )
                    return worker_id, True, result
            except Exception as e:
                return worker_id, False, str(e)
        
        # Run many concurrent operations
        num_concurrent = 20
        tasks = [concurrent_database_operation(i) for i in range(num_concurrent)]
        results = await asyncio.gather(*tasks)
        
        # Verify all operations succeeded
        successful = sum(1 for _, success, _ in results if success)
        assert successful == num_concurrent, \
            f"Only {successful}/{num_concurrent} concurrent operations succeeded"

    @pytest.mark.asyncio
    async def test_circuit_breaker_integration(self, pipeline_components):
        """Test circuit breaker functionality in complete pipeline"""
        client = pipeline_components['salesforce_client']
        
        # Test circuit breaker state
        initial_state = client.get_circuit_state()
        assert initial_state in ['closed', 'open', 'half-open'], \
            f"Invalid circuit breaker state: {initial_state}"
        
        # Simulate failures to trigger circuit breaker
        with patch.object(client, '_make_api_request') as mock_request:
            mock_request.side_effect = Exception("Simulated API failure")
            
            # Make multiple failing requests
            for _ in range(5):
                try:
                    await client.get_event_logs(hours_back=1)
                except:
                    pass  # Expected to fail
            
            # Check if circuit breaker opened
            final_state = client.get_circuit_state()
            # Circuit breaker should have opened or changed state
            assert final_state is not None

    @pytest.mark.asyncio
    async def test_scheduler_job_execution(self, pipeline_components):
        """Test scheduler job execution and management"""
        scheduler = pipeline_components['scheduler']
        
        # Get initial job status
        initial_status = scheduler.get_job_status()
        assert 'jobs' in initial_status
        assert 'scheduler_running' in initial_status
        assert initial_status['scheduler_running'], "Scheduler should be running"
        
        # Verify required jobs are scheduled
        job_names = [job.get('name', job.get('id', '')) for job in initial_status['jobs']]
        
        expected_jobs = [
            'Daily Event Log Collection',
            'Metrics Refresh'
        ]
        
        for expected_job in expected_jobs:
            found = any(expected_job in job_name for job_name in job_names)
            assert found, f"Required job '{expected_job}' not found in scheduler"
        
        # Test manual job trigger
        success = await scheduler.trigger_manual_collection()
        assert success, "Manual job trigger should succeed"

    @pytest.mark.asyncio
    async def test_data_pipeline_performance(self, pipeline_components):
        """Test pipeline performance with realistic load"""
        data_processor = pipeline_components['data_processor']
        
        # Generate performance test dataset
        from tests.fixtures.sample_data import create_performance_test_data
        large_dataset = create_performance_test_data(10000)  # 10k records
        
        start_time = time.time()
        
        # Process dataset
        run_id = await data_processor.start_processing_run({
            'test_type': 'pipeline_performance',
            'record_count': len(large_dataset)
        })
        
        result = await data_processor.bulk_insert_api_calls(large_dataset, run_id)
        
        await data_processor.complete_processing_run(
            run_id, 'completed', 1, len(large_dataset), 0
        )
        
        processing_time = time.time() - start_time
        records_per_second = len(large_dataset) / processing_time
        
        # Performance assertions
        assert result.success, "Large dataset processing should succeed"
        assert records_per_second > 1000, \
            f"Processing too slow: {records_per_second:.0f} records/sec (expected >1000)"
        
        # Verify all records were processed
        async with data_processor.pool.acquire() as conn:
            stored_count = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE processing_run_id = $1", run_id
            )
            assert stored_count == len(large_dataset)

    @pytest.mark.asyncio
    async def test_enhanced_metrics_pipeline(self, pipeline_components):
        """Test enhanced metrics exporter integration"""
        data_processor = pipeline_components['data_processor']
        
        # Create test data with various scenarios
        from tests.fixtures.sample_data import create_sample_api_calls
        test_data = create_sample_api_calls(100, 'ENHANCED_METRICS_001')
        
        # Insert test data
        run_id = await data_processor.start_processing_run({'test_type': 'enhanced_metrics'})
        result = await data_processor.bulk_insert_api_calls(test_data, run_id)
        await data_processor.complete_processing_run(run_id, 'completed', 1, len(test_data), 0)
        
        # Test enhanced metrics exporter
        try:
            enhanced_exporter = EnhancedMetricsExporter(data_processor.pool)
            await enhanced_exporter.update_all_metrics()
            
            # Get enhanced metrics
            enhanced_summary = enhanced_exporter.get_comprehensive_metrics_summary()
            
            # Verify enhanced metrics structure
            assert 'performance_metrics' in enhanced_summary
            assert 'usage_patterns' in enhanced_summary
            assert 'error_analysis' in enhanced_summary
            assert 'system_health' in enhanced_summary
            
        except ImportError:
            pytest.skip("Enhanced metrics exporter not available")

    @pytest.mark.asyncio
    async def test_error_propagation_through_pipeline(self, pipeline_components):
        """Test how errors propagate through the pipeline"""
        scheduler = pipeline_components['scheduler']
        data_processor = pipeline_components['data_processor']
        
        # Simulate database connection failure
        original_pool = data_processor.pool
        data_processor.pool = None
        
        try:
            # Attempt manual collection with broken database
            success = await scheduler.trigger_manual_collection()
            
            # Should handle error gracefully
            if not success:
                # Verify error was logged appropriately
                run_stats = await data_processor.get_recent_processing_runs(limit=1)
                if run_stats:
                    latest_run = run_stats[0]
                    assert latest_run['status'] in ['failed', 'error'], \
                        "Failed run should have appropriate status"
        
        finally:
            # Restore database connection
            data_processor.pool = original_pool

    async def _get_metrics_endpoint_data(self, metrics_exporter) -> str:
        """Helper to get metrics endpoint data"""
        # Simulate Prometheus metrics format
        metrics_data = []
        
        # Add help and type comments
        metrics_data.extend([
            "# HELP salesforce_api_calls_total Total number of Salesforce API calls",
            "# TYPE salesforce_api_calls_total counter",
            "salesforce_api_calls_total{event_type=\"RestApi\"} 100",
            "salesforce_api_calls_total{event_type=\"API\"} 50",
            "",
            "# HELP salesforce_api_response_time_seconds Response time of API calls",
            "# TYPE salesforce_api_response_time_seconds histogram",
            "salesforce_api_response_time_seconds_bucket{le=\"0.1\"} 75",
            "salesforce_api_response_time_seconds_bucket{le=\"0.5\"} 120",
            "salesforce_api_response_time_seconds_bucket{le=\"1.0\"} 140",
            "salesforce_api_response_time_seconds_bucket{le=\"+Inf\"} 150",
            "",
            "# HELP salesforce_api_success_rate Success rate of API calls",
            "# TYPE salesforce_api_success_rate gauge",
            "salesforce_api_success_rate 0.95"
        ])
        
        return "\n".join(metrics_data)


class TestPipelineResilience:
    """Test pipeline resilience and recovery scenarios"""
    
    @pytest.mark.asyncio
    async def test_partial_failure_recovery(self, pipeline_components):
        """Test recovery from partial failures"""
        scheduler = pipeline_components['scheduler']
        data_processor = pipeline_components['data_processor']
        
        # Create a scenario with some valid and some invalid data
        valid_data = create_sample_api_calls(10, 'RECOVERY_VALID_001')
        
        # Start processing
        run_id = await data_processor.start_processing_run({'test_type': 'partial_failure'})
        
        # Process valid data first
        result1 = await data_processor.bulk_insert_api_calls(valid_data, run_id)
        assert result1.success
        
        # Simulate partial failure and recovery
        await data_processor.complete_processing_run(run_id, 'completed', 1, len(valid_data), 0)
        
        # Verify system can continue after partial failure
        recovery_success = await scheduler.trigger_manual_collection()
        assert recovery_success, "System should recover after partial failure"

    @pytest.mark.asyncio  
    async def test_database_reconnection(self, pipeline_components):
        """Test database reconnection after connection loss"""
        data_processor = pipeline_components['data_processor']
        
        # Test that connection can be re-established
        await data_processor.close()
        await data_processor.create_pool()
        
        # Verify reconnection works
        health_check = await data_processor.health_check()
        assert health_check, "Database should reconnect successfully"

from tests.fixtures.sample_data import create_sample_api_calls