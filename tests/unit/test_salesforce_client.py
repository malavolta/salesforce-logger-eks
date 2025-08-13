"""
Unit tests for SalesforceClient
"""
import pytest
from unittest.mock import Mock, patch, AsyncMock
from datetime import datetime, timedelta

from src.collector.salesforce_client import SalesforceClient
from src.config.settings import settings


class TestSalesforceClient:
    """Test SalesforceClient functionality"""
    
    @pytest.fixture
    def mock_settings(self):
        """Mock settings for testing"""
        with patch('src.collector.salesforce_client.settings') as mock:
            mock.test_mode = True
            mock.sf_username = 'test@example.com'
            mock.sf_password = 'password'
            mock.sf_token = 'token123'
            mock.sf_domain = 'test'
            mock.batch_size = 100
            mock.circuit_breaker_threshold = 5
            mock.circuit_breaker_timeout = 60
            yield mock

    def test_init_test_mode(self, mock_settings):
        """Test client initialization in test mode"""
        client = SalesforceClient()
        assert client.sf is None
        assert client.circuit_breaker is not None

    @pytest.mark.asyncio
    async def test_get_event_logs_test_mode(self, mock_settings):
        """Test event log retrieval in test mode"""
        client = SalesforceClient()
        logs = await client.get_event_logs(hours_back=24)
        
        assert isinstance(logs, list)
        assert len(logs) > 0
        assert all('TestData' in log for log in logs)
        assert all('EventType' in log for log in logs)

    @pytest.mark.asyncio
    async def test_download_log_file_test_mode(self, mock_settings):
        """Test log file download in test mode"""
        client = SalesforceClient()
        content = await client.download_log_file('/test/url')
        
        assert content == b"Mock log file content"

    def test_circuit_state(self, mock_settings):
        """Test circuit breaker state retrieval"""
        client = SalesforceClient()
        state = client.get_circuit_state()
        
        assert state in ['closed', 'open', 'half-open']

    @patch('src.collector.salesforce_client.Salesforce')
    def test_connect_success(self, mock_sf, mock_settings):
        """Test successful Salesforce connection"""
        mock_settings.test_mode = False
        mock_sf_instance = Mock()
        mock_sf.return_value = mock_sf_instance
        
        client = SalesforceClient()
        
        mock_sf.assert_called_once_with(
            username='test@example.com',
            password='password',
            security_token='token123',
            domain='test'
        )
        assert client.sf == mock_sf_instance

    @patch('src.collector.salesforce_client.Salesforce')
    def test_connect_failure(self, mock_sf, mock_settings):
        """Test Salesforce connection failure"""
        mock_settings.test_mode = False
        mock_sf.side_effect = Exception("Connection failed")
        
        with pytest.raises(Exception, match="Connection failed"):
            SalesforceClient()

    def test_generate_test_data(self, mock_settings):
        """Test test data generation"""
        client = SalesforceClient()
        logs = client._generate_test_data(24)
        
        assert isinstance(logs, list)
        assert len(logs) > 0
        
        for log in logs:
            assert 'Id' in log
            assert 'EventType' in log
            assert 'LogDate' in log
            assert 'TestData' in log
            assert log['TestData'] is True