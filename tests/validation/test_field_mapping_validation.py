"""
Enhanced Field Mapping Validation Tests
Tests comprehensive field mappings between Salesforce EventMonitoring logs and PostgreSQL
"""
import pytest
import asyncio
import asyncpg
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional
from decimal import Decimal
import uuid
import json

from src.collector.event_log_parser import EventLogParser
from src.services.data_processor import DataProcessor
from src.models.api_call import ApiCall
from tests.fixtures.sample_data import create_sample_api_calls


class TestFieldMappingValidation:
    """Comprehensive field mapping validation tests"""

    @pytest.fixture
    async def field_validation_db(self, test_env_vars, clean_database):
        """Set up database for field validation testing"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.fixture
    def field_mapper(self):
        """Create field mapping validator"""
        return FieldMappingValidator()

    @pytest.mark.asyncio
    async def test_salesforce_to_postgres_field_mapping(self, field_validation_db, field_mapper):
        """Test complete field mapping from Salesforce CSV to PostgreSQL"""
        # Define comprehensive test data covering all Salesforce fields
        salesforce_csv_content = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,METHOD,MEDIA_TYPE,STATUS_CODE,USER_AGENT,ROWS_PROCESSED,NUMBER_FIELDS,DB_BLOCKS,DB_CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CONNECTED_APP_ID,CLIENT_NAME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
RestApi,20250813123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,129,36,/services/data/v60.0/query,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,75600947,GET,application/json;charset=UTF-8,200,Mozilla/5.0 SalesforceClient,1.0,5.0,14.0,850000,512,1024,Account,8881U0000023RdM,SalesforceTestClient,,"SELECT Id FROM Account LIMIT 1",2025-08-13T12:32:15.544Z,0051U0000042tPbQAI,192.168.1.100,query_001
RestApi,20250813123216.789,54g3xZdXjflNXBGPgO_Kkk,00D1U0000012Rk1,0051U0000042tPc,21,14,/services/data/v60.0/sobjects/Contact,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,4252885,POST,application/json;charset=UTF-8,201,Mozilla/5.0 SalesforceClient,1.0,8.0,11.0,425000,256,512,Contact,8881U0000023RdM,SalesforceTestClient,,""INSERT INTO Contact"",2025-08-13T12:32:16.790Z,0051U0000042tPcQAI,192.168.1.101,contact_001
RestApi,20250813123217.012,54g3xZkHJdznmRl7DXpdLF,00D1U0000012Rk1,0051U0000042tPd,44,28,/services/data/v60.0/sobjects/Opportunity/001XX000004DdNK,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,F,10181454,DELETE,application/json;charset=UTF-8,500,Mozilla/5.0 SalesforceClient,0.0,0.0,7.0,1018000,128,0,Opportunity,8881U0000023RdM,SalesforceTestClient,INVALID_ID_FIELD: invalid cross reference id,""DELETE FROM Opportunity"",2025-08-13T12:32:17.013Z,0051U0000042tPdQAI,192.168.1.102,opportunity_001"""

        parser = EventLogParser()
        parsed_calls = parser.parse_csv_content(
            salesforce_csv_content, 'FIELD_MAPPING_TEST_001', 'RestApi'
        )

        assert len(parsed_calls) == 3, f"Expected 3 parsed calls, got {len(parsed_calls)}"

        # Insert into database
        run_id = await field_validation_db.start_processing_run({
            'test_type': 'field_mapping_validation',
            'expected_records': len(parsed_calls)
        })

        result = await field_validation_db.bulk_insert_api_calls(parsed_calls, run_id)
        assert result.success, "Field mapping insertion should succeed"

        # Retrieve and validate all field mappings
        async with field_validation_db.pool.acquire() as conn:
            stored_records = await conn.fetch("""
                SELECT * FROM api_calls WHERE processing_run_id = $1 ORDER BY timestamp
            """, run_id)

        assert len(stored_records) == 3, "All records should be stored"

        # Validate first record (GET request)
        record1 = stored_records[0]
        original1 = parsed_calls[0]
        field_mapper.validate_complete_field_mapping(record1, original1, 'record1')

        # Validate second record (POST request)
        record2 = stored_records[1]
        original2 = parsed_calls[1]
        field_mapper.validate_complete_field_mapping(record2, original2, 'record2')

        # Validate third record (DELETE with error)
        record3 = stored_records[2]
        original3 = parsed_calls[2]
        field_mapper.validate_complete_field_mapping(record3, original3, 'record3')

        # Validate specific field types and precision
        assert record1['status_code'] == 200
        assert record2['status_code'] == 201
        assert record3['status_code'] == 500

        assert record1['method'] == 'GET'
        assert record2['method'] == 'POST'
        assert record3['method'] == 'DELETE'

        assert record1['request_status'] == 'S'
        assert record2['request_status'] == 'S'
        assert record3['request_status'] == 'F'

    @pytest.mark.asyncio
    async def test_numeric_field_precision_validation(self, field_validation_db, field_mapper):
        """Test numeric field precision and boundary values"""
        # Test extreme numeric values
        extreme_numeric_call = ApiCall(
            request_id='NUMERIC_PRECISION_001',
            event_log_id='NUMERIC_ELF_001',
            event_type='RestApi',
            timestamp=datetime.utcnow(),
            organization_id='00D1U0000012Rk1',
            user_id='0051U0000042tPb',
            uri='/test/numeric',
            method='GET',
            status_code=999,  # High status code
            request_status='S',
            run_time=2147483647,  # Max 32-bit signed integer
            cpu_time=0,  # Minimum value
            db_total_time=9223372036854775807,  # Max 64-bit signed integer
            request_size=4294967295,  # Max 32-bit unsigned integer
            response_size=0,
            rows_processed=999999.999,  # Decimal precision
            number_fields=12345.6789,
            db_blocks=987654321.123456789,
            db_cpu_time=555444333222111,
            client_ip='255.255.255.255'
        )

        run_id = await field_validation_db.start_processing_run({'test_type': 'numeric_precision'})
        result = await field_validation_db.bulk_insert_api_calls([extreme_numeric_call], run_id)
        assert result.success, "Extreme numeric values should be handled"

        # Retrieve and validate precision
        async with field_validation_db.pool.acquire() as conn:
            stored = await conn.fetchrow(
                "SELECT * FROM api_calls WHERE request_id = $1", 'NUMERIC_PRECISION_001'
            )

        assert stored is not None
        assert stored['run_time'] == 2147483647
        assert stored['cpu_time'] == 0
        assert stored['request_size'] == 4294967295
        assert stored['response_size'] == 0
        assert stored['status_code'] == 999

        # Validate decimal precision (depends on database column definitions)
        if 'rows_processed' in stored:
            assert abs(float(stored['rows_processed']) - 999999.999) < 0.01

    @pytest.mark.asyncio
    async def test_string_field_encoding_validation(self, field_validation_db, field_mapper):
        """Test string field encoding and special characters"""
        # Test various string encodings and special characters
        special_chars_call = ApiCall(
            request_id='ENCODING_TEST_001',
            event_log_id='ENCODING_ELF_001',
            event_type='RestApi',
            timestamp=datetime.utcnow(),
            organization_id='00D1U0000012Rk1',
            user_id='0051U0000042tPb',
            uri='/test/encoding/测试/🔥💯/spaces and symbols!@#$%^&*()',
            method='POST',
            status_code=200,
            request_status='S',
            entity_name='测试实体 Test Entity 🚀',
            user_agent='Mozilla/5.0 (测试浏览器) AppleWebKit/537.36',
            client_name='Special_Client_测试_🌟',
            exception_message='Error: 特殊错误信息 with symbols !@#$%^&*()',
            query='SELECT Name FROM Account WHERE Name LIKE \'%测试%\'',
            client_ip='192.168.1.100'
        )

        run_id = await field_validation_db.start_processing_run({'test_type': 'encoding_validation'})
        result = await field_validation_db.bulk_insert_api_calls([special_chars_call], run_id)
        assert result.success, "Special character encoding should be handled"

        # Retrieve and validate encoding preservation
        async with field_validation_db.pool.acquire() as conn:
            stored = await conn.fetchrow(
                "SELECT * FROM api_calls WHERE request_id = $1", 'ENCODING_TEST_001'
            )

        assert stored is not None
        assert '测试' in stored['uri']
        assert '🔥💯' in stored['uri']
        assert '测试实体' in stored['entity_name']
        assert '🚀' in stored['entity_name']
        assert '测试浏览器' in stored['user_agent']

    @pytest.mark.asyncio
    async def test_timestamp_precision_validation(self, field_validation_db, field_mapper):
        """Test timestamp precision and timezone handling"""
        # Test various timestamp formats and precisions
        precise_timestamps = [
            datetime(2025, 8, 13, 12, 30, 45, 123456, timezone.utc),  # UTC with microseconds
            datetime(2025, 8, 13, 12, 30, 45, 0, timezone.utc),      # UTC without microseconds
            datetime(1970, 1, 1, 0, 0, 0, 0, timezone.utc),          # Unix epoch
            datetime(2038, 1, 19, 3, 14, 7, 999999, timezone.utc),   # Near Y2038 limit
        ]

        for i, test_timestamp in enumerate(precise_timestamps):
            timestamp_call = ApiCall(
                request_id=f'TIMESTAMP_TEST_{i:03d}',
                event_log_id='TIMESTAMP_ELF_001',
                event_type='RestApi',
                timestamp=test_timestamp,
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri=f'/test/timestamp/{i}',
                method='GET',
                status_code=200,
                request_status='S',
                client_ip='192.168.1.100'
            )

            run_id = await field_validation_db.start_processing_run({
                'test_type': f'timestamp_precision_{i}',
                'original_timestamp': test_timestamp.isoformat()
            })

            result = await field_validation_db.bulk_insert_api_calls([timestamp_call], run_id)
            assert result.success, f"Timestamp {i} insertion should succeed"

            # Retrieve and validate timestamp precision
            async with field_validation_db.pool.acquire() as conn:
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", f'TIMESTAMP_TEST_{i:03d}'
                )

            assert stored is not None
            stored_timestamp = stored['timestamp']

            # Allow for minimal precision loss (PostgreSQL might round microseconds)
            time_diff = abs((stored_timestamp - test_timestamp).total_seconds())
            assert time_diff < 0.001, f"Timestamp {i} precision loss: {time_diff}s, original: {test_timestamp}, stored: {stored_timestamp}"

    @pytest.mark.asyncio
    async def test_null_and_optional_field_handling(self, field_validation_db, field_mapper):
        """Test handling of NULL and optional fields"""
        # Test all combinations of NULL/empty fields
        null_field_combinations = [
            {
                'request_id': 'NULL_TEST_001',
                'user_id': None,
                'uri': '',
                'session_key': None,
                'login_key': '',
                'user_type': None,
                'media_type': '',
                'user_agent': None,
                'entity_name': '',
                'connected_app_id': None,
                'client_name': '',
                'exception_message': None,
                'query': ''
            },
            {
                'request_id': 'NULL_TEST_002',
                'run_time': None,
                'cpu_time': 0,
                'db_total_time': None,
                'request_size': 0,
                'response_size': None,
                'rows_processed': 0.0,
                'number_fields': None,
                'db_blocks': 0.0,
                'db_cpu_time': None
            }
        ]

        for i, null_fields in enumerate(null_field_combinations):
            # Create base record
            null_test_call = ApiCall(
                request_id=null_fields.get('request_id', f'NULL_TEST_{i:03d}'),
                event_log_id='NULL_ELF_001',
                event_type='RestApi',
                timestamp=datetime.utcnow(),
                organization_id='00D1U0000012Rk1',
                user_id=null_fields.get('user_id', '0051U0000042tPb'),
                uri=null_fields.get('uri', '/test/null'),
                method='GET',
                status_code=200,
                request_status='S',
                client_ip='192.168.1.100'
            )

            # Apply NULL fields
            for field_name, field_value in null_fields.items():
                if hasattr(null_test_call, field_name):
                    setattr(null_test_call, field_name, field_value)

            run_id = await field_validation_db.start_processing_run({
                'test_type': f'null_field_test_{i}',
                'null_fields': list(null_fields.keys())
            })

            result = await field_validation_db.bulk_insert_api_calls([null_test_call], run_id)
            assert result.success, f"NULL fields test {i} should succeed"

            # Retrieve and validate NULL handling
            async with field_validation_db.pool.acquire() as conn:
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", null_fields['request_id']
                )

            assert stored is not None

            # Validate that NULL values are properly stored
            for field_name, expected_value in null_fields.items():
                if field_name in stored:
                    actual_value = stored[field_name]
                    if expected_value is None:
                        assert actual_value is None, f"Field {field_name} should be NULL"
                    elif expected_value == '':
                        assert actual_value == '' or actual_value is None, f"Field {field_name} should be empty"
                    elif expected_value == 0 or expected_value == 0.0:
                        assert actual_value == 0 or actual_value == 0.0, f"Field {field_name} should be zero"

    @pytest.mark.asyncio
    async def test_field_length_truncation_validation(self, field_validation_db, field_mapper):
        """Test field length limits and truncation behavior"""
        # Test extremely long fields
        long_string = 'X' * 10000  # 10KB string
        
        long_fields_call = ApiCall(
            request_id='LENGTH_TEST_001',
            event_log_id='LENGTH_ELF_001',
            event_type='RestApi',
            timestamp=datetime.utcnow(),
            organization_id='00D1U0000012Rk1',
            user_id='0051U0000042tPb',
            uri='/' + long_string,  # Very long URI
            method='GET',
            status_code=200,
            request_status='S',
            user_agent='Mozilla/5.0 ' + long_string,  # Very long user agent
            entity_name='Entity_' + long_string,  # Very long entity name
            client_name='Client_' + long_string,  # Very long client name
            exception_message='Error: ' + long_string,  # Very long error message
            query='SELECT * FROM Account WHERE Name LIKE \'%' + long_string + '%\'',  # Very long query
            client_ip='192.168.1.100'
        )

        run_id = await field_validation_db.start_processing_run({'test_type': 'length_validation'})
        result = await field_validation_db.bulk_insert_api_calls([long_fields_call], run_id)
        # This might succeed with truncation or fail with validation error - both are acceptable

        if result.success:
            # If insertion succeeded, verify truncation behavior
            async with field_validation_db.pool.acquire() as conn:
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", 'LENGTH_TEST_001'
                )

            assert stored is not None

            # Verify that long fields were truncated appropriately
            max_reasonable_length = 2000  # Adjust based on database schema
            
            for field_name in ['uri', 'user_agent', 'entity_name', 'client_name', 'exception_message', 'query']:
                if field_name in stored and stored[field_name]:
                    field_length = len(str(stored[field_name]))
                    assert field_length <= max_reasonable_length, \
                        f"Field {field_name} not properly truncated: {field_length} characters"

    @pytest.mark.asyncio
    async def test_case_sensitivity_validation(self, field_validation_db, field_mapper):
        """Test case sensitivity in field values"""
        case_test_records = [
            {
                'request_id': 'CASE_TEST_001',
                'event_type': 'RestApi',  # Mixed case
                'method': 'GET',  # Uppercase
                'request_status': 'S',  # Single char uppercase
                'entity_name': 'Account',  # Title case
                'user_agent': 'Mozilla/5.0'  # Mixed case
            },
            {
                'request_id': 'CASE_TEST_002',
                'event_type': 'restapi',  # Lowercase
                'method': 'post',  # Lowercase
                'request_status': 's',  # Single char lowercase
                'entity_name': 'contact',  # Lowercase
                'user_agent': 'mozilla/5.0'  # Lowercase
            }
        ]

        for i, test_data in enumerate(case_test_records):
            case_call = ApiCall(
                request_id=test_data['request_id'],
                event_log_id='CASE_ELF_001',
                event_type=test_data['event_type'],
                timestamp=datetime.utcnow(),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri=f'/test/case/{i}',
                method=test_data['method'],
                status_code=200,
                request_status=test_data['request_status'],
                entity_name=test_data['entity_name'],
                user_agent=test_data['user_agent'],
                client_ip='192.168.1.100'
            )

            run_id = await field_validation_db.start_processing_run({
                'test_type': f'case_sensitivity_{i}',
                'original_data': test_data
            })

            result = await field_validation_db.bulk_insert_api_calls([case_call], run_id)
            assert result.success, f"Case sensitivity test {i} should succeed"

            # Retrieve and validate case preservation
            async with field_validation_db.pool.acquire() as conn:
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", test_data['request_id']
                )

            assert stored is not None

            # Validate that case is preserved or normalized consistently
            assert stored['event_type'] == test_data['event_type']
            assert stored['method'] == test_data['method']
            assert stored['request_status'] == test_data['request_status']
            assert stored['entity_name'] == test_data['entity_name']


class FieldMappingValidator:
    """Helper class for field mapping validation"""

    def validate_complete_field_mapping(self, stored_record: Dict, original_call: ApiCall, record_name: str):
        """Validate complete field mapping between stored record and original"""
        errors = []

        # Core identification fields
        if stored_record['request_id'] != original_call.request_id:
            errors.append(f"{record_name}: request_id mismatch")
        
        if stored_record['event_log_id'] != original_call.event_log_id:
            errors.append(f"{record_name}: event_log_id mismatch")
        
        if stored_record['event_type'] != original_call.event_type:
            errors.append(f"{record_name}: event_type mismatch")

        # Temporal fields
        time_diff = abs((stored_record['timestamp'] - original_call.timestamp).total_seconds())
        if time_diff > 0.001:  # Allow 1ms tolerance
            errors.append(f"{record_name}: timestamp precision loss: {time_diff}s")

        # User and organization fields
        if stored_record['organization_id'] != original_call.organization_id:
            errors.append(f"{record_name}: organization_id mismatch")
        
        if stored_record['user_id'] != original_call.user_id:
            errors.append(f"{record_name}: user_id mismatch")

        # Request fields
        if stored_record['uri'] != original_call.uri:
            errors.append(f"{record_name}: uri mismatch")
        
        if stored_record['method'] != original_call.method:
            errors.append(f"{record_name}: method mismatch")

        # Response fields
        if stored_record['status_code'] != original_call.status_code:
            errors.append(f"{record_name}: status_code mismatch")
        
        if stored_record['request_status'] != original_call.request_status:
            errors.append(f"{record_name}: request_status mismatch")

        # Performance fields (allow for None values)
        if original_call.run_time is not None and stored_record['run_time'] != original_call.run_time:
            errors.append(f"{record_name}: run_time mismatch")
        
        if original_call.cpu_time is not None and stored_record['cpu_time'] != original_call.cpu_time:
            errors.append(f"{record_name}: cpu_time mismatch")

        # Size fields
        if original_call.request_size is not None and stored_record['request_size'] != original_call.request_size:
            errors.append(f"{record_name}: request_size mismatch")
        
        if original_call.response_size is not None and stored_record['response_size'] != original_call.response_size:
            errors.append(f"{record_name}: response_size mismatch")

        # Optional fields (check only if not None in original)
        optional_fields = ['entity_name', 'client_ip', 'user_agent', 'session_key', 'login_key']
        for field in optional_fields:
            original_value = getattr(original_call, field, None)
            if original_value is not None and field in stored_record:
                if stored_record[field] != original_value:
                    errors.append(f"{record_name}: {field} mismatch")

        if errors:
            raise AssertionError(f"Field mapping validation failed for {record_name}: {'; '.join(errors)}")

    def get_database_schema_info(self, pool):
        """Get database schema information for validation"""
        # This would query the database to get column types, lengths, constraints
        # Implementation depends on specific database schema
        pass

    def validate_data_types(self, stored_record: Dict) -> List[str]:
        """Validate that stored data types match expectations"""
        errors = []
        
        # Numeric fields should be numeric
        numeric_fields = ['status_code', 'run_time', 'cpu_time', 'request_size', 'response_size']
        for field in numeric_fields:
            if field in stored_record and stored_record[field] is not None:
                if not isinstance(stored_record[field], (int, float)):
                    errors.append(f"Field {field} should be numeric, got {type(stored_record[field])}")

        # String fields should be strings
        string_fields = ['request_id', 'event_type', 'organization_id', 'user_id', 'uri', 'method']
        for field in string_fields:
            if field in stored_record and stored_record[field] is not None:
                if not isinstance(stored_record[field], str):
                    errors.append(f"Field {field} should be string, got {type(stored_record[field])}")

        # Timestamp should be datetime
        if 'timestamp' in stored_record and stored_record['timestamp'] is not None:
            if not isinstance(stored_record['timestamp'], datetime):
                errors.append(f"Field timestamp should be datetime, got {type(stored_record['timestamp'])}")

        return errors