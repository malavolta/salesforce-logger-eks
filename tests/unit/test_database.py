"""
Unit tests for DatabaseManager
"""
import pytest
from unittest.mock import Mock, AsyncMock, patch
from datetime import datetime
import asyncpg
import json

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