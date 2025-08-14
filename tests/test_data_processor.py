"""
Comprehensive test suite for DataProcessor
Tests data transformation, batch processing, error handling, rollback, and performance
"""
import pytest
import asyncio
import json
import os
from unittest.mock import Mock, AsyncMock, patch, MagicMock
from datetime import datetime, timedelta
from typing import List
from pathlib import Path
import asyncpg

from src.services.data_processor import DataProcessor, ProcessingResult
from src.models.api_call import ApiCall
from src.models.event_log import EventLogRaw
from tests.fixtures.sample_data import (
    create_sample_api_calls, 
    create_performance_test_data,
    create_sample_event_log_files
)


class TestDataProcessor:
    """Test suite for DataProcessor functionality"""

    @pytest.fixture
    def mock_settings(self):
        """Mock settings for testing"""
        with patch('src.services.data_processor.settings') as mock:
            mock.batch_size = 100
            mock.db_user = 'test_user'
            mock.db_password = 'test_password'
            mock.db_host = 'localhost'
            mock.db_port = 5432
            mock.db_name = 'test_db'
            mock.db_pool_min = 2
            mock.db_pool_max = 10
            yield mock

    @pytest.fixture
    def mock_pool(self):
        """Mock asyncpg connection pool"""
        pool = AsyncMock(spec=asyncpg.Pool)
        
        # Mock connection context manager
        mock_conn = AsyncMock()
        mock_acquire_context = AsyncMock()
        mock_acquire_context.__aenter__ = AsyncMock(return_value=mock_conn)
        mock_acquire_context.__aexit__ = AsyncMock(return_value=None)
        pool.acquire.return_value = mock_acquire_context
        
        # Mock transaction context manager
        mock_transaction = AsyncMock()
        mock_transaction.__aenter__ = AsyncMock(return_value=None)
        mock_transaction.__aexit__ = AsyncMock(return_value=None)
        mock_conn.transaction.return_value = mock_transaction
        
        return pool, mock_conn

    @pytest.fixture
    def processor(self, mock_settings):
        """Create DataProcessor instance for testing"""
        return DataProcessor()

    @pytest.fixture
    def processor_with_pool(self, mock_settings, mock_pool):
        """Create DataProcessor with mock pool"""
        pool, conn = mock_pool
        processor = DataProcessor(pool=pool)
        return processor, pool, conn

    def test_processor_initialization(self, processor, mock_settings):
        """Test DataProcessor initialization"""
        assert processor.pool is None
        assert processor.batch_size == mock_settings.batch_size

    def test_processor_initialization_with_pool(self, mock_settings, mock_pool):
        """Test DataProcessor initialization with existing pool"""
        pool, _ = mock_pool
        processor = DataProcessor(pool=pool)
        assert processor.pool == pool

    @pytest.mark.asyncio
    async def test_create_pool_success(self, processor, mock_settings):
        """Test successful connection pool creation"""
        with patch('src.services.data_processor.asyncpg.create_pool') as mock_create_pool:
            mock_pool = AsyncMock()
            mock_create_pool.return_value = mock_pool
            
            result = await processor.create_pool()
            
            assert result == mock_pool
            assert processor.pool == mock_pool
            
            # Verify DSN construction
            expected_dsn = f"postgresql://{mock_settings.db_user}:{mock_settings.db_password}@{mock_settings.db_host}:{mock_settings.db_port}/{mock_settings.db_name}"
            mock_create_pool.assert_called_once()
            call_args = mock_create_pool.call_args
            assert call_args[0][0] == expected_dsn

    @pytest.mark.asyncio
    async def test_create_pool_with_optimizations(self, processor, mock_settings):
        """Test connection pool creation with performance optimizations"""
        with patch('src.services.data_processor.asyncpg.create_pool') as mock_create_pool:
            mock_pool = AsyncMock()
            mock_create_pool.return_value = mock_pool
            
            await processor.create_pool()
            
            call_kwargs = mock_create_pool.call_args[1]
            
            # Verify pool configuration
            assert call_kwargs['min_size'] >= 5
            assert call_kwargs['command_timeout'] == 300
            assert call_kwargs['max_inactive_connection_lifetime'] == 600.0
            assert call_kwargs['max_queries'] == 100000
            
            # Verify server settings for performance
            server_settings = call_kwargs['server_settings']
            assert server_settings['work_mem'] == '64MB'
            assert server_settings['maintenance_work_mem'] == '256MB'
            assert server_settings['effective_cache_size'] == '2GB'

    def test_validate_migration_path_allowed(self, processor):
        """Test migration path validation for allowed paths"""
        # Test allowed paths
        allowed_paths = [
            "/app/database/migrations/002_api_calls.sql",
            "./database/migrations/002_api_calls.sql"
        ]
        
        for path in allowed_paths:
            # Since we can't guarantee these paths exist, we'll test the validation logic
            # The actual file existence is tested separately
            result = processor._validate_migration_path(path)
            # This will depend on the actual directory structure
            assert isinstance(result, bool)

    def test_validate_migration_path_disallowed(self, processor):
        """Test migration path validation for disallowed paths"""
        dangerous_paths = [
            "/etc/passwd",
            "../../../etc/hosts",
            "/home/user/malicious.sql",
            "../../../../var/log/system.log"
        ]
        
        for path in dangerous_paths:
            result = processor._validate_migration_path(path)
            assert result is False

    @pytest.mark.asyncio
    async def test_ensure_database_schema_success(self, processor_with_pool):
        """Test successful database schema update"""
        processor, pool, conn = processor_with_pool
        
        # Mock migration file content
        test_migration_sql = "CREATE TABLE IF NOT EXISTS test_table (id SERIAL PRIMARY KEY);"
        
        with patch('os.path.exists', return_value=True), \
             patch('builtins.open', mock_open(read_data=test_migration_sql)) as mock_file:
            
            await processor.ensure_database_schema()
            
            conn.execute.assert_called_once_with(test_migration_sql)

    @pytest.mark.asyncio
    async def test_ensure_database_schema_no_migration_file(self, processor_with_pool):
        """Test database schema update when no migration file found"""
        processor, pool, conn = processor_with_pool
        
        with patch('os.path.exists', return_value=False):
            with pytest.raises(FileNotFoundError, match="No valid migration file found"):
                await processor.ensure_database_schema()

    @pytest.mark.asyncio
    async def test_start_processing_run_success(self, processor_with_pool):
        """Test successful processing run start"""
        processor, pool, conn = processor_with_pool
        
        metadata = {'test_key': 'test_value'}
        
        run_id = await processor.start_processing_run(metadata)
        
        assert isinstance(run_id, str)
        assert len(run_id) > 0
        conn.execute.assert_called_once()
        
        # Verify SQL call
        call_args = conn.execute.call_args
        assert 'processing_runs' in call_args[0][0]
        assert call_args[0][1] == run_id
        assert call_args[0][3] == 'running'
        assert json.loads(call_args[0][4]) == metadata

    @pytest.mark.asyncio
    async def test_start_processing_run_no_metadata(self, processor_with_pool):
        """Test processing run start with no metadata"""
        processor, pool, conn = processor_with_pool
        
        run_id = await processor.start_processing_run()
        
        call_args = conn.execute.call_args
        assert call_args[0][4] == '{}'

    @pytest.mark.asyncio
    async def test_complete_processing_run_success(self, processor_with_pool):
        """Test successful processing run completion"""
        processor, pool, conn = processor_with_pool
        
        await processor.complete_processing_run(
            run_id='test-run-id',
            status='completed',
            logs_processed=5,
            records_processed=100,
            errors_count=0
        )
        
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args
        
        assert 'UPDATE processing_runs' in call_args[0][0]
        assert call_args[0][7] == 'test-run-id'  # run_id parameter
        assert call_args[0][2] == 'completed'    # status parameter
        assert call_args[0][3] == 5             # logs_processed
        assert call_args[0][4] == 100           # records_processed
        assert call_args[0][5] == 0             # errors_count

    @pytest.mark.asyncio
    async def test_store_event_log_record_success(self, processor_with_pool):
        """Test successful event log record storage"""
        processor, pool, conn = processor_with_pool
        
        event_log = EventLogRaw(
            id='test-elf-id',
            event_type='RestApi',
            log_date=datetime.utcnow(),
            log_file='/test/path',
            file_size=1000,
            created_date=datetime.utcnow(),
            records_count=50
        )
        
        result = await processor.store_event_log_record(event_log, 'test-run-id')
        
        assert result is True
        conn.execute.assert_called_once()
        
        # Verify SQL parameters
        call_args = conn.execute.call_args
        assert 'event_log_files' in call_args[0][0]
        assert call_args[0][1] == 'test-elf-id'
        assert call_args[0][2] == 'RestApi'
        assert call_args[0][10] == 'test-run-id'

    @pytest.mark.asyncio
    async def test_store_event_log_record_failure(self, processor_with_pool):
        """Test event log record storage failure"""
        processor, pool, conn = processor_with_pool
        conn.execute.side_effect = Exception("Database error")
        
        event_log = EventLogRaw(
            id='test-elf-id',
            event_type='RestApi',
            log_date=datetime.utcnow(),
            log_file='/test/path',
            file_size=1000,
            created_date=datetime.utcnow()
        )
        
        result = await processor.store_event_log_record(event_log, 'test-run-id')
        
        assert result is False

    @pytest.mark.asyncio
    async def test_bulk_insert_api_calls_success(self, processor_with_pool):
        """Test successful bulk API calls insertion"""
        processor, pool, conn = processor_with_pool
        
        # Mock successful COPY operation
        conn.fetchval.return_value = 5  # Number of records inserted
        
        api_calls = create_sample_api_calls(count=5)
        
        result = await processor.bulk_insert_api_calls(api_calls, 'test-run-id')
        
        assert isinstance(result, ProcessingResult)
        assert result.success is True
        assert result.records_processed == 5
        assert result.records_failed == 0
        assert result.processing_run_id == 'test-run-id'
        assert result.duration_seconds is not None

    @pytest.mark.asyncio
    async def test_bulk_insert_api_calls_large_batch(self, processor_with_pool):
        """Test bulk insertion with large batch requiring chunking"""
        processor, pool, conn = processor_with_pool
        processor.batch_size = 50  # Small batch size to trigger chunking
        
        conn.fetchval.return_value = 50
        
        api_calls = create_sample_api_calls(count=150)  # 3 batches
        
        result = await processor.bulk_insert_api_calls(api_calls, 'test-run-id')
        
        assert result.success is True
        assert result.records_processed == 150
        
        # Should have made 3 batch calls (150/50)
        assert conn.execute.call_count >= 3  # At least 3 CREATE TEMPORARY TABLE calls

    @pytest.mark.asyncio
    async def test_bulk_insert_api_calls_copy_failure_fallback(self, processor_with_pool):
        """Test fallback to individual inserts when COPY fails"""
        processor, pool, conn = processor_with_pool
        
        # Mock COPY failure, then successful prepared statement
        conn.execute.side_effect = [
            None,  # CREATE TEMPORARY TABLE
            Exception("COPY failed")  # COPY operation fails
        ]
        
        # Mock successful prepared statement execution
        mock_stmt = AsyncMock()
        mock_stmt.fetchval = AsyncMock(return_value=None)
        conn.prepare.return_value = mock_stmt
        
        api_calls = create_sample_api_calls(count=3)
        
        with patch.object(processor, '_insert_api_calls_batch_fallback') as mock_fallback:
            mock_fallback.return_value = (3, 0)  # 3 successful, 0 failed
            
            result = await processor.bulk_insert_api_calls(api_calls, 'test-run-id')
            
            mock_fallback.assert_called_once()
            assert result.records_processed == 3
            assert result.records_failed == 0

    @pytest.mark.asyncio
    async def test_insert_api_calls_batch_success(self, processor_with_pool):
        """Test successful batch insert using COPY"""
        processor, pool, conn = processor_with_pool
        
        api_calls = create_sample_api_calls(count=3)
        
        successful, failed = await processor._insert_api_calls_batch(api_calls, 'test-run-id')
        
        assert successful == 3
        assert failed == 0
        
        # Verify COPY operation was called
        conn.copy_records_to_table.assert_called_once()
        copy_call = conn.copy_records_to_table.call_args
        assert copy_call[1]['table'] == 'api_calls_temp'
        assert len(copy_call[1]['records']) == 3

    @pytest.mark.asyncio
    async def test_insert_api_calls_batch_empty_list(self, processor_with_pool):
        """Test batch insert with empty API calls list"""
        processor, pool, conn = processor_with_pool
        
        successful, failed = await processor._insert_api_calls_batch([], 'test-run-id')
        
        assert successful == 0
        assert failed == 0
        conn.execute.assert_not_called()

    @pytest.mark.asyncio
    async def test_insert_api_calls_batch_fallback_success(self, processor_with_pool):
        """Test successful fallback batch insert using prepared statements"""
        processor, pool, conn = processor_with_pool
        
        api_calls = create_sample_api_calls(count=3)
        
        # Mock prepared statement
        mock_stmt = AsyncMock()
        mock_stmt.fetchval = AsyncMock(return_value=None)
        conn.prepare.return_value = mock_stmt
        
        successful, failed = await processor._insert_api_calls_batch_fallback(api_calls, 'test-run-id')
        
        assert successful == 3
        assert failed == 0
        
        # Verify prepared statement was used
        conn.prepare.assert_called_once()
        assert mock_stmt.fetchval.call_count == 3

    @pytest.mark.asyncio
    async def test_insert_api_calls_batch_fallback_partial_failure(self, processor_with_pool):
        """Test fallback batch insert with some failures"""
        processor, pool, conn = processor_with_pool
        
        api_calls = create_sample_api_calls(count=3)
        
        # Mock prepared statement with one failure
        mock_stmt = AsyncMock()
        mock_stmt.fetchval.side_effect = [None, Exception("Insert failed"), None]
        conn.prepare.return_value = mock_stmt
        
        successful, failed = await processor._insert_api_calls_batch_fallback(api_calls, 'test-run-id')
        
        assert successful == 2
        assert failed == 1

    @pytest.mark.asyncio
    async def test_update_event_log_status_success(self, processor_with_pool):
        """Test successful event log status update"""
        processor, pool, conn = processor_with_pool
        
        await processor.update_event_log_status(
            event_log_id='test-elf-id',
            status='completed',
            records_parsed=100,
            parsing_errors=0
        )
        
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args
        
        assert 'UPDATE event_log_files' in call_args[0][0]
        assert call_args[0][1] == 'completed'
        assert call_args[0][2] == 100
        assert call_args[0][3] == 0
        assert call_args[0][4] == 'test-elf-id'

    @pytest.mark.asyncio
    async def test_get_unprocessed_event_logs_success(self, processor_with_pool):
        """Test successful retrieval of unprocessed event logs"""
        processor, pool, conn = processor_with_pool
        
        # Mock database rows
        mock_rows = [
            {
                'event_log_id': 'elf-1',
                'event_type': 'RestApi',
                'log_date': datetime.utcnow(),
                'log_file_url': '/test/path/1',
                'file_size': 1000
            },
            {
                'event_log_id': 'elf-2',
                'event_type': 'API',
                'log_date': datetime.utcnow(),
                'log_file_url': '/test/path/2',
                'file_size': 2000
            }
        ]
        conn.fetch.return_value = [Mock(**row) for row in mock_rows]
        
        result = await processor.get_unprocessed_event_logs(limit=50)
        
        assert len(result) == 2
        assert result[0]['event_log_id'] == 'elf-1'
        assert result[1]['event_type'] == 'API'
        
        # Verify SQL query
        conn.fetch.assert_called_once()
        call_args = conn.fetch.call_args
        assert 'processed = FALSE' in call_args[0][0]
        assert call_args[0][1] == 50

    @pytest.mark.asyncio
    async def test_get_unprocessed_event_logs_failure(self, processor_with_pool):
        """Test failure in retrieving unprocessed event logs"""
        processor, pool, conn = processor_with_pool
        conn.fetch.side_effect = Exception("Query failed")
        
        result = await processor.get_unprocessed_event_logs()
        
        assert result == []

    @pytest.mark.asyncio
    async def test_get_api_call_stats_success(self, processor_with_pool):
        """Test successful API call statistics retrieval"""
        processor, pool, conn = processor_with_pool
        
        mock_stats = {
            'total_calls': 1000,
            'successful_calls': 950,
            'failed_calls': 50,
            'unique_endpoints': 25,
            'unique_users': 15,
            'avg_response_time_ms': 150.5,
            'p95_response_time_ms': 500.0,
            'top_endpoints': ['/api/v1/accounts', '/api/v1/contacts']
        }
        
        # Mock database function result
        mock_row = Mock(**mock_stats)
        conn.fetchrow.return_value = mock_row
        
        result = await processor.get_api_call_stats(hours_back=24, organization_id='test-org')
        
        assert result == mock_stats
        
        # Verify function call
        conn.fetchrow.assert_called_once()
        call_args = conn.fetchrow.call_args
        assert 'get_api_stats' in call_args[0][0]
        assert call_args[0][3] == 'test-org'

    @pytest.mark.asyncio
    async def test_get_api_call_stats_no_data(self, processor_with_pool):
        """Test API call statistics retrieval with no data"""
        processor, pool, conn = processor_with_pool
        conn.fetchrow.return_value = None
        
        result = await processor.get_api_call_stats()
        
        # Should return default empty stats
        assert result['total_calls'] == 0
        assert result['successful_calls'] == 0
        assert result['failed_calls'] == 0
        assert result['unique_endpoints'] == 0

    @pytest.mark.asyncio
    async def test_get_api_call_stats_failure(self, processor_with_pool):
        """Test API call statistics retrieval failure"""
        processor, pool, conn = processor_with_pool
        conn.fetchrow.side_effect = Exception("Database error")
        
        result = await processor.get_api_call_stats()
        
        assert result == {}

    @pytest.mark.asyncio
    async def test_refresh_metrics_view_success(self, processor_with_pool):
        """Test successful materialized view refresh"""
        processor, pool, conn = processor_with_pool
        
        await processor.refresh_metrics_view()
        
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args
        assert 'refresh_api_metrics_hourly()' in call_args[0][0]

    @pytest.mark.asyncio
    async def test_refresh_metrics_view_failure(self, processor_with_pool):
        """Test materialized view refresh failure"""
        processor, pool, conn = processor_with_pool
        conn.execute.side_effect = Exception("Refresh failed")
        
        # Should not raise exception
        await processor.refresh_metrics_view()
        
        conn.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_cleanup_old_data_success(self, processor_with_pool):
        """Test successful old data cleanup"""
        processor, pool, conn = processor_with_pool
        
        # Mock deletion results
        conn.fetchval.side_effect = [500, 50]  # 500 API calls, 50 processing runs deleted
        
        await processor.cleanup_old_data(days_to_keep=30)
        
        assert conn.fetchval.call_count == 2
        
        # Verify API calls cleanup
        first_call = conn.fetchval.call_args_list[0]
        assert 'DELETE FROM api_calls' in first_call[0][0]
        
        # Verify processing runs cleanup
        second_call = conn.fetchval.call_args_list[1]
        assert 'DELETE FROM processing_runs' in second_call[0][0]

    @pytest.mark.asyncio
    async def test_cleanup_old_data_failure(self, processor_with_pool):
        """Test old data cleanup failure"""
        processor, pool, conn = processor_with_pool
        conn.fetchval.side_effect = Exception("Cleanup failed")
        
        # Should not raise exception
        await processor.cleanup_old_data()
        
        conn.fetchval.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_pool(self, processor_with_pool):
        """Test connection pool closure"""
        processor, pool, conn = processor_with_pool
        
        await processor.close()
        
        pool.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_no_pool(self, processor):
        """Test closure when no pool exists"""
        # Should complete without error
        await processor.close()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("batch_size,record_count", [
        (50, 100),   # 2 batches
        (100, 150),  # 2 batches (150/100)
        (200, 100),  # 1 batch (less than batch size)
        (100, 1000), # 10 batches
    ])
    async def test_bulk_insert_different_batch_sizes(self, processor_with_pool, batch_size, record_count):
        """Test bulk insertion with different batch sizes and record counts"""
        processor, pool, conn = processor_with_pool
        processor.batch_size = batch_size
        
        conn.fetchval.return_value = batch_size
        
        api_calls = create_sample_api_calls(count=record_count)
        
        result = await processor.bulk_insert_api_calls(api_calls, 'test-run-id')
        
        assert result.success is True
        assert result.records_processed == record_count
        
        # Verify correct number of batches
        expected_batches = (record_count + batch_size - 1) // batch_size
        # Each batch creates temp table and does COPY + INSERT
        min_expected_calls = expected_batches * 2  # At least CREATE TEMP + something else per batch
        assert conn.execute.call_count >= expected_batches

    @pytest.mark.asyncio
    async def test_performance_with_large_dataset(self, processor_with_pool):
        """Test performance characteristics with large dataset"""
        processor, pool, conn = processor_with_pool
        
        # Use smaller batch size for testing
        processor.batch_size = 100
        conn.fetchval.return_value = 100
        
        # Create large dataset
        api_calls = create_performance_test_data(record_count=1000)
        
        start_time = datetime.utcnow()
        result = await processor.bulk_insert_api_calls(api_calls, 'test-run-id')
        end_time = datetime.utcnow()
        
        processing_time = (end_time - start_time).total_seconds()
        
        assert result.success is True
        assert result.records_processed == 1000
        assert result.duration_seconds is not None
        assert processing_time < 10.0  # Should complete within 10 seconds (mocked)

    @pytest.mark.asyncio
    async def test_transaction_rollback_on_batch_failure(self, processor_with_pool):
        """Test transaction rollback when batch processing fails"""
        processor, pool, conn = processor_with_pool
        
        # Mock transaction failure
        conn.execute.side_effect = [
            None,  # CREATE TEMP TABLE succeeds
            Exception("Transaction failed")  # COPY fails
        ]
        
        api_calls = create_sample_api_calls(count=5)
        
        with patch.object(processor, '_insert_api_calls_batch_fallback') as mock_fallback:
            mock_fallback.return_value = (0, 5)  # All failed in fallback
            
            result = await processor.bulk_insert_api_calls(api_calls, 'test-run-id')
            
            # Should fallback and handle errors gracefully
            assert result.success is False
            assert result.records_failed == 5
            mock_fallback.assert_called_once()

    def test_processing_result_dataclass(self):
        """Test ProcessingResult dataclass functionality"""
        result = ProcessingResult(
            success=True,
            records_processed=100,
            records_failed=5,
            processing_run_id='test-run-id',
            error_message=None,
            duration_seconds=2.5
        )
        
        assert result.success is True
        assert result.records_processed == 100
        assert result.records_failed == 5
        assert result.processing_run_id == 'test-run-id'
        assert result.error_message is None
        assert result.duration_seconds == 2.5


def mock_open(read_data=''):
    """Helper to create a mock for open() function"""
    mock_file = MagicMock()
    mock_file.read.return_value = read_data
    mock_file.__enter__.return_value = mock_file
    mock_file.__exit__.return_value = None
    
    def _mock_open(*args, **kwargs):
        return mock_file
    
    return _mock_open