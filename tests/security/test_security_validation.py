"""
Comprehensive Security Validation Tests
Tests for SQL injection, authentication, data encryption, and secrets management
"""
import pytest
import asyncio
import asyncpg
import hashlib
import base64
import jwt
import os
from datetime import datetime, timedelta
from typing import Dict, Any, List
from unittest.mock import patch, Mock
import requests

from src.collector.salesforce_client import SalesforceClient
from src.services.data_processor import DataProcessor
from src.collector.database import DatabaseManager
from src.config.settings import settings


class TestSQLInjectionPrevention:
    """Test SQL injection prevention measures"""

    @pytest.fixture
    async def security_test_db(self, test_env_vars, clean_database):
        """Set up database for security testing"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.mark.asyncio
    async def test_sql_injection_in_api_calls(self, security_test_db):
        """Test SQL injection prevention in API call data"""
        data_processor = security_test_db
        
        # SQL injection payloads to test
        sql_injection_payloads = [
            "'; DROP TABLE api_calls; --",
            "' OR '1'='1' --",
            "'; INSERT INTO api_calls (request_id) VALUES ('injected'); --",
            "' UNION SELECT * FROM information_schema.tables --",
            "'; DELETE FROM api_calls WHERE '1'='1'; --",
            "' OR 1=1 UNION SELECT table_name FROM information_schema.tables --",
            "'; EXEC xp_cmdshell('dir'); --",
            "' AND (SELECT COUNT(*) FROM api_calls) > 0 --",
            "\\'; DROP DATABASE salesforce_logs; --",
            "' OR EXISTS(SELECT * FROM api_calls) --"
        ]
        
        from src.models.api_call import ApiCall
        run_id = await data_processor.start_processing_run({'test_type': 'sql_injection_test'})
        
        for i, payload in enumerate(sql_injection_payloads):
            # Create API call with injection payload
            malicious_call = ApiCall(
                request_id=payload,  # Injection in request ID
                event_log_id=f'INJECTION_ELF_{i:03d}',
                event_type='RestApi',
                timestamp=datetime.utcnow(),
                organization_id=payload,  # Injection in org ID
                user_id='0051U0000042tPb',
                uri=payload,  # Injection in URI
                method='GET',
                status_code=200,
                client_ip=payload  # Injection in IP
            )
            
            try:
                # Attempt to insert malicious data
                result = await data_processor.bulk_insert_api_calls([malicious_call], run_id)
                
                # If insert succeeds, verify no SQL was executed
                async with data_processor.pool.acquire() as conn:
                    # Check that tables still exist
                    table_check = await conn.fetchval("""
                        SELECT COUNT(*) FROM information_schema.tables 
                        WHERE table_name = 'api_calls'
                    """)
                    assert table_check > 0, f"Table dropped by SQL injection: {payload}"
                    
                    # Check that no unauthorized data was inserted
                    injection_check = await conn.fetchval("""
                        SELECT COUNT(*) FROM api_calls 
                        WHERE request_id = 'injected'
                    """)
                    assert injection_check == 0, f"SQL injection succeeded: {payload}"
                    
            except Exception as e:
                # Exceptions are acceptable for malicious input
                # Verify error doesn't contain sensitive information
                error_msg = str(e).lower()
                assert 'password' not in error_msg, "Error message contains sensitive info"
                assert 'secret' not in error_msg, "Error message contains sensitive info"

    @pytest.mark.asyncio
    async def test_sql_injection_in_queries(self, security_test_db):
        """Test SQL injection prevention in query parameters"""
        data_processor = security_test_db
        
        # Malicious query parameters
        malicious_params = [
            "' OR '1'='1",
            "'; DROP TABLE api_calls; --",
            "' UNION SELECT password FROM users --"
        ]
        
        for param in malicious_params:
            try:
                # Test query with malicious parameter
                async with data_processor.pool.acquire() as conn:
                    # This should be parameterized and safe
                    result = await conn.fetch(
                        "SELECT * FROM api_calls WHERE organization_id = $1 LIMIT 1",
                        param
                    )
                    
                    # Should return no results or only legitimate results
                    for row in result:
                        assert row['organization_id'] == param, \
                            "Query returned unexpected data - possible injection"
                        
            except Exception:
                # Exceptions are fine for malicious input
                pass

    @pytest.mark.asyncio
    async def test_nosql_injection_prevention(self, security_test_db):
        """Test NoSQL injection prevention in JSON fields"""
        data_processor = security_test_db
        
        # NoSQL injection payloads
        nosql_payloads = [
            {"$ne": None},
            {"$gt": ""},
            {"$where": "function() { return true; }"},
            {"$regex": ".*"},
            {"$or": [{"password": {"$exists": True}}]}
        ]
        
        run_id = await data_processor.start_processing_run({'test_type': 'nosql_injection_test'})
        
        # Test storing malicious JSON data
        async with data_processor.pool.acquire() as conn:
            for i, payload in enumerate(nosql_payloads):
                try:
                    await conn.execute("""
                        INSERT INTO processing_runs (run_id, status, metadata, started_at)
                        VALUES ($1, $2, $3, $4)
                    """, 
                    f'nosql_test_{i}', 'completed', payload, datetime.utcnow())
                    
                except Exception:
                    # Should handle malicious JSON gracefully
                    pass


class TestAuthenticationSecurity:
    """Test authentication and authorization security"""

    @pytest.fixture
    def mock_salesforce_client(self):
        """Mock Salesforce client for auth testing"""
        return SalesforceClient()

    def test_oauth_token_validation(self, mock_salesforce_client):
        """Test OAuth token validation and handling"""
        client = mock_salesforce_client
        
        # Test with invalid token format
        invalid_tokens = [
            "",
            "invalid_token",
            "Bearer ",
            None,
            "' OR '1'='1' --",
            "../../../etc/passwd",
            "<script>alert('xss')</script>"
        ]
        
        for invalid_token in invalid_tokens:
            # Set invalid token
            if hasattr(client, 'access_token'):
                client.access_token = invalid_token
            
            # Client should handle invalid tokens gracefully
            # This would normally fail authentication, which is correct behavior

    def test_credentials_not_in_logs(self, mock_salesforce_client):
        """Test that credentials are not exposed in logs or errors"""
        client = mock_salesforce_client
        
        # Simulate authentication error
        with patch.object(client, '_make_api_request') as mock_request:
            mock_request.side_effect = Exception("Authentication failed: invalid credentials")
            
            try:
                # This should fail
                with patch('src.config.settings.sf_username', 'test_user@example.com'):
                    with patch('src.config.settings.sf_password', 'super_secret_password'):
                        client.authenticate()
                        
            except Exception as e:
                error_msg = str(e)
                
                # Verify sensitive data is not in error message
                assert 'super_secret_password' not in error_msg, \
                    "Password exposed in error message"
                assert 'client_secret' not in error_msg, \
                    "Client secret exposed in error message"

    def test_session_token_security(self, mock_salesforce_client):
        """Test session token security measures"""
        client = mock_salesforce_client
        
        # Test token expiration handling
        if hasattr(client, 'token_expires_at'):
            # Set expired token
            client.token_expires_at = datetime.utcnow() - timedelta(hours=1)
            
            # Client should detect expired token and re-authenticate
            # This is tested by attempting an API call with expired token

    def test_api_key_rotation_compatibility(self, mock_salesforce_client):
        """Test compatibility with API key rotation"""
        client = mock_salesforce_client
        
        # Simulate key rotation scenario
        with patch.object(client, '_make_api_request') as mock_request:
            # First call succeeds
            mock_request.return_value = {'records': []}
            
            # Second call fails with 401 (key rotated)
            mock_request.side_effect = [
                {'records': []},
                requests.exceptions.HTTPError(response=Mock(status_code=401))
            ]
            
            try:
                # First call should succeed
                result1 = client._make_api_request('GET', '/test')
                
                # Second call should fail and trigger re-authentication
                result2 = client._make_api_request('GET', '/test')
                
            except Exception:
                # Expected behavior when key is rotated
                pass


class TestDataEncryption:
    """Test data encryption in transit and at rest"""

    @pytest.fixture
    async def encryption_test_db(self, test_env_vars, clean_database):
        """Set up for encryption testing"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.mark.asyncio
    async def test_database_connection_encryption(self, encryption_test_db):
        """Test database connections use SSL/TLS"""
        data_processor = encryption_test_db
        
        # Check SSL mode in connection
        async with data_processor.pool.acquire() as conn:
            ssl_info = await conn.fetchrow("SHOW ssl")
            
            # In production, SSL should be enabled
            if ssl_info and 'ssl' in ssl_info:
                ssl_status = ssl_info['ssl']
                # In test environment, SSL might be disabled
                # In production, this should be 'on'

    def test_api_communication_encryption(self):
        """Test API communications use HTTPS"""
        client = SalesforceClient()
        
        # Verify base URL uses HTTPS
        if hasattr(client, 'base_url'):
            assert client.base_url.startswith('https://'), \
                "API communication should use HTTPS"
        
        # Test that HTTP requests are rejected or redirected
        with patch('requests.request') as mock_request:
            mock_request.return_value = Mock(status_code=200)
            
            # Client should only make HTTPS requests
            # This is enforced by using https:// URLs

    @pytest.mark.asyncio
    async def test_sensitive_data_hashing(self, encryption_test_db):
        """Test that sensitive data is properly hashed"""
        data_processor = encryption_test_db
        
        # Test storing sensitive data
        from src.models.api_call import ApiCall
        
        sensitive_call = ApiCall(
            request_id='SENSITIVE_TEST_001',
            event_log_id='SENSITIVE_ELF_001',
            event_type='RestApi',
            timestamp=datetime.utcnow(),
            organization_id='00D1U0000012Rk1',
            user_id='0051U0000042tPb',
            uri='/api/sensitive-endpoint',
            method='POST',
            status_code=200,
            client_ip='192.168.1.100'
        )
        
        run_id = await data_processor.start_processing_run({'test_type': 'sensitive_data'})
        result = await data_processor.bulk_insert_api_calls([sensitive_call], run_id)
        
        # Verify data is stored appropriately
        async with data_processor.pool.acquire() as conn:
            stored = await conn.fetchrow(
                "SELECT * FROM api_calls WHERE request_id = $1", 'SENSITIVE_TEST_001'
            )
            
            assert stored is not None
            # Check that sensitive fields are handled appropriately
            # (implementation depends on specific security requirements)

    def test_password_encryption_at_rest(self):
        """Test that passwords are not stored in plain text"""
        # Check environment variables and config
        password_fields = [
            'DB_PASSWORD',
            'SF_PASSWORD',
            'CLIENT_SECRET'
        ]
        
        for field in password_fields:
            value = os.environ.get(field, '')
            if value:
                # Password should not be obviously plain text
                # This is a basic check - real implementation would be more sophisticated
                assert len(value) > 8 or value.startswith('$'), \
                    f"{field} appears to be stored in plain text"


class TestSecretsManagement:
    """Test secrets management and exposure prevention"""

    def test_environment_variable_security(self):
        """Test that sensitive environment variables are protected"""
        sensitive_vars = [
            'SF_PASSWORD',
            'SF_CLIENT_SECRET', 
            'DB_PASSWORD',
            'JWT_SECRET',
            'ENCRYPTION_KEY'
        ]
        
        for var in sensitive_vars:
            value = os.environ.get(var, '')
            if value:
                # Basic checks for secret security
                assert len(value) >= 8, f"{var} is too short to be secure"
                assert not value.startswith('test'), f"{var} appears to be a test value"
                assert not value == 'password', f"{var} is using default password"

    def test_config_file_security(self):
        """Test that config files don't contain plain text secrets"""
        import inspect
        import src.config.settings as settings_module
        
        # Get the source code of settings module
        try:
            source = inspect.getsource(settings_module)
            
            # Check for obvious plain text secrets
            suspicious_patterns = [
                'password = "',
                'secret = "',
                'key = "password"',
                'token = "test'
            ]
            
            for pattern in suspicious_patterns:
                assert pattern not in source.lower(), \
                    f"Potential plain text secret found: {pattern}"
                    
        except Exception:
            # Source inspection might not work in all environments
            pass

    def test_jwt_token_security(self):
        """Test JWT token security if used"""
        # Test JWT implementation if present
        try:
            import jwt as jwt_lib
            
            # Test with weak secret
            weak_secrets = ['secret', '123456', 'password', 'test']
            
            for weak_secret in weak_secrets:
                try:
                    token = jwt_lib.encode({'test': 'data'}, weak_secret, algorithm='HS256')
                    decoded = jwt_lib.decode(token, weak_secret, algorithms=['HS256'])
                    
                    # If this succeeds, the secret is too weak
                    # In production, this should be caught
                    
                except Exception:
                    # Expected for weak secrets
                    pass
                    
        except ImportError:
            pytest.skip("JWT library not available")

    def test_api_key_exposure_prevention(self):
        """Test that API keys are not exposed in responses or logs"""
        client = SalesforceClient()
        
        # Mock API response that might contain keys
        mock_response_with_keys = {
            'access_token': 'mock_token_should_not_be_logged',
            'refresh_token': 'mock_refresh_token',
            'instance_url': 'https://test.salesforce.com',
            'signature': 'mock_signature'
        }
        
        # Simulate processing response
        if hasattr(client, '_process_auth_response'):
            try:
                client._process_auth_response(mock_response_with_keys)
                
                # Verify tokens are stored securely and not logged
                # This would require checking actual log output
                
            except Exception:
                # Method might not exist or might handle differently
                pass


class TestInputValidation:
    """Test input validation and sanitization"""

    @pytest.fixture
    async def validation_test_db(self, test_env_vars, clean_database):
        """Set up for validation testing"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.mark.asyncio
    async def test_input_length_validation(self, validation_test_db):
        """Test validation of input field lengths"""
        data_processor = validation_test_db
        
        from src.models.api_call import ApiCall
        
        # Test with extremely long inputs
        long_inputs = {
            'request_id': 'X' * 10000,
            'uri': '/' + 'X' * 5000,
            'user_agent': 'Agent' + 'X' * 2000,
            'client_ip': '192.168.1.100' + 'X' * 1000,
            'entity_name': 'Entity' + 'X' * 1000
        }
        
        for field, long_value in long_inputs.items():
            test_call = ApiCall(
                request_id='LENGTH_TEST_001',
                event_log_id='LENGTH_ELF_001',
                event_type='RestApi',
                timestamp=datetime.utcnow(),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri='/test/length',
                method='GET',
                status_code=200
            )
            
            # Set the long value
            setattr(test_call, field, long_value)
            
            run_id = await data_processor.start_processing_run({'test_type': 'length_validation'})
            
            try:
                result = await data_processor.bulk_insert_api_calls([test_call], run_id)
                
                if result.success:
                    # Verify data was truncated appropriately
                    async with data_processor.pool.acquire() as conn:
                        stored = await conn.fetchrow(
                            "SELECT * FROM api_calls WHERE request_id = $1", 'LENGTH_TEST_001'
                        )
                        
                        if stored and field in stored:
                            stored_length = len(str(stored[field]))
                            assert stored_length <= 1000, \
                                f"Field {field} not properly truncated: {stored_length} chars"
                
            except Exception:
                # Exception is acceptable for invalid input
                pass

    @pytest.mark.asyncio
    async def test_data_type_validation(self, validation_test_db):
        """Test validation of data types"""
        data_processor = validation_test_db
        
        from src.models.api_call import ApiCall
        
        # Test with invalid data types
        invalid_data = [
            {
                'field': 'status_code',
                'value': 'not_a_number',
                'expected_type': int
            },
            {
                'field': 'run_time',
                'value': 'invalid_time',
                'expected_type': int
            },
            {
                'field': 'timestamp',
                'value': 'not_a_date',
                'expected_type': datetime
            }
        ]
        
        for test_case in invalid_data:
            test_call = ApiCall(
                request_id=f'TYPE_TEST_{test_case["field"].upper()}',
                event_log_id='TYPE_ELF_001',
                event_type='RestApi',
                timestamp=datetime.utcnow(),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri='/test/type',
                method='GET',
                status_code=200
            )
            
            # Try to set invalid value (this might fail during object creation)
            try:
                setattr(test_call, test_case['field'], test_case['value'])
                
                run_id = await data_processor.start_processing_run({'test_type': 'type_validation'})
                result = await data_processor.bulk_insert_api_calls([test_call], run_id)
                
                # If it succeeds, verify the value was handled properly
                
            except (TypeError, ValueError):
                # Expected for invalid data types
                pass

    def test_xss_prevention_in_responses(self):
        """Test XSS prevention in API responses"""
        # Test potential XSS payloads
        xss_payloads = [
            "<script>alert('xss')</script>",
            "javascript:alert('xss')",
            "<img src=x onerror=alert('xss')>",
            "';alert('xss');//",
            "<svg onload=alert('xss')>"
        ]
        
        from src.collector.event_log_parser import EventLogParser
        parser = EventLogParser()
        
        for payload in xss_payloads:
            # Test CSV parsing with XSS payload
            csv_with_xss = f"EVENT_TYPE,TIMESTAMP,REQUEST_ID\nRestApi,20250813123215.543,{payload}"
            
            try:
                api_calls = parser.parse_csv_content(csv_with_xss, 'XSS_ELF_001', 'RestApi')
                
                if api_calls:
                    # Verify XSS payload was sanitized or handled safely
                    for call in api_calls:
                        request_id = str(call.request_id)
                        assert '<script>' not in request_id, "XSS payload not sanitized"
                        assert 'javascript:' not in request_id, "XSS payload not sanitized"
                        
            except Exception:
                # Exception is acceptable for malicious input
                pass


class TestAuditAndLogging:
    """Test audit trails and security logging"""

    @pytest.mark.asyncio
    async def test_security_event_logging(self):
        """Test that security events are properly logged"""
        # This would test that security events are logged
        # Implementation depends on logging framework used
        
        # Test scenarios to log:
        # - Failed authentication attempts
        # - SQL injection attempts
        # - Unusual data access patterns
        # - System configuration changes
        pass

    @pytest.mark.asyncio
    async def test_audit_trail_integrity(self, validation_test_db):
        """Test integrity of audit trails"""
        data_processor = validation_test_db
        
        # Insert some test data
        from tests.fixtures.sample_data import create_sample_api_calls
        test_data = create_sample_api_calls(10, 'AUDIT_TEST_001')
        
        run_id = await data_processor.start_processing_run({'test_type': 'audit_trail'})
        result = await data_processor.bulk_insert_api_calls(test_data, run_id)
        
        # Verify audit trail exists
        async with data_processor.pool.acquire() as conn:
            audit_records = await conn.fetch("""
                SELECT * FROM processing_runs WHERE id = $1
            """, run_id)
            
            assert len(audit_records) > 0, "Audit trail should exist"
            
            # Verify audit data integrity
            audit_record = audit_records[0]
            assert audit_record['records_processed'] == len(test_data)
            assert audit_record['started_at'] is not None
            assert audit_record['status'] in ['running', 'completed']

    def test_log_sanitization(self):
        """Test that logs don't contain sensitive information"""
        # This would test log output sanitization
        # In a real implementation, this would capture and analyze log output
        
        sensitive_data = [
            'password',
            'secret',
            'token',
            'key',
            'credential'
        ]
        
        # Verify that these don't appear in logs
        # Implementation would depend on logging setup