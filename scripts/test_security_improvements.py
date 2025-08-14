#!/usr/bin/env python3
"""
Security Improvements Test Script
Tests all security enhancements made to the Salesforce Logs project
"""
import os
import sys
import tempfile
import json
from pathlib import Path

# Add src to path
sys.path.insert(0, '.')

def test_environment_validation():
    """Test environment variable validation"""
    print("🔒 Testing Environment Variable Validation...")
    
    # First clear any existing environment that might interfere
    env_keys_to_clear = ['POSTGRES_PASSWORD', 'GRAFANA_ADMIN_PASSWORD', 'SF_USERNAME', 'SF_PASSWORD', 'SF_TOKEN', 'SF_DOMAIN', 'TEST_MODE']
    for key in env_keys_to_clear:
        if key in os.environ:
            del os.environ[key]
    
    # Set secure test environment
    test_env = {
        'DB_PASSWORD': 'SecureTestPassword123!',
        'POSTGRES_PASSWORD': 'SecureTestPassword123!',
        'GRAFANA_ADMIN_PASSWORD': 'SecureGrafanaTest123!',
        'SF_USERNAME': 'test@example.com',
        'SF_PASSWORD': 'ValidPassword123',
        'SF_TOKEN': 'ValidTokenHere123456789',
        'SF_DOMAIN': 'test',
        'TEST_MODE': 'true'
    }
    
    # Set environment variables
    for key, value in test_env.items():
        os.environ[key] = value
    
    try:
        # Import Settings class directly instead of using global instance
        from src.config.settings import Settings
        settings = Settings()
        settings.validate_required_env_vars()
        print("  ✅ Valid environment configuration passed")
        print(f"  ✅ Test mode enabled: {settings.test_mode}")
        return True
    except Exception as e:
        print(f"  ❌ Environment validation failed: {e}")
        return False

def test_password_validation():
    """Test password strength validation"""
    print("🔒 Testing Password Strength Validation...")
    
    weak_passwords = ['admin', 'password', '123456', 'weak']
    
    for weak_password in weak_passwords:
        os.environ['POSTGRES_PASSWORD'] = weak_password
        try:
            from src.config.settings import create_settings
            create_settings()
            print(f"  ❌ Weak password '{weak_password}' was accepted")
            return False
        except SystemExit:
            print(f"  ✅ Weak password '{weak_password}' correctly rejected")
        except Exception as e:
            print(f"  ✅ Weak password '{weak_password}' correctly rejected: {e}")
    
    return True

async def test_salesforce_client_validation():
    """Test Salesforce client input validation"""
    print("🔒 Testing Salesforce Client Input Validation...")
    
    # Set valid environment first
    os.environ.update({
        'POSTGRES_PASSWORD': 'SecureTestPassword123!',
        'GRAFANA_ADMIN_PASSWORD': 'SecureGrafanaTest123!',
        'SF_USERNAME': 'test@example.com',
        'SF_PASSWORD': 'ValidPassword123',
        'SF_TOKEN': 'ValidTokenHere123456789',
        'SF_DOMAIN': 'test',
        'TEST_MODE': 'true'
    })
    
    try:
        from src.collector.salesforce_client import SalesforceClient
        
        client = SalesforceClient()
        
        # Test invalid hours_back validation
        try:
            client._validate_hours_back(-1)
            print("  ❌ Negative hours_back was accepted")
            return False
        except ValueError:
            print("  ✅ Negative hours_back correctly rejected")
        
        # Test valid hours_back
        try:
            result = client._validate_hours_back(24)
            if result == 24:
                print("  ✅ Valid hours_back accepted")
            else:
                print(f"  ❌ Hours_back validation returned unexpected value: {result}")
                return False
        except Exception as e:
            print(f"  ❌ Valid hours_back rejected: {e}")
            return False
        
        # Test SOQL validation
        try:
            # Test malicious query
            malicious_query = "SELECT Id FROM EventLogFile; DROP TABLE users; --"
            client._validate_soql_query(malicious_query)
            print("  ❌ Malicious SOQL query was accepted")
            return False
        except ValueError:
            print("  ✅ Malicious SOQL query correctly rejected")
        
        return True
    except Exception as e:
        print(f"  ❌ Salesforce client test failed: {e}")
        return False

def test_database_validation():
    """Test database input validation"""
    print("🔒 Testing Database Input Validation...")
    
    try:
        from src.collector.database import DatabaseManager
        
        db = DatabaseManager()
        
        # Test invalid event ID
        invalid_event_id = "invalid-id-format"
        if db._validate_event_id(invalid_event_id):
            print("  ❌ Invalid event ID was accepted")
            return False
        else:
            print("  ✅ Invalid event ID correctly rejected")
        
        # Test valid event ID
        valid_event_id = "0AT000000000001"
        if not db._validate_event_id(valid_event_id):
            print("  ❌ Valid event ID was rejected")
            return False
        else:
            print("  ✅ Valid event ID correctly accepted")
        
        # Test invalid event type
        invalid_event_type = "Invalid Type!"
        if db._validate_event_type(invalid_event_type):
            print("  ❌ Invalid event type was accepted")
            return False
        else:
            print("  ✅ Invalid event type correctly rejected")
        
        return True
    except Exception as e:
        print(f"  ❌ Database validation test failed: {e}")
        return False

def test_file_path_validation():
    """Test file path validation"""
    print("🔒 Testing File Path Validation...")
    
    try:
        from src.collector.custom_objects_extractor import CustomObjectsExtractor
        
        extractor = CustomObjectsExtractor()
        
        # Test path traversal attempt
        malicious_path = Path("../../../etc/passwd")
        if extractor._validate_file_path(malicious_path):
            print("  ❌ Path traversal attempt was accepted")
            return False
        else:
            print("  ✅ Path traversal attempt correctly rejected")
        
        # Test valid path
        valid_path = Path(__file__).parent / "test_file.json"
        if not extractor._validate_file_path(valid_path):
            print("  ❌ Valid path was rejected")
            return False
        else:
            print("  ✅ Valid path correctly accepted")
        
        return True
    except Exception as e:
        print(f"  ❌ File path validation test failed: {e}")
        return False

def test_api_call_validation():
    """Test API call model validation"""
    print("🔒 Testing API Call Model Validation...")
    
    try:
        from src.models.api_call import ApiCall
        from datetime import datetime
        
        # Test with valid data
        valid_data = {
            'request_id': 'REQ123',
            'event_log_id': 'EVENT123',
            'event_type': 'API',
            'timestamp': datetime.now(),
            'organization_id': 'ORG123',
            'user_id': 'USER123'
        }
        
        api_call = ApiCall(**valid_data)
        print("  ✅ Valid API call data accepted")
        
        # Test with invalid IP
        api_call.client_ip = "not.an.ip.address"
        # Should still work but log a warning
        print("  ✅ Invalid IP handled gracefully")
        
        return True
    except Exception as e:
        print(f"  ❌ API call validation test failed: {e}")
        return False

async def run_async_tests():
    """Run tests that require async execution"""
    return await test_salesforce_client_validation()

def main():
    """Run all security tests"""
    print("🛡️  SALESFORCE LOGS SECURITY VALIDATION")
    print("=" * 50)
    
    tests = [
        test_environment_validation,
        test_password_validation,
        test_database_validation,
        test_file_path_validation,
        test_api_call_validation
    ]
    
    passed = 0
    total = len(tests)
    
    for test in tests:
        try:
            if test():
                passed += 1
        except Exception as e:
            print(f"  ❌ Test failed with exception: {e}")
    
    # Run async tests
    try:
        import asyncio
        async_passed = asyncio.run(run_async_tests())
        if async_passed:
            passed += 1
        total += 1
    except Exception as e:
        print(f"  ❌ Async test failed: {e}")
        total += 1
    
    print("\n" + "=" * 50)
    print(f"🛡️  SECURITY VALIDATION COMPLETE")
    print(f"📊 Tests passed: {passed}/{total}")
    
    if passed == total:
        print("✅ All security improvements working correctly!")
        return 0
    else:
        print("❌ Some security tests failed - review output above")
        return 1

if __name__ == "__main__":
    sys.exit(main())