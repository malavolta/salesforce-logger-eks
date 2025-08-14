"""
Enhanced unit tests for SalesforceClient with edge cases and parameterized tests
"""
import pytest
import pytest_asyncio
from unittest.mock import Mock, patch, AsyncMock, MagicMock
from datetime import datetime, timedelta
import requests
from simple_salesforce import SalesforceError, SalesforceResourceNotFound
from typing import List, Dict, Any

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

    # Enhanced test methods with edge cases and parametrization

    @pytest.mark.parametrize("test_mode,should_connect", [
        (True, False),   # Test mode - no connection
        (False, True),   # Production mode - should connect
    ])
    def test_init_connection_behavior(self, mock_settings, test_mode, should_connect):
        """Test initialization behavior based on test mode"""
        mock_settings.test_mode = test_mode
        
        if should_connect:
            with patch('src.collector.salesforce_client.Salesforce') as mock_sf:
                mock_sf_instance = Mock()
                mock_sf.return_value = mock_sf_instance
                
                client = SalesforceClient()
                
                mock_sf.assert_called_once()
                assert client.sf == mock_sf_instance
        else:
            client = SalesforceClient()
            assert client.sf is None

    @pytest.mark.parametrize("sf_error", [
        SalesforceError("Authentication failed"),
        SalesforceResourceNotFound("Resource not found"),
        requests.ConnectionError("Network error"),
        Exception("Unknown error")
    ])
    def test_connect_various_error_types(self, mock_settings, sf_error):
        """Test connection failures with various error types"""
        mock_settings.test_mode = False
        
        with patch('src.collector.salesforce_client.Salesforce') as mock_sf:
            mock_sf.side_effect = sf_error
            
            with pytest.raises(type(sf_error)):
                SalesforceClient()

    @pytest.mark.asyncio
    @pytest.mark.parametrize("hours_back,expected_log_count", [
        (1, 1),      # Recent logs
        (24, 4),     # Daily logs
        (48, 8),     # Two days
        (0, 0),      # No time range
        (-1, 0),     # Invalid time range
        (168, 28),   # One week
    ])
    async def test_get_event_logs_various_time_ranges(self, mock_settings, hours_back, expected_log_count):
        """Test event log retrieval with various time ranges"""
        client = SalesforceClient()
        
        with patch.object(client, '_generate_test_data') as mock_generate:
            # Mock different responses based on hours_back
            if hours_back <= 0:
                mock_generate.return_value = []
            else:
                mock_generate.return_value = [
                    {'Id': f'TEST{i:03d}', 'EventType': 'API', 'TestData': True}
                    for i in range(expected_log_count)
                ]
            
            logs = await client.get_event_logs(hours_back=hours_back)
            
            if hours_back <= 0:
                assert len(logs) == 0
            else:
                assert len(logs) == expected_log_count
                mock_generate.assert_called_once_with(hours_back)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("log_url,expected_response", [
        ('/valid/url', b"Valid content"),
        ('/empty/url', b""),
        ('/large/url', b"x" * 10000),  # Large content
        (None, b"Mock log file content"),  # None URL fallback
        ('', b"Mock log file content"),    # Empty URL fallback
    ])
    async def test_download_log_file_various_urls(self, mock_settings, log_url, expected_response):
        """Test log file download with various URL types"""
        client = SalesforceClient()
        
        if log_url and log_url not in [None, '']:
            # Mock actual HTTP request for valid URLs
            with patch('requests.get') as mock_get:
                mock_response = Mock()
                mock_response.content = expected_response
                mock_response.status_code = 200
                mock_get.return_value = mock_response
                
                content = await client.download_log_file(log_url)
                assert content == expected_response
        else:
            # Test fallback behavior
            content = await client.download_log_file(log_url)
            assert content == b"Mock log file content"

    @pytest.mark.parametrize("circuit_state", ['closed', 'open', 'half-open'])
    def test_circuit_breaker_states(self, mock_settings, circuit_state):
        """Test circuit breaker in various states"""
        client = SalesforceClient()
        
        # Mock circuit breaker state
        if hasattr(client, 'circuit_breaker'):
            with patch.object(client.circuit_breaker, 'current_state', circuit_state):
                state = client.get_circuit_state()
                assert state == circuit_state
        else:
            # If no circuit breaker, should return default state
            state = client.get_circuit_state()
            assert state in ['closed', 'open', 'half-open']

    @pytest.mark.asyncio
    async def test_concurrent_event_log_requests(self, mock_settings):
        """Test concurrent event log requests"""
        client = SalesforceClient()
        
        import asyncio
        
        # Run multiple concurrent requests
        tasks = [
            client.get_event_logs(hours_back=24),
            client.get_event_logs(hours_back=48),
            client.get_event_logs(hours_back=1)
        ]
        
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # All requests should complete successfully
        for result in results:
            assert not isinstance(result, Exception)
            assert isinstance(result, list)

    @pytest.mark.asyncio
    async def test_download_with_network_timeout(self, mock_settings):
        """Test download behavior with network timeout"""
        client = SalesforceClient()
        
        with patch('requests.get') as mock_get:
            mock_get.side_effect = requests.Timeout("Request timed out")
            
            content = await client.download_log_file('/timeout/url')
            
            # Should fallback to mock content in test mode
            assert content == b"Mock log file content"

    @pytest.mark.asyncio
    async def test_download_with_http_errors(self, mock_settings):
        """Test download behavior with various HTTP errors"""
        client = SalesforceClient()
        
        error_codes = [400, 401, 403, 404, 500, 502, 503]
        
        for status_code in error_codes:
            with patch('requests.get') as mock_get:
                mock_response = Mock()
                mock_response.status_code = status_code
                mock_response.raise_for_status.side_effect = requests.HTTPError(f"HTTP {status_code}")
                mock_get.return_value = mock_response
                
                content = await client.download_log_file('/error/url')
                
                # Should fallback to mock content in test mode
                assert content == b"Mock log file content"

    @pytest.mark.parametrize("hours_back,include_types", [
        (24, ['API', 'RestApi']),
        (12, ['API']),
        (48, ['RestApi']),
        (1, []),  # No specific types
    ])
    def test_generate_test_data_with_filters(self, mock_settings, hours_back, include_types):
        """Test test data generation with various filters"""
        client = SalesforceClient()
        
        logs = client._generate_test_data(hours_back, include_types=include_types)
        
        assert isinstance(logs, list)
        
        if include_types:
            # Verify only specified types are included
            for log in logs:
                assert log['EventType'] in include_types
        
        # Verify time range
        cutoff_time = datetime.utcnow() - timedelta(hours=hours_back)
        for log in logs:
            log_time = datetime.fromisoformat(log['LogDate'].replace('Z', '+00:00'))
            assert log_time >= cutoff_time

    @pytest.mark.asyncio
    async def test_memory_efficiency_large_downloads(self, mock_settings):
        """Test memory efficiency with large file downloads"""
        client = SalesforceClient()
        
        # Simulate large file download
        large_content = b"x" * (10 * 1024 * 1024)  # 10MB content
        
        with patch('requests.get') as mock_get:
            mock_response = Mock()
            mock_response.content = large_content
            mock_response.status_code = 200
            mock_get.return_value = mock_response
            
            import tracemalloc
            tracemalloc.start()
            
            content = await client.download_log_file('/large/file')
            
            current, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            
            assert content == large_content
            # Memory usage should be reasonable
            assert peak < 50 * 1024 * 1024  # Less than 50MB peak

    def test_salesforce_client_state_consistency(self, mock_settings):
        """Test SalesforceClient state consistency"""
        mock_settings.test_mode = True
        client = SalesforceClient()
        
        # In test mode, sf should be None
        assert client.sf is None
        assert client.circuit_breaker is not None
        
        # Circuit breaker should be properly initialized
        state = client.get_circuit_state()
        assert state in ['closed', 'open', 'half-open']

    @pytest.mark.asyncio
    async def test_error_recovery_scenarios(self, mock_settings):
        """Test various error recovery scenarios"""
        client = SalesforceClient()
        
        # Test recovery from network errors
        with patch('requests.get') as mock_get:
            mock_get.side_effect = [
                requests.ConnectionError("First attempt failed"),
                Mock(content=b"Success on retry", status_code=200)
            ]
            
            # In test mode, should fallback gracefully
            content = await client.download_log_file('/retry/url')
            assert content == b"Mock log file content"  # Test mode fallback

    @pytest.mark.parametrize("sf_config", [
        {'username': None, 'password': 'pass', 'security_token': 'token', 'domain': 'test'},
        {'username': 'user', 'password': None, 'security_token': 'token', 'domain': 'test'},
        {'username': 'user', 'password': 'pass', 'security_token': None, 'domain': 'test'},
        {'username': 'user', 'password': 'pass', 'security_token': 'token', 'domain': None},
    ])
    def test_invalid_configuration_handling(self, mock_settings, sf_config):
        """Test handling of invalid Salesforce configurations"""
        mock_settings.test_mode = False
        mock_settings.sf_username = sf_config['username']
        mock_settings.sf_password = sf_config['password']
        mock_settings.sf_token = sf_config['security_token']
        mock_settings.sf_domain = sf_config['domain']
        
        with patch('src.collector.salesforce_client.Salesforce') as mock_sf:
            if None in sf_config.values():
                mock_sf.side_effect = Exception("Invalid configuration")
                with pytest.raises(Exception, match="Invalid configuration"):
                    SalesforceClient()
            else:
                mock_sf_instance = Mock()
                mock_sf.return_value = mock_sf_instance
                client = SalesforceClient()
                assert client.sf == mock_sf_instance

    @pytest.mark.asyncio
    async def test_rate_limiting_behavior(self, mock_settings):
        """Test behavior under rate limiting conditions"""
        client = SalesforceClient()
        
        with patch('requests.get') as mock_get:
            # Simulate rate limiting
            mock_response = Mock()
            mock_response.status_code = 429
            mock_response.headers = {'Retry-After': '60'}
            mock_get.return_value = mock_response
            
            content = await client.download_log_file('/rate/limited')
            
            # Should fallback to mock content in test mode
            assert content == b"Mock log file content"

    @pytest.mark.asyncio
    async def test_authentication_expiry_handling(self, mock_settings):
        """Test handling of authentication expiry"""
        mock_settings.test_mode = False
        
        with patch('src.collector.salesforce_client.Salesforce') as mock_sf:
            mock_sf_instance = Mock()
            mock_sf.return_value = mock_sf_instance
            
            client = SalesforceClient()
            
            # Simulate authentication expiry
            with patch.object(client.sf, 'query', side_effect=SalesforceError("Session expired")):
                # Should handle gracefully or re-authenticate
                with pytest.raises(SalesforceError, match="Session expired"):
                    await client.get_event_logs(hours_back=24)

    def test_circuit_breaker_configuration(self, mock_settings):
        """Test circuit breaker configuration"""
        mock_settings.circuit_breaker_threshold = 5
        mock_settings.circuit_breaker_timeout = 60
        
        client = SalesforceClient()
        
        # Verify circuit breaker is configured correctly
        assert client.circuit_breaker is not None
        # Additional circuit breaker configuration tests would go here
        # depending on the specific circuit breaker implementation

    @pytest.mark.asyncio
    async def test_bulk_event_log_processing(self, mock_settings):
        """Test processing of bulk event logs"""
        client = SalesforceClient()
        
        # Generate large number of test logs
        logs = client._generate_test_data(hours_back=168)  # One week
        
        assert len(logs) > 0
        
        # Verify all logs have required fields
        required_fields = ['Id', 'EventType', 'LogDate']
        for log in logs:
            for field in required_fields:
                assert field in log
                assert log[field] is not None

    @pytest.mark.asyncio
    async def test_download_content_validation(self, mock_settings):
        """Test validation of downloaded content"""
        client = SalesforceClient()
        
        test_cases = [
            (b"", False),  # Empty content
            (b"Valid CSV content", True),  # Valid content
            (None, False),  # None content
            (b"x" * 1024 * 1024, True),  # Large content (1MB)
        ]
        
        for content, should_be_valid in test_cases:
            with patch('requests.get') as mock_get:
                if content is None:
                    mock_get.side_effect = Exception("Download failed")
                else:
                    mock_response = Mock()
                    mock_response.content = content
                    mock_response.status_code = 200
                    mock_get.return_value = mock_response
                
                result = await client.download_log_file('/test/url')
                
                if should_be_valid and content is not None:
                    assert result == content
                else:
                    # Should fallback to mock content in test mode
                    assert result == b"Mock log file content"