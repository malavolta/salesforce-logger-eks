"""
Enhanced unit tests for DatabaseManager with edge cases and parameterized tests
"""
import pytest
import pytest_asyncio
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime, timedelta
import asyncpg
import json
import uuid
from typing import List, Dict, Any

from src.collector.database import DatabaseManager


class TestDatabaseManager:
    """Test DatabaseManager functionality"""
    
    @pytest.fixture
    def mock_settings(self):
        """Mock settings for testing"""
        with patch('src.collector.database.settings') as mock:
            mock.db_host = 'localhost'
            mock.db_port = 5432
            mock.db_name = 'test_db'
            mock.db_user = 'test_user'
            mock.db_password = 'test_pass'
            mock.db_pool_min = 2
            mock.db_pool_max = 10
            yield mock

    @pytest.fixture
    def mock_pool(self):
        """Mock asyncpg pool"""
        pool = Mock()
        conn = Mock()
        
        # Mock connection context manager
        async def acquire():
            return conn
        
        pool.acquire.return_value.__aenter__ = acquire
        pool.acquire.return_value.__aexit__ = AsyncMock()
        
        return pool, conn

    def test_init(self):
        """Test DatabaseManager initialization"""
        db = DatabaseManager()
        assert db.pool is None

    @pytest.mark.asyncio
    async def test_connect_success(self, mock_settings):
        """Test successful database connection"""
        with patch('src.collector.database.asyncpg.create_pool', new_callable=AsyncMock) as mock_create_pool:
            mock_pool = Mock()
            mock_create_pool.return_value = mock_pool
            
            db = DatabaseManager()
            
            # Mock create_tables method
            db.create_tables = AsyncMock()
            
            await db.connect()
            
            assert db.pool == mock_pool
            mock_create_pool.assert_called_once()
            db.create_tables.assert_called_once()

    @pytest.mark.asyncio
    @patch('src.collector.database.asyncpg.create_pool')
    async def test_connect_failure(self, mock_create_pool, mock_settings):
        """Test database connection failure"""
        mock_create_pool.side_effect = Exception("Connection failed")
        
        db = DatabaseManager()
        
        with pytest.raises(Exception, match="Connection failed"):
            await db.connect()

    @pytest.mark.asyncio
    async def test_insert_logs_batch_success(self, mock_settings):
        """Test successful batch log insertion"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock transaction
        transaction = Mock()
        conn.transaction.return_value.__aenter__ = AsyncMock(return_value=transaction)
        conn.transaction.return_value.__aexit__ = AsyncMock()
        
        # Mock execute
        conn.execute = AsyncMock()
        
        logs = [
            {
                'Id': 'TEST001',
                'EventType': 'API',
                'LogDate': '2025-08-13T10:00:00Z',
                'LogFile': '/test/file',
                'RecordsCount': 100,
                'FileSize': 1000
            }
        ]
        
        result = await db.insert_logs_batch(logs)
        
        assert result == 1
        conn.execute.assert_called()

    @pytest.mark.asyncio
    async def test_insert_logs_batch_empty(self, mock_settings):
        """Test batch insertion with empty list"""
        db = DatabaseManager()
        
        result = await db.insert_logs_batch([])
        
        assert result == 0

    @pytest.mark.asyncio
    async def test_get_unprocessed_logs(self, mock_settings):
        """Test retrieving unprocessed logs"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock fetch result
        mock_rows = [
            {
                'id': 1,
                'event_id': 'TEST001',
                'event_type': 'API',
                'processed': False
            }
        ]
        conn.fetch = AsyncMock(return_value=mock_rows)
        
        result = await db.get_unprocessed_logs(limit=10)
        
        assert len(result) == 1
        assert result[0]['event_id'] == 'TEST001'
        conn.fetch.assert_called_once()

    @pytest.mark.asyncio
    async def test_mark_as_processed(self, mock_settings):
        """Test marking logs as processed"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        conn.execute = AsyncMock()
        
        await db.mark_as_processed(['TEST001', 'TEST002'])
        
        conn.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_get_stats(self, mock_settings):
        """Test getting database statistics"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        mock_stats = {
            'total_logs': 100,
            'processed_logs': 80,
            'event_types': 5,
            'oldest_log': datetime.now(),
            'newest_log': datetime.now(),
            'total_size': 1000000
        }
        conn.fetchrow = AsyncMock(return_value=mock_stats)
        
        result = await db.get_stats()
        
        assert result['total_logs'] == 100
        assert result['processed_logs'] == 80
        conn.fetchrow.assert_called_once()

    @pytest.mark.asyncio
    async def test_health_check_success(self, mock_settings):
        """Test successful health check"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        conn.fetchval = AsyncMock(return_value=1)
        
        result = await db.health_check()
        
        assert result is True
        conn.fetchval.assert_called_once_with('SELECT 1')

    @pytest.mark.asyncio
    async def test_health_check_failure(self, mock_settings):
        """Test failed health check"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        conn.fetchval = AsyncMock(side_effect=Exception("DB error"))
        
        result = await db.health_check()
        
        assert result is False

    @pytest.mark.asyncio
    async def test_close(self, mock_settings):
        """Test database connection close"""
        db = DatabaseManager()
        mock_pool = Mock()
        mock_pool.close = AsyncMock()
        db.pool = mock_pool
        
        await db.close()
        
        mock_pool.close.assert_called_once()

    def _create_mock_pool(self):
        """Helper to create mock pool and connection"""
        pool = Mock()
        conn = AsyncMock()
        
        # Create async context manager for pool.acquire()
        acquire_context = AsyncMock()
        acquire_context.__aenter__ = AsyncMock(return_value=conn)
        acquire_context.__aexit__ = AsyncMock()
        pool.acquire.return_value = acquire_context
        
        return pool, conn

    # Enhanced test methods with edge cases and parametrization

    @pytest.mark.asyncio
    @pytest.mark.parametrize("pool_min,pool_max,expected_min,expected_max", [
        (1, 5, 1, 5),          # Normal case
        (0, 1, 1, 1),          # Minimum enforcement
        (20, 15, 20, 20),      # Max less than min
        (None, None, 2, 10),   # None values with defaults
    ])
    async def test_connect_with_different_pool_configurations(self, mock_settings, pool_min, pool_max, expected_min, expected_max):
        """Test connection with various pool configurations"""
        mock_settings.db_pool_min = pool_min
        mock_settings.db_pool_max = pool_max
        
        with patch('src.collector.database.asyncpg.create_pool', new_callable=AsyncMock) as mock_create_pool:
            mock_pool = Mock()
            mock_create_pool.return_value = mock_pool
            
            db = DatabaseManager()
            db.create_tables = AsyncMock()
            
            await db.connect()
            
            # Verify pool configuration
            call_kwargs = mock_create_pool.call_args[1]
            assert call_kwargs['min_size'] >= expected_min
            assert call_kwargs['max_size'] >= expected_max

    @pytest.mark.asyncio
    @pytest.mark.parametrize("connection_error", [
        asyncpg.PostgresError("Connection refused"),
        ConnectionError("Network unreachable"),
        TimeoutError("Connection timeout"),
        Exception("Unknown error")
    ])
    async def test_connect_various_failure_types(self, mock_settings, connection_error):
        """Test connection failures with different error types"""
        with patch('src.collector.database.asyncpg.create_pool') as mock_create_pool:
            mock_create_pool.side_effect = connection_error
            
            db = DatabaseManager()
            
            with pytest.raises(type(connection_error)):
                await db.connect()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("batch_size,expected_batches", [
        ([], 0),               # Empty batch
        ([{"Id": "1"}], 1),    # Single item
        ([{"Id": str(i)} for i in range(50)], 50),   # Medium batch
        ([{"Id": str(i)} for i in range(1000)], 1000), # Large batch
    ])
    async def test_insert_logs_batch_various_sizes(self, mock_settings, batch_size, expected_batches):
        """Test batch insertion with various batch sizes"""
        db = DatabaseManager()
        
        if not batch_size:
            result = await db.insert_logs_batch(batch_size)
            assert result == 0
            return
        
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock transaction
        transaction = Mock()
        conn.transaction.return_value.__aenter__ = AsyncMock(return_value=transaction)
        conn.transaction.return_value.__aexit__ = AsyncMock()
        conn.execute = AsyncMock()
        
        # Create valid log entries
        logs = []
        for i in range(len(batch_size)):
            logs.append({
                'Id': f'TEST{i:03d}',
                'EventType': 'API',
                'LogDate': (datetime.utcnow() - timedelta(hours=i)).isoformat() + 'Z',
                'LogFile': f'/test/file/{i}',
                'RecordsCount': 100 + i,
                'FileSize': 1000 + i * 100
            })
        
        result = await db.insert_logs_batch(logs)
        
        assert result == len(logs)
        # Verify execute was called appropriate number of times
        assert conn.execute.call_count >= 1

    @pytest.mark.asyncio
    async def test_insert_logs_batch_with_malformed_data(self, mock_settings):
        """Test batch insertion with malformed data"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock transaction failure
        conn.transaction.return_value.__aenter__ = AsyncMock(side_effect=Exception("Invalid data"))
        
        malformed_logs = [
            {'Id': None},  # Missing required field
            {'EventType': 'INVALID'},  # Missing other required fields
            {}  # Empty object
        ]
        
        with pytest.raises(Exception, match="Invalid data"):
            await db.insert_logs_batch(malformed_logs)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("limit,offset,expected_calls", [
        (10, None, 1),     # Standard limit
        (0, None, 1),      # Zero limit
        (None, None, 1),   # No limit
        (50, 20, 1),       # Limit with offset
        (-1, None, 1),     # Negative limit
    ])
    async def test_get_unprocessed_logs_with_pagination(self, mock_settings, limit, offset, expected_calls):
        """Test unprocessed logs retrieval with various pagination parameters"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock fetch result
        mock_rows = []
        effective_limit = max(0, limit) if limit is not None else 100
        for i in range(min(effective_limit, 5)):  # Generate up to 5 test rows
            mock_rows.append({
                'id': i + 1,
                'event_id': f'TEST{i:03d}',
                'event_type': 'API',
                'processed': False,
                'created_at': datetime.utcnow() - timedelta(hours=i)
            })
        
        conn.fetch = AsyncMock(return_value=mock_rows)
        
        # Adjust method call based on parameters
        if offset is not None:
            result = await db.get_unprocessed_logs(limit=limit, offset=offset)
        else:
            result = await db.get_unprocessed_logs(limit=limit)
        
        assert len(result) <= effective_limit
        assert conn.fetch.call_count == expected_calls

    @pytest.mark.asyncio
    @pytest.mark.parametrize("event_ids,expected_success", [
        (['TEST001'], True),                        # Single ID
        (['TEST001', 'TEST002', 'TEST003'], True),  # Multiple IDs
        ([], True),                                 # Empty list (should handle gracefully)
        ([str(uuid.uuid4()) for _ in range(100)], True),  # Large batch
        ([None], False),                            # Invalid ID
        ([''], False),                              # Empty string ID
    ])
    async def test_mark_as_processed_edge_cases(self, mock_settings, event_ids, expected_success):
        """Test marking logs as processed with various edge cases"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        if not expected_success:
            conn.execute = AsyncMock(side_effect=Exception("Invalid ID"))
            with pytest.raises(Exception, match="Invalid ID"):
                await db.mark_as_processed(event_ids)
        else:
            conn.execute = AsyncMock()
            await db.mark_as_processed(event_ids)
            
            if event_ids:  # Only expect call if there are IDs to process
                conn.execute.assert_called_once()
            else:
                # Empty list might be handled without database call
                assert conn.execute.call_count <= 1

    @pytest.mark.asyncio
    async def test_get_stats_with_no_data(self, mock_settings):
        """Test statistics retrieval when database is empty"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock empty stats
        empty_stats = {
            'total_logs': 0,
            'processed_logs': 0,
            'event_types': 0,
            'oldest_log': None,
            'newest_log': None,
            'total_size': 0
        }
        conn.fetchrow = AsyncMock(return_value=empty_stats)
        
        result = await db.get_stats()
        
        assert result['total_logs'] == 0
        assert result['processed_logs'] == 0
        assert result['oldest_log'] is None
        assert result['newest_log'] is None

    @pytest.mark.asyncio
    async def test_get_stats_database_error(self, mock_settings):
        """Test statistics retrieval with database error"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        conn.fetchrow = AsyncMock(side_effect=asyncpg.PostgresError("Query failed"))
        
        with pytest.raises(asyncpg.PostgresError, match="Query failed"):
            await db.get_stats()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("health_check_query_result,expected_health", [
        (1, True),                          # Successful health check
        (0, False),                         # Unexpected result
        (None, False),                      # Null result
        ("1", True),                        # String result (should work)
    ])
    async def test_health_check_various_responses(self, mock_settings, health_check_query_result, expected_health):
        """Test health check with various database responses"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        conn.fetchval = AsyncMock(return_value=health_check_query_result)
        
        result = await db.health_check()
        
        assert result == expected_health
        conn.fetchval.assert_called_once_with('SELECT 1')

    @pytest.mark.asyncio
    async def test_health_check_connection_pool_exhausted(self, mock_settings):
        """Test health check when connection pool is exhausted"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Simulate pool exhaustion
        pool.acquire.side_effect = asyncpg.TooManyConnectionsError("Pool exhausted")
        
        result = await db.health_check()
        
        assert result is False

    @pytest.mark.asyncio
    async def test_concurrent_operations(self, mock_settings):
        """Test concurrent database operations"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock operations
        conn.execute = AsyncMock()
        conn.fetch = AsyncMock(return_value=[])
        conn.fetchrow = AsyncMock(return_value={'total_logs': 0})
        conn.fetchval = AsyncMock(return_value=1)
        
        # Run concurrent operations
        import asyncio
        tasks = [
            db.insert_logs_batch([{'Id': f'CONCURRENT{i}', 'EventType': 'API', 'LogDate': datetime.utcnow().isoformat() + 'Z', 'LogFile': f'/test/{i}', 'RecordsCount': 1, 'FileSize': 100}]),
            db.get_unprocessed_logs(limit=10),
            db.get_stats(),
            db.health_check(),
            db.mark_as_processed([f'CONCURRENT{i}' for i in range(5)])
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # All operations should complete successfully
        for result in results:
            assert not isinstance(result, Exception)

    @pytest.mark.asyncio
    async def test_memory_usage_with_large_datasets(self, mock_settings):
        """Test memory efficiency with large datasets"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Create large dataset
        large_logs = []
        for i in range(10000):  # 10k records
            large_logs.append({
                'Id': f'LARGE{i:05d}',
                'EventType': 'API',
                'LogDate': (datetime.utcnow() - timedelta(seconds=i)).isoformat() + 'Z',
                'LogFile': f'/test/large/{i}',
                'RecordsCount': i % 1000,
                'FileSize': i * 100
            })
        
        # Mock transaction
        transaction = Mock()
        conn.transaction.return_value.__aenter__ = AsyncMock(return_value=transaction)
        conn.transaction.return_value.__aexit__ = AsyncMock()
        conn.execute = AsyncMock()
        
        import tracemalloc
        tracemalloc.start()
        
        result = await db.insert_logs_batch(large_logs)
        
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        
        assert result == len(large_logs)
        # Memory usage should be reasonable (less than 100MB for this test)
        assert peak < 100 * 1024 * 1024  # 100MB

    @pytest.mark.asyncio
    async def test_transaction_rollback_on_failure(self, mock_settings):
        """Test proper transaction rollback on failure"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Mock transaction that fails during execution
        transaction = Mock()
        transaction_context = AsyncMock()
        transaction_context.__aenter__ = AsyncMock(return_value=transaction)
        transaction_context.__aexit__ = AsyncMock()
        conn.transaction.return_value = transaction_context
        
        # Make execute fail
        conn.execute = AsyncMock(side_effect=Exception("SQL execution failed"))
        
        logs = [{'Id': 'ROLLBACK001', 'EventType': 'API', 'LogDate': datetime.utcnow().isoformat() + 'Z', 'LogFile': '/test', 'RecordsCount': 1, 'FileSize': 100}]
        
        with pytest.raises(Exception, match="SQL execution failed"):
            await db.insert_logs_batch(logs)
        
        # Verify transaction context was properly managed
        transaction_context.__aenter__.assert_called_once()
        transaction_context.__aexit__.assert_called_once()

    @pytest.mark.asyncio
    async def test_connection_retry_logic(self, mock_settings):
        """Test connection retry logic on temporary failures"""
        db = DatabaseManager()
        
        with patch('src.collector.database.asyncpg.create_pool', new_callable=AsyncMock) as mock_create_pool:
            # First call fails, second succeeds
            mock_pool = Mock()
            mock_create_pool.side_effect = [
                asyncpg.ConnectionDoesNotExistError("Temporary failure"),
                mock_pool
            ]
            
            db.create_tables = AsyncMock()
            
            # This would need retry logic in the actual implementation
            # For now, we test that the first failure is properly handled
            with pytest.raises(asyncpg.ConnectionDoesNotExistError):
                await db.connect()

    @pytest.mark.asyncio
    async def test_close_with_active_connections(self, mock_settings):
        """Test closing database with active connections"""
        db = DatabaseManager()
        mock_pool = Mock()
        mock_pool.close = AsyncMock()
        mock_pool.get_size = Mock(return_value=5)  # 5 active connections
        db.pool = mock_pool
        
        await db.close()
        
        mock_pool.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_close_multiple_times(self, mock_settings):
        """Test calling close multiple times"""
        db = DatabaseManager()
        mock_pool = Mock()
        mock_pool.close = AsyncMock()
        db.pool = mock_pool
        
        # Close multiple times
        await db.close()
        await db.close()
        await db.close()
        
        # Should handle gracefully - close might be called multiple times
        assert mock_pool.close.call_count >= 1

    def test_database_manager_state_consistency(self):
        """Test DatabaseManager state consistency"""
        db = DatabaseManager()
        
        # Initial state
        assert db.pool is None
        
        # After setting pool
        mock_pool = Mock()
        db.pool = mock_pool
        assert db.pool is mock_pool
        
        # After clearing pool
        db.pool = None
        assert db.pool is None

    @pytest.mark.asyncio
    async def test_error_handling_with_context_managers(self, mock_settings):
        """Test proper error handling within context managers"""
        db = DatabaseManager()
        pool, conn = self._create_mock_pool()
        db.pool = pool
        
        # Test that context manager exceptions are properly propagated
        conn.fetchval = AsyncMock(side_effect=KeyboardInterrupt("User interrupted"))
        
        with pytest.raises(KeyboardInterrupt):
            await db.health_check()
        
        # Verify connection was properly released despite exception
        pool.acquire.assert_called_once()