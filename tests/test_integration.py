"""
Comprehensive integration test suite for Salesforce Logs project
Tests end-to-end pipeline, complete data flow, monitoring metrics, and error recovery
"""
import pytest
import asyncio
import json
import os
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from datetime import datetime, timedelta
from typing import List, Dict, Any
import uuid
import asyncpg

from src.collector.scheduler import EventLogScheduler
from src.services.data_processor import DataProcessor, ProcessingResult
from src.services.metrics_exporter import ApiMetricsExporter
from src.collector.event_log_parser import EventLogParser
from src.models.api_call import ApiCall
from src.models.event_log import EventLogRaw
from tests.fixtures.sample_data import (
    create_sample_api_calls, 
    create_sample_restapi_csv,
    create_sample_api_csv,
    create_sample_event_log_files
)


class TestIntegration:
    """Integration tests for the complete Salesforce Logs pipeline"""

    @pytest.fixture
    def mock_settings(self):
        """Mock settings for integration testing"""
        with patch('src.collector.scheduler.settings') as mock_scheduler_settings, \
             patch('src.services.data_processor.settings') as mock_processor_settings, \
             patch('src.services.metrics_exporter.settings') as mock_metrics_settings:
            
            # Common settings
            for mock_settings in [mock_scheduler_settings, mock_processor_settings, mock_metrics_settings]:
                mock_settings.test_mode = True
                mock_settings.batch_size = 10
                mock_settings.db_user = 'test_user'
                mock_settings.db_password = 'test_password'
                mock_settings.db_host = 'localhost'
                mock_settings.db_port = 5432
                mock_settings.db_name = 'test_db'
                mock_settings.db_pool_min = 2
                mock_settings.db_pool_max = 10
                mock_settings.sf_username = 'test@example.com'
                mock_settings.sf_password = 'password'
                mock_settings.sf_token = 'token123'
                mock_settings.sf_domain = 'test'
                mock_settings.metrics_port = 8000
            
            yield mock_scheduler_settings

    @pytest.fixture
    def mock_database(self):
        """Mock database setup for integration testing"""
        mock_pool = AsyncMock(spec=asyncpg.Pool)
        
        # Mock connection context manager
        mock_conn = AsyncMock()
        mock_acquire_context = AsyncMock()
        mock_acquire_context.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_acquire_context.__aexit__ = AsyncMock(return_value=None)
        mock_pool.acquire.return_value = mock_acquire_context
        
        # Mock transaction context manager
        mock_transaction = AsyncMock()
        mock_transaction.__aenter__ = AsyncMock(return_value=None)
        mock_transaction.__aexit__ = AsyncMock(return_value=None)
        mock_conn.transaction.return_value = mock_transaction
        
        # Mock database operations
        mock_conn.execute = AsyncMock()
        mock_conn.fetch = AsyncMock(return_value=[])
        mock_conn.fetchrow = AsyncMock(return_value=None)
        mock_conn.fetchval = AsyncMock(return_value=0)
        mock_conn.copy_records_to_table = AsyncMock()
        mock_conn.prepare = AsyncMock()
        
        return mock_pool, mock_conn

    @pytest.fixture
    async def integration_scheduler(self, mock_settings, mock_database):
        """Create scheduler with all dependencies for integration testing"""
        mock_pool, mock_conn = mock_database
        
        scheduler = EventLogScheduler()
        
        # Patch the database pool creation
        with patch('src.services.data_processor.asyncpg.create_pool', return_value=mock_pool):
            await scheduler.initialize()
        
        return scheduler, mock_pool, mock_conn

    @pytest.mark.asyncio
    async def test_complete_pipeline_end_to_end(self, integration_scheduler):
        """Test complete end-to-end pipeline from Salesforce to PostgreSQL"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Setup test data
        test_event_logs = [
            EventLogRaw(
                id='test-elf-001',
                event_type='RestApi',
                log_date=datetime.utcnow() - timedelta(days=1),
                log_file='/test/path/restapi',
                file_size=5000,
                created_date=datetime.utcnow()
            ),
            EventLogRaw(
                id='test-elf-002',
                event_type='API',
                log_date=datetime.utcnow() - timedelta(days=1),
                log_file='/test/path/api',
                file_size=3000,
                created_date=datetime.utcnow()
            )
        ]
        
        # Mock CSV content for both event types
        restapi_csv = create_sample_restapi_csv().encode('utf-8')
        api_csv = create_sample_api_csv().encode('utf-8')
        
        # Mock successful processing result
        mock_processing_result = ProcessingResult(
            success=True,
            records_processed=3,
            records_failed=0,
            processing_run_id='test-run-id'
        )
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce', return_value=test_event_logs) as mock_get_logs, \
             patch.object(scheduler, '_download_event_log_content') as mock_download, \
             patch.object(scheduler, '_parse_event_log_content') as mock_parse:
            
            # Configure download responses
            mock_download.side_effect = [restapi_csv, api_csv]
            
            # Configure parsing responses
            mock_parse.side_effect = [
                create_sample_api_calls(count=2, event_log_id='test-elf-001'),
                create_sample_api_calls(count=1, event_log_id='test-elf-002')
            ]
            
            # Mock bulk insert results
            scheduler.data_processor.bulk_insert_api_calls.return_value = mock_processing_result
            
            # Execute the pipeline
            await scheduler.daily_collection_job()
            
            # Verify the complete pipeline execution
            mock_get_logs.assert_called_once()
            assert mock_download.call_count == 2
            assert mock_parse.call_count == 2
            
            # Verify database operations
            scheduler.data_processor.start_processing_run.assert_called_once()
            assert scheduler.data_processor.store_event_log_record.call_count == 2
            assert scheduler.data_processor.bulk_insert_api_calls.call_count == 2
            scheduler.data_processor.complete_processing_run.assert_called_once()
            
            # Verify metrics recording
            assert scheduler.metrics_exporter.record_api_call_real_time.call_count == 3

    @pytest.mark.asyncio
    async def test_pipeline_with_mixed_success_failure(self, integration_scheduler):
        """Test pipeline behavior with mixed success and failure scenarios"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        test_event_logs = [
            EventLogRaw(
                id='test-elf-success',
                event_type='RestApi',
                log_date=datetime.utcnow() - timedelta(days=1),
                log_file='/test/path/success',
                file_size=5000,
                created_date=datetime.utcnow()
            ),
            EventLogRaw(
                id='test-elf-download-fail',
                event_type='API',
                log_date=datetime.utcnow() - timedelta(days=1),
                log_file='/test/path/download_fail',
                file_size=3000,
                created_date=datetime.utcnow()
            ),
            EventLogRaw(
                id='test-elf-parse-fail',
                event_type='RestApi',
                log_date=datetime.utcnow() - timedelta(days=1),
                log_file='/test/path/parse_fail',
                file_size=2000,
                created_date=datetime.utcnow()
            )
        ]
        
        mock_processing_result = ProcessingResult(
            success=True,
            records_processed=2,
            records_failed=0,
            processing_run_id='test-run-id'
        )
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce', return_value=test_event_logs), \
             patch.object(scheduler, '_download_event_log_content') as mock_download, \
             patch.object(scheduler, '_parse_event_log_content') as mock_parse:
            
            # Configure mixed responses
            mock_download.side_effect = [
                create_sample_restapi_csv().encode('utf-8'),  # Success
                None,  # Download failure
                create_sample_restapi_csv().encode('utf-8')   # Success download
            ]
            
            mock_parse.side_effect = [
                create_sample_api_calls(count=2),  # Success
                []  # Parse failure (empty result)
            ]
            
            scheduler.data_processor.bulk_insert_api_calls.return_value = mock_processing_result
            
            await scheduler.daily_collection_job()
            
            # Verify partial processing
            assert mock_download.call_count == 3
            assert mock_parse.call_count == 2  # Only successful downloads get parsed
            
            # Verify error handling - should have status updates for failed logs
            update_calls = scheduler.data_processor.update_event_log_status.call_args_list
            assert len(update_calls) >= 2  # At least 2 failed logs
            
            # Verify completion with errors
            complete_call = scheduler.data_processor.complete_processing_run.call_args
            assert complete_call[0][1] == 'completed_with_errors'  # status
            assert complete_call[0][4] > 0  # errors_count > 0

    @pytest.mark.asyncio
    async def test_data_flow_salesforce_to_postgresql(self, integration_scheduler):
        """Test complete data flow from Salesforce query to PostgreSQL storage"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Mock Salesforce query result
        sf_response = {
            'records': [
                {
                    'Id': 'ATK000000001PZaeOAG',
                    'EventType': 'RestApi',
                    'LogDate': '2025-08-13T10:00:00.000Z',
                    'LogFile': '/services/data/v60.0/sobjects/EventLogFile/ATK000000001PZaeOAG/LogFile',
                    'LogFileLength': 5000,
                    'CreatedDate': '2025-08-13T11:00:00.000Z'
                }
            ]
        }
        
        # Mock Salesforce client in production mode
        scheduler.sf_client = Mock()
        scheduler.sf_client.query.return_value = sf_response
        scheduler.sf_client.sf_instance = 'test.salesforce.com'
        scheduler.sf_client.session_id = 'test-session-id'
        
        # Mock HTTP download
        with patch('src.collector.scheduler.requests.get') as mock_requests:
            mock_response = Mock()
            mock_response.status_code = 200
            mock_response.content = create_sample_restapi_csv().encode('utf-8')
            mock_requests.return_value = mock_response
            
            # Mock database COPY operation
            mock_conn.fetchval.return_value = 3  # 3 records inserted
            
            # Execute pipeline with production-like settings
            scheduler.settings.test_mode = False
            await scheduler.daily_collection_job()
            
            # Verify Salesforce query
            scheduler.sf_client.query.assert_called_once()
            query_call = scheduler.sf_client.query.call_args[0][0]
            assert 'EventLogFile' in query_call
            assert 'LogDate >=' in query_call
            
            # Verify HTTP download
            mock_requests.assert_called_once()
            download_url = mock_requests.call_args[0][0]
            assert 'test.salesforce.com' in download_url
            
            # Verify database storage
            mock_conn.copy_records_to_table.assert_called()
            copy_call = mock_conn.copy_records_to_table.call_args
            assert copy_call[1]['table'] == 'api_calls_temp'
            assert len(copy_call[1]['records']) > 0

    @pytest.mark.asyncio
    async def test_monitoring_metrics_generation(self, integration_scheduler):
        """Test monitoring metrics generation throughout the pipeline"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        test_event_logs = [
            EventLogRaw(
                id='test-elf-metrics',
                event_type='RestApi',
                log_date=datetime.utcnow() - timedelta(days=1),
                log_file='/test/metrics',
                file_size=2000,
                created_date=datetime.utcnow()
            )
        ]
        
        api_calls = create_sample_api_calls(count=5)
        mock_processing_result = ProcessingResult(
            success=True,
            records_processed=5,
            records_failed=0,
            processing_run_id='test-run-id',
            duration_seconds=1.5
        )
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce', return_value=test_event_logs), \
             patch.object(scheduler, '_download_event_log_content', return_value=create_sample_restapi_csv().encode('utf-8')), \
             patch.object(scheduler, '_parse_event_log_content', return_value=api_calls):
            
            scheduler.data_processor.bulk_insert_api_calls.return_value = mock_processing_result
            
            await scheduler.daily_collection_job()
            
            # Verify real-time metrics recording for each API call
            assert scheduler.metrics_exporter.record_api_call_real_time.call_count == 5
            
            # Verify metrics calls with actual API call objects
            metrics_calls = scheduler.metrics_exporter.record_api_call_real_time.call_args_list
            for call in metrics_calls:
                api_call = call[0][0]
                assert isinstance(api_call, ApiCall)
                assert hasattr(api_call, 'request_id')
                assert hasattr(api_call, 'timestamp')

    @pytest.mark.asyncio
    async def test_metrics_refresh_jobs(self, integration_scheduler):
        """Test metrics refresh job execution"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Test metrics refresh job
        await scheduler.metrics_refresh_job()
        scheduler.metrics_exporter.update_metrics_from_database.assert_called_once()
        
        # Test materialized view refresh job
        await scheduler.materialized_view_refresh_job()
        scheduler.data_processor.refresh_metrics_view.assert_called_once()
        
        # Verify database function call
        mock_conn.execute.assert_called()
        execute_calls = [call[0][0] for call in mock_conn.execute.call_args_list]
        assert any('refresh_api_metrics_hourly()' in call for call in execute_calls)

    @pytest.mark.asyncio
    async def test_error_recovery_scenarios(self, integration_scheduler):
        """Test various error recovery scenarios"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Scenario 1: Database connection failure during processing
        mock_conn.execute.side_effect = [
            None,  # start_processing_run succeeds
            Exception("Connection lost"),  # store_event_log_record fails
        ]
        
        test_event_logs = [
            EventLogRaw(
                id='test-elf-error',
                event_type='RestApi',
                log_date=datetime.utcnow() - timedelta(days=1),
                log_file='/test/error',
                file_size=1000,
                created_date=datetime.utcnow()
            )
        ]
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce', return_value=test_event_logs):
            await scheduler.daily_collection_job()
            
            # Should complete processing run with failure status
            complete_call = scheduler.data_processor.complete_processing_run.call_args
            assert complete_call[0][1] == 'failed'  # status
            assert complete_call[0][4] == 1  # errors_count
            assert complete_call[0][5] is not None  # error_details

    @pytest.mark.asyncio
    async def test_concurrent_job_execution(self, integration_scheduler):
        """Test behavior with concurrent job execution"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Start the scheduler to enable job execution
        await scheduler.start()
        
        try:
            # Trigger multiple jobs concurrently
            tasks = [
                scheduler.metrics_refresh_job(),
                scheduler.materialized_view_refresh_job(),
                scheduler.cleanup_job()
            ]
            
            await asyncio.gather(*tasks, return_exceptions=True)
            
            # Verify all jobs executed
            scheduler.metrics_exporter.update_metrics_from_database.assert_called()
            scheduler.data_processor.refresh_metrics_view.assert_called()
            scheduler.data_processor.cleanup_old_data.assert_called()
            
        finally:
            await scheduler.stop()

    @pytest.mark.asyncio
    async def test_large_dataset_processing(self, integration_scheduler):
        """Test pipeline behavior with large datasets"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Create large event log
        large_event_log = EventLogRaw(
            id='test-elf-large',
            event_type='RestApi',
            log_date=datetime.utcnow() - timedelta(days=1),
            log_file='/test/large',
            file_size=100000,  # Large file
            created_date=datetime.utcnow()
        )
        
        # Create large dataset of API calls
        large_api_calls = create_sample_api_calls(count=1000)  # Large dataset
        
        # Configure small batch size to test batching
        scheduler.data_processor.batch_size = 50
        
        mock_processing_result = ProcessingResult(
            success=True,
            records_processed=1000,
            records_failed=0,
            processing_run_id='test-run-id',
            duration_seconds=5.2
        )
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce', return_value=[large_event_log]), \
             patch.object(scheduler, '_download_event_log_content', return_value=create_sample_restapi_csv().encode('utf-8')), \
             patch.object(scheduler, '_parse_event_log_content', return_value=large_api_calls):
            
            scheduler.data_processor.bulk_insert_api_calls.return_value = mock_processing_result
            
            start_time = datetime.utcnow()
            await scheduler.daily_collection_job()
            end_time = datetime.utcnow()
            
            processing_time = (end_time - start_time).total_seconds()
            
            # Verify processing completed
            scheduler.data_processor.bulk_insert_api_calls.assert_called_once()
            
            # Verify metrics recording for all records
            assert scheduler.metrics_exporter.record_api_call_real_time.call_count == 1000
            
            # Performance assertion (with mocking, should be fast)
            assert processing_time < 10.0

    @pytest.mark.asyncio
    async def test_scheduler_lifecycle_management(self, integration_scheduler):
        """Test complete scheduler lifecycle management"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Test scheduler status before starting
        initial_status = scheduler.get_job_status()
        assert initial_status['scheduler_running'] is False
        assert len(initial_status['jobs']) > 0  # Jobs should be scheduled
        
        # Start scheduler
        await scheduler.start()
        
        # Test status after starting
        running_status = scheduler.get_job_status()
        assert running_status['scheduler_running'] is True
        
        # Test manual job trigger
        result = await scheduler.trigger_manual_collection()
        assert result is True
        
        # Stop scheduler
        await scheduler.stop()
        
        # Test status after stopping
        final_status = scheduler.get_job_status()
        assert final_status['scheduler_running'] is False

    @pytest.mark.asyncio
    async def test_data_consistency_validation(self, integration_scheduler):
        """Test data consistency throughout the pipeline"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Create test data with known characteristics
        test_event_log = EventLogRaw(
            id='consistency-test-elf',
            event_type='RestApi',
            log_date=datetime.utcnow() - timedelta(days=1),
            log_file='/test/consistency',
            file_size=2000,
            created_date=datetime.utcnow()
        )
        
        # Create API calls with specific attributes
        test_api_calls = []
        for i in range(3):
            api_call = ApiCall(
                request_id=f'CONSISTENCY_TEST_{i:03d}',
                event_log_id='consistency-test-elf',
                event_type='RestApi',
                timestamp=datetime.utcnow() - timedelta(hours=1),
                organization_id='00D1U0000012Rk1',
                user_id=f'0051U000004{i:04d}',
                uri=f'/services/data/v60.0/sobjects/Account/{i}',
                method='GET',
                status_code=200,
                request_status='S',
                run_time=100 + i * 10
            )
            test_api_calls.append(api_call)
        
        mock_processing_result = ProcessingResult(
            success=True,
            records_processed=3,
            records_failed=0,
            processing_run_id='consistency-test-run'
        )
        
        with patch.object(scheduler, '_get_event_logs_from_salesforce', return_value=[test_event_log]), \
             patch.object(scheduler, '_download_event_log_content', return_value=create_sample_restapi_csv().encode('utf-8')), \
             patch.object(scheduler, '_parse_event_log_content', return_value=test_api_calls):
            
            scheduler.data_processor.bulk_insert_api_calls.return_value = mock_processing_result
            
            await scheduler.daily_collection_job()
            
            # Verify data consistency in bulk insert call
            bulk_insert_call = scheduler.data_processor.bulk_insert_api_calls.call_args
            inserted_api_calls = bulk_insert_call[0][0]  # First argument is api_calls list
            processing_run_id = bulk_insert_call[0][1]   # Second argument is processing_run_id
            
            # Verify all API calls have consistent event_log_id
            assert all(call.event_log_id == 'consistency-test-elf' for call in inserted_api_calls)
            
            # Verify processing run ID is consistent
            assert processing_run_id == 'test-run-id'
            
            # Verify metrics recording maintains data integrity
            metrics_calls = scheduler.metrics_exporter.record_api_call_real_time.call_args_list
            for call in metrics_calls:
                api_call = call[0][0]
                assert api_call.event_log_id == 'consistency-test-elf'

    @pytest.mark.asyncio
    async def test_cleanup_and_maintenance_jobs(self, integration_scheduler):
        """Test cleanup and maintenance job execution"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Mock cleanup results
        mock_conn.fetchval.side_effect = [100, 10]  # 100 API calls, 10 processing runs deleted
        
        await scheduler.cleanup_job()
        
        # Verify cleanup was called with default retention period
        scheduler.data_processor.cleanup_old_data.assert_called_once_with(days_to_keep=90)
        
        # Verify database cleanup operations
        assert mock_conn.fetchval.call_count == 2
        
        # Verify cleanup SQL contains appropriate date filtering
        fetchval_calls = mock_conn.fetchval.call_args_list
        api_cleanup_call = fetchval_calls[0][0][0]
        runs_cleanup_call = fetchval_calls[1][0][0]
        
        assert 'DELETE FROM api_calls' in api_cleanup_call
        assert 'DELETE FROM processing_runs' in runs_cleanup_call
        assert 'timestamp <' in api_cleanup_call
        assert 'started_at <' in runs_cleanup_call

    @pytest.mark.asyncio
    async def test_graceful_shutdown_during_processing(self, integration_scheduler):
        """Test graceful shutdown while processing is ongoing"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Start the scheduler
        await scheduler.start()
        assert scheduler.is_running is True
        
        # Simulate ongoing processing
        scheduler.current_run_id = 'active-run-id'
        
        # Stop the scheduler
        await scheduler.stop()
        
        # Verify graceful shutdown
        assert scheduler.is_running is False
        scheduler.data_processor.close.assert_called_once()
        
        # Verify connection pool cleanup
        mock_pool.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_prometheus_metrics_integration(self, integration_scheduler):
        """Test Prometheus metrics integration throughout pipeline"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Mock metrics database query results
        mock_metrics_data = {
            'total_api_calls_24h': 1000,
            'successful_calls_24h': 950,
            'failed_calls_24h': 50,
            'avg_response_time_ms': 125.5,
            'unique_users_24h': 25,
            'unique_endpoints_24h': 15
        }
        
        mock_conn.fetchrow.return_value = Mock(**mock_metrics_data)
        
        # Execute metrics refresh
        await scheduler.metrics_refresh_job()
        
        # Verify metrics exporter was called
        scheduler.metrics_exporter.update_metrics_from_database.assert_called_once()
        
        # Test API call stats retrieval (used by metrics exporter)
        stats = await scheduler.data_processor.get_api_call_stats(hours_back=24)
        
        # With our mock, this should return the mocked data
        mock_conn.fetchrow.assert_called()

    @pytest.mark.asyncio
    async def test_circuit_breaker_integration(self, integration_scheduler):
        """Test circuit breaker behavior in integration scenarios"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Simulate repeated failures to trigger circuit breaker
        with patch.object(scheduler, '_download_event_log_content') as mock_download:
            mock_download.side_effect = Exception("Connection timeout")
            
            test_event_logs = [
                EventLogRaw(
                    id='test-circuit-breaker',
                    event_type='RestApi',
                    log_date=datetime.utcnow() - timedelta(days=1),
                    log_file='/test/circuit',
                    file_size=1000,
                    created_date=datetime.utcnow()
                )
            ]
            
            with patch.object(scheduler, '_get_event_logs_from_salesforce', return_value=test_event_logs):
                await scheduler.daily_collection_job()
                
                # Should handle the failure gracefully
                scheduler.data_processor.update_event_log_status.assert_called_with(
                    'test-circuit-breaker', 'failed', 0, 1
                )

    @pytest.mark.asyncio
    async def test_event_log_parsing_accuracy(self, integration_scheduler):
        """Test accuracy of event log parsing in integration context"""
        scheduler, mock_pool, mock_conn = integration_scheduler
        
        # Use real CSV structure for parsing test
        real_csv_content = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,METHOD,MEDIA_TYPE,STATUS_CODE,USER_AGENT,ROWS_PROCESSED,NUMBER_FIELDS,DB_BLOCKS,DB_CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CONNECTED_APP_ID,CLIENT_NAME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
RestApi,20250813123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,129,36,/services/data/v60.0/query,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,75600947,GET,application/json;charset=UTF-8,200,TestAgent/1.0,1.0,1.0,14.0,0.0,0,178,Account,8881U0000023RdM,TestClient,,,2025-08-13T12:32:15.544Z,0051U0000042tPbQAI,192.168.1.100,"""
        
        # Test with real parser (not mocked)
        parser = EventLogParser()
        parsed_calls = parser.parse_csv_content(
            real_csv_content.encode('utf-8'),
            'real-parse-test-elf',
            'RestApi'
        )
        
        assert len(parsed_calls) == 1
        api_call = parsed_calls[0]
        
        # Verify parsing accuracy
        assert api_call.request_id == '54g3xYl1FXCgCBl7DXpdgF'
        assert api_call.event_log_id == 'real-parse-test-elf'
        assert api_call.event_type == 'RestApi'
        assert api_call.organization_id == '00D1U0000012Rk1'
        assert api_call.user_id == '0051U0000042tPb'
        assert api_call.run_time == 129
        assert api_call.cpu_time == 36
        assert api_call.method == 'GET'
        assert api_call.status_code == 200
        assert api_call.request_status == 'S'
        assert api_call.entity_name == 'Account'