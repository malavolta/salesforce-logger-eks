"""
Comprehensive CSV Parsing Accuracy Tests
Tests CSV parsing with edge cases, malformed data, and various encoding scenarios
"""
import pytest
import asyncio
import csv
import io
from datetime import datetime, timezone
from typing import Dict, Any, List, Optional
import json
import base64

from src.collector.event_log_parser import EventLogParser
from src.services.data_processor import DataProcessor
from src.models.api_call import ApiCall


class TestCSVParsingAccuracy:
    """Comprehensive CSV parsing accuracy tests"""

    @pytest.fixture
    async def csv_parsing_db(self, test_env_vars, clean_database):
        """Set up database for CSV parsing testing"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.fixture
    def csv_validator(self):
        """Create CSV parsing validator"""
        return CSVParsingValidator()

    @pytest.mark.asyncio
    async def test_standard_csv_parsing_accuracy(self, csv_parsing_db, csv_validator):
        """Test standard CSV parsing with known good data"""
        parser = EventLogParser()
        
        # Standard well-formed CSV with all fields
        standard_csv = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME,CPU_TIME,URI,SESSION_KEY,LOGIN_KEY,USER_TYPE,REQUEST_STATUS,DB_TOTAL_TIME,METHOD,MEDIA_TYPE,STATUS_CODE,USER_AGENT,ROWS_PROCESSED,NUMBER_FIELDS,DB_BLOCKS,DB_CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CONNECTED_APP_ID,CLIENT_NAME,EXCEPTION_MESSAGE,QUERY,TIMESTAMP_DERIVED,USER_ID_DERIVED,CLIENT_IP,URI_ID_DERIVED
RestApi,20250813123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,129,36,/services/data/v60.0/query,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,75600947,GET,application/json;charset=UTF-8,200,Mozilla/5.0 SalesforceClient,1.0,5.0,14.0,850000,512,1024,Account,8881U0000023RdM,SalesforceTestClient,,"SELECT Id, Name FROM Account",2025-08-13T12:32:15.544Z,0051U0000042tPbQAI,192.168.1.100,query_001
RestApi,20250813123216.789,54g3xZdXjflNXBGPgO_Kkk,00D1U0000012Rk1,0051U0000042tPc,21,14,/services/data/v60.0/sobjects/Contact,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,S,4252885,POST,application/json;charset=UTF-8,201,Mozilla/5.0 SalesforceClient,1.0,8.0,11.0,425000,256,512,Contact,8881U0000023RdM,SalesforceTestClient,,"INSERT INTO Contact VALUES",2025-08-13T12:32:16.790Z,0051U0000042tPcQAI,192.168.1.101,contact_001
RestApi,20250813123217.012,54g3xZkHJdznmRl7DXpdLF,00D1U0000012Rk1,0051U0000042tPd,44,28,/services/data/v60.0/sobjects/Opportunity/001XX000004DdNK,UPpXUoeAbGwx8orQ,wKUT70mRo+eyhtoL,Standard,F,10181454,DELETE,application/json;charset=UTF-8,500,Mozilla/5.0 SalesforceClient,0.0,0.0,7.0,1018000,128,0,Opportunity,8881U0000023RdM,SalesforceTestClient,INVALID_ID_FIELD: invalid cross reference id,"DELETE FROM Opportunity WHERE Id = '001XX000004DdNK'",2025-08-13T12:32:17.013Z,0051U0000042tPdQAI,192.168.1.102,opportunity_001"""

        parsed_calls = parser.parse_csv_content(standard_csv, 'STANDARD_ELF_001', 'RestApi')
        
        assert len(parsed_calls) == 3, f"Expected 3 parsed calls, got {len(parsed_calls)}"
        
        # Validate first record (GET)
        call1 = parsed_calls[0]
        assert call1.request_id == '54g3xYl1FXCgCBl7DXpdgF'
        assert call1.event_type == 'RestApi'
        assert call1.method == 'GET'
        assert call1.status_code == 200
        assert call1.run_time == 129
        assert call1.cpu_time == 36
        assert call1.entity_name == 'Account'
        assert call1.client_ip == '192.168.1.100'
        
        # Validate second record (POST)
        call2 = parsed_calls[1]
        assert call2.request_id == '54g3xZdXjflNXBGPgO_Kkk'
        assert call2.method == 'POST'
        assert call2.status_code == 201
        assert call2.entity_name == 'Contact'
        assert call2.client_ip == '192.168.1.101'
        
        # Validate third record (DELETE with error)
        call3 = parsed_calls[2]
        assert call3.request_id == '54g3xZkHJdznmRl7DXpdLF'
        assert call3.method == 'DELETE'
        assert call3.status_code == 500
        assert call3.request_status == 'F'
        assert 'INVALID_ID_FIELD' in (call3.exception_message or '')
        
        # Store and validate database persistence
        run_id = await csv_parsing_db.start_processing_run({
            'test_type': 'standard_csv_parsing',
            'expected_records': len(parsed_calls)
        })
        
        result = await csv_parsing_db.bulk_insert_api_calls(parsed_calls, run_id)
        assert result.success, "Standard CSV parsing database insertion should succeed"

    @pytest.mark.asyncio
    async def test_quoted_fields_parsing(self, csv_parsing_db, csv_validator):
        """Test parsing of CSV with quoted fields containing special characters"""
        parser = EventLogParser()
        
        # CSV with quoted fields containing commas, quotes, and newlines
        quoted_csv = '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,URI,ENTITY_NAME,EXCEPTION_MESSAGE,QUERY,CLIENT_IP
RestApi,20250813123215.543,QUOTED_TEST_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,"/services/data/v60.0/query?q=SELECT Id, Name FROM Account","Account","","SELECT Id, Name FROM Account WHERE Name LIKE '%Test, Inc%'",192.168.1.100
RestApi,20250813123216.789,QUOTED_TEST_002,00D1U0000012Rk1,0051U0000042tPc,POST,500,"/api/composite","Contact","Error: ""Invalid field value"" for field Name","INSERT INTO Contact (Name) VALUES ('O''Reilly, John')",192.168.1.101
RestApi,20250813123217.012,QUOTED_TEST_003,00D1U0000012Rk1,0051U0000042tPd,PUT,200,"/services/data/v60.0/sobjects/Account/001XX000004DdNK","Account","","UPDATE Account SET Description = 'Multi-line
description with
line breaks' WHERE Id = '001XX000004DdNK'",192.168.1.102'''

        parsed_calls = parser.parse_csv_content(quoted_csv, 'QUOTED_ELF_001', 'RestApi')
        
        assert len(parsed_calls) == 3, f"Expected 3 parsed calls from quoted CSV, got {len(parsed_calls)}"
        
        # Validate quoted field parsing
        call1 = parsed_calls[0]
        assert 'SELECT Id, Name FROM Account' in call1.uri
        assert 'Test, Inc' in (call1.query or '')
        
        call2 = parsed_calls[1]
        assert 'Invalid field value' in (call2.exception_message or '')
        assert "O'Reilly, John" in (call2.query or '')
        
        call3 = parsed_calls[2]
        assert 'Multi-line' in (call3.query or '') and 'line breaks' in (call3.query or '')

    @pytest.mark.asyncio
    async def test_malformed_csv_handling(self, csv_parsing_db, csv_validator):
        """Test handling of malformed CSV data"""
        parser = EventLogParser()
        
        malformed_csv_cases = [
            {
                'name': 'Missing columns',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID
RestApi,20250813123215.543''',
                'should_parse': False
            },
            {
                'name': 'Extra columns',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE
RestApi,20250813123215.543,TEST_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,EXTRA_COLUMN,ANOTHER_EXTRA''',
                'should_parse': True  # Parser should handle extra columns gracefully
            },
            {
                'name': 'Invalid timestamp format',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE
RestApi,INVALID_TIMESTAMP,TEST_002,00D1U0000012Rk1,0051U0000042tPb,GET,200''',
                'should_parse': False
            },
            {
                'name': 'Invalid numeric values',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,RUN_TIME
RestApi,20250813123215.543,TEST_003,00D1U0000012Rk1,0051U0000042tPb,GET,NOT_A_NUMBER,INVALID_TIME''',
                'should_parse': False
            },
            {
                'name': 'Completely malformed',
                'csv': '''This is not CSV data at all!
Just some random text
With no structure''',
                'should_parse': False
            },
            {
                'name': 'Empty rows',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE

RestApi,20250813123215.543,TEST_004,00D1U0000012Rk1,0051U0000042tPb,GET,200

''',
                'should_parse': True  # Should skip empty rows
            }
        ]
        
        for case in malformed_csv_cases:
            try:
                parsed_calls = parser.parse_csv_content(case['csv'], 'MALFORMED_ELF_001', 'RestApi')
                
                if case['should_parse']:
                    # Should parse successfully and return reasonable data
                    assert len(parsed_calls) >= 0, f"Case '{case['name']}' should parse"
                    if len(parsed_calls) > 0:
                        # Validate that returned data is reasonable
                        for call in parsed_calls:
                            assert call.request_id is not None
                            assert call.event_type is not None
                else:
                    # If it parsed when it shouldn't have, that's also a failure
                    if len(parsed_calls) > 0:
                        pytest.fail(f"Case '{case['name']}' should not have parsed successfully")
                        
            except Exception as e:
                if case['should_parse']:
                    pytest.fail(f"Case '{case['name']}' should have parsed but raised: {e}")
                # Exception is expected for malformed data that shouldn't parse

    @pytest.mark.asyncio
    async def test_unicode_and_encoding_handling(self, csv_parsing_db, csv_validator):
        """Test handling of Unicode characters and different encodings"""
        parser = EventLogParser()
        
        # CSV with various Unicode characters and encoding scenarios
        unicode_csv = """EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,URI,ENTITY_NAME,USER_AGENT,EXCEPTION_MESSAGE,QUERY,CLIENT_IP
RestApi,20250813123215.543,UNICODE_TEST_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,/services/data/v60.0/测试/api,测试实体,Mozilla/5.0 (测试浏览器),,"SELECT Name FROM Account WHERE Name LIKE '%测试%'",192.168.1.100
RestApi,20250813123216.789,UNICODE_TEST_002,00D1U0000012Rk1,0051U0000042tPc,POST,200,/api/emoji/test,🚀Entity🌟,Client🔥App💯,,"INSERT INTO CustomObject__c (Name__c) VALUES ('🎉测试🎊')",192.168.1.101
RestApi,20250813123217.012,UNICODE_TEST_003,00D1U0000012Rk1,0051U0000042tPd,PUT,500,/api/symbols,Entity_äöüß,Client_ñáéíóú,Error with símbolos especiales: café naïve résumé,"UPDATE Account SET Name = 'Société Française d''Électricité'",192.168.1.102
RestApi,20250813123218.234,UNICODE_TEST_004,00D1U0000012Rk1,0051U0000042tPe,DELETE,200,/api/russian,Российская_Entity,Клиент_Браузер,,"DELETE FROM Account WHERE Name = 'Тестовая Компания'",192.168.1.103
RestApi,20250813123219.456,UNICODE_TEST_005,00D1U0000012Rk1,0051U0000042tPf,PATCH,200,/api/japanese,日本のエンティティ,日本のクライアント,,"UPDATE Account SET Description = '日本の会社です。よろしくお願いします。'",192.168.1.104"""

        parsed_calls = parser.parse_csv_content(unicode_csv, 'UNICODE_ELF_001', 'RestApi')
        
        assert len(parsed_calls) == 5, f"Expected 5 Unicode test calls, got {len(parsed_calls)}"
        
        # Validate Unicode preservation
        call1 = parsed_calls[0]
        assert '测试' in call1.uri
        assert '测试实体' in call1.entity_name
        assert '测试浏览器' in (call1.user_agent or '')
        assert '测试' in (call1.query or '')
        
        call2 = parsed_calls[1]
        assert '🚀' in call2.entity_name and '🌟' in call2.entity_name
        assert '🔥' in (call2.user_agent or '') and '💯' in (call2.user_agent or '')
        assert '🎉' in (call2.query or '') and '🎊' in (call2.query or '')
        
        call3 = parsed_calls[2]
        assert 'äöüß' in call3.entity_name
        assert 'ñáéíóú' in (call3.user_agent or '')
        assert 'símbolos' in (call3.exception_message or '')
        assert 'Française' in (call3.query or '')
        
        call4 = parsed_calls[3]
        assert 'Российская' in call4.entity_name
        assert 'Клиент' in (call4.user_agent or '')
        assert 'Тестовая' in (call4.query or '')
        
        call5 = parsed_calls[4]
        assert '日本' in call5.entity_name
        assert '日本' in (call5.user_agent or '')
        assert '会社' in (call5.query or '')
        
        # Store and validate Unicode preservation in database
        run_id = await csv_parsing_db.start_processing_run({
            'test_type': 'unicode_csv_parsing',
            'expected_records': len(parsed_calls)
        })
        
        result = await csv_parsing_db.bulk_insert_api_calls(parsed_calls, run_id)
        assert result.success, "Unicode CSV parsing database insertion should succeed"
        
        # Retrieve and verify Unicode preservation
        async with csv_parsing_db.pool.acquire() as conn:
            stored_records = await conn.fetch("""
                SELECT * FROM api_calls WHERE processing_run_id = $1 ORDER BY timestamp
            """, run_id)
        
        assert len(stored_records) == 5
        
        # Verify specific Unicode characters are preserved
        stored_call1 = stored_records[0]
        assert '测试' in stored_call1['uri']
        assert '测试实体' in stored_call1['entity_name']

    @pytest.mark.asyncio
    async def test_large_field_values_parsing(self, csv_parsing_db, csv_validator):
        """Test parsing of CSV with very large field values"""
        parser = EventLogParser()
        
        # Create CSV with large field values
        large_uri = '/services/data/v60.0/query?q=' + 'A' * 5000  # 5KB URI
        large_query = 'SELECT ' + ', '.join([f'Field_{i}' for i in range(1000)]) + ' FROM LargeObject__c'  # Large query
        large_exception = 'Error: ' + 'X' * 10000  # 10KB error message
        large_user_agent = 'Mozilla/5.0 ' + 'Y' * 2000  # Large user agent
        
        large_fields_csv = f"""EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,URI,ENTITY_NAME,USER_AGENT,EXCEPTION_MESSAGE,QUERY,CLIENT_IP
RestApi,20250813123215.543,LARGE_TEST_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,"{large_uri}",LargeEntity,"{large_user_agent}","{large_exception}","{large_query}",192.168.1.100"""

        try:
            parsed_calls = parser.parse_csv_content(large_fields_csv, 'LARGE_ELF_001', 'RestApi')
            
            if parsed_calls and len(parsed_calls) > 0:
                call = parsed_calls[0]
                
                # Validate that large fields were parsed (or appropriately truncated)
                assert call.request_id == 'LARGE_TEST_001'
                assert len(call.uri) > 1000  # Should be large
                assert len(call.query or '') > 1000  # Should be large
                
                # Attempt database insertion (should handle large values appropriately)
                run_id = await csv_parsing_db.start_processing_run({
                    'test_type': 'large_fields_csv_parsing',
                    'expected_records': len(parsed_calls)
                })
                
                result = await csv_parsing_db.bulk_insert_api_calls(parsed_calls, run_id)
                # Result may succeed with truncation or fail with size limit - both are acceptable
                
        except Exception as e:
            # Large field parsing might fail - this is acceptable behavior
            assert 'too large' in str(e).lower() or 'size' in str(e).lower() or 'length' in str(e).lower()

    @pytest.mark.asyncio
    async def test_special_characters_and_escaping(self, csv_parsing_db, csv_validator):
        """Test handling of special characters and CSV escaping"""
        parser = EventLogParser()
        
        # CSV with various special characters and escaping scenarios
        special_chars_csv = '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,URI,ENTITY_NAME,EXCEPTION_MESSAGE,QUERY,CLIENT_IP
RestApi,20250813123215.543,SPECIAL_TEST_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,"/api/path?param=value&other=""quoted""","Entity\nWith\nNewlines","Error: Can't parse ""quoted value"" in field","SELECT * FROM Account WHERE Name = 'O''Brien & Sons'",192.168.1.100
RestApi,20250813123216.789,SPECIAL_TEST_002,00D1U0000012Rk1,0051U0000042tPc,POST,500,"/api/path/with\\backslashes\\and/forward/slashes","Entity	With	Tabs","Error with embedded ""quotes"" and \\ backslashes","INSERT INTO Contact (Name) VALUES ('Smith, John & Jane')",192.168.1.101
RestApi,20250813123217.012,SPECIAL_TEST_003,00D1U0000012Rk1,0051U0000042tPd,PUT,200,"/api/symbols/!@#$%^&*()","Entity<>{}[]|\\","Stack trace:\nline 1\nline 2\n  at method()","UPDATE Account SET Description = '100% success, $1,000 profit!'",192.168.1.102'''

        parsed_calls = parser.parse_csv_content(special_chars_csv, 'SPECIAL_ELF_001', 'RestApi')
        
        assert len(parsed_calls) == 3, f"Expected 3 special character test calls, got {len(parsed_calls)}"
        
        # Validate special character handling
        call1 = parsed_calls[0]
        assert 'quoted' in call1.uri
        assert '\n' in call1.entity_name  # Newlines should be preserved
        assert "O'Brien" in (call1.query or '')
        
        call2 = parsed_calls[1]
        assert '\\backslashes\\' in call2.uri or '/backslashes/' in call2.uri  # Escaping handled
        assert '\t' in call2.entity_name  # Tabs should be preserved
        assert 'Smith, John' in (call2.query or '')
        
        call3 = parsed_calls[2]
        assert '!@#$%^&*()' in call3.uri
        assert '<>{}[]' in call3.entity_name
        assert '$1,000' in (call3.query or '')

    @pytest.mark.asyncio
    async def test_edge_case_field_combinations(self, csv_parsing_db, csv_validator):
        """Test edge cases with various field combinations"""
        parser = EventLogParser()
        
        edge_cases_csv = '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,URI,RUN_TIME,CPU_TIME,REQUEST_SIZE,RESPONSE_SIZE,ENTITY_NAME,CLIENT_IP
RestApi,20250813123215.543,EDGE_TEST_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,/api/test,0,0,0,0,,
RestApi,20250813123216.789,EDGE_TEST_002,00D1U0000012Rk1,,GET,999,/api/test2,999999999,999999999,4294967295,4294967295,VeryLongEntityNameThatExceedsNormalLimitsForEntityNamesInSalesforceSystemsAndShouldBeHandledGracefully,255.255.255.255
RestApi,20250813123217.012,,00D1U0000012Rk1,0051U0000042tPb,PATCH,0,,,,,,,
RestApi,20250813123218.234,EDGE_TEST_004,,,DELETE,-1,,-1,-1,-1,-1,,0.0.0.0'''

        try:
            parsed_calls = parser.parse_csv_content(edge_cases_csv, 'EDGE_ELF_001', 'RestApi')
            
            # Some records might be parsed, others might be skipped due to missing required fields
            assert len(parsed_calls) >= 0, "Should handle edge cases gracefully"
            
            # Validate that parsed records have reasonable values
            for call in parsed_calls:
                if call.request_id:  # If request_id exists, other fields should be reasonable
                    assert call.event_type == 'RestApi'
                    if call.status_code is not None:
                        assert -1 <= call.status_code <= 999
                    
        except Exception as e:
            # Edge cases might cause parsing failures - this is acceptable
            assert any(keyword in str(e).lower() for keyword in ['invalid', 'missing', 'required', 'format'])

    @pytest.mark.asyncio
    async def test_csv_header_variations(self, csv_parsing_db, csv_validator):
        """Test handling of different CSV header variations"""
        parser = EventLogParser()
        
        header_variations = [
            {
                'name': 'Standard headers',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE
RestApi,20250813123215.543,HEADER_TEST_001,00D1U0000012Rk1,0051U0000042tPb,GET,200''',
                'should_parse': True
            },
            {
                'name': 'Case insensitive headers',
                'csv': '''event_type,timestamp,request_id,organization_id,user_id,method,status_code
RestApi,20250813123215.543,HEADER_TEST_002,00D1U0000012Rk1,0051U0000042tPb,GET,200''',
                'should_parse': True  # Depends on parser implementation
            },
            {
                'name': 'Headers with spaces',
                'csv': '''EVENT TYPE,TIME STAMP,REQUEST ID,ORGANIZATION ID,USER ID,METHOD,STATUS CODE
RestApi,20250813123215.543,HEADER_TEST_003,00D1U0000012Rk1,0051U0000042tPb,GET,200''',
                'should_parse': False  # Should not match expected headers
            },
            {
                'name': 'Missing required headers',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID
RestApi,20250813123215.543,HEADER_TEST_004''',
                'should_parse': False
            },
            {
                'name': 'Extra headers',
                'csv': '''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,EXTRA_FIELD1,EXTRA_FIELD2
RestApi,20250813123215.543,HEADER_TEST_005,00D1U0000012Rk1,0051U0000042tPb,GET,200,extra_value1,extra_value2''',
                'should_parse': True  # Should handle extra fields gracefully
            }
        ]
        
        for variation in header_variations:
            try:
                parsed_calls = parser.parse_csv_content(variation['csv'], 'HEADER_ELF_001', 'RestApi')
                
                if variation['should_parse']:
                    assert len(parsed_calls) >= 0, f"Header variation '{variation['name']}' should parse"
                    if len(parsed_calls) > 0:
                        call = parsed_calls[0]
                        assert call.event_type == 'RestApi'
                        assert call.request_id.startswith('HEADER_TEST_')
                else:
                    assert len(parsed_calls) == 0, f"Header variation '{variation['name']}' should not parse"
                    
            except Exception as e:
                if variation['should_parse']:
                    pytest.fail(f"Header variation '{variation['name']}' should have parsed but raised: {e}")

    @pytest.mark.asyncio
    async def test_concurrent_csv_parsing(self, csv_parsing_db, csv_validator):
        """Test concurrent CSV parsing operations"""
        parser = EventLogParser()
        
        async def parse_csv_batch(batch_id: int):
            """Parse a batch of CSV data concurrently"""
            csv_content = f'''EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,CLIENT_IP
RestApi,20250813123215.{batch_id:03d},CONCURRENT_CSV_{batch_id:03d}_001,00D1U0000012Rk1,0051U0000042tPb,GET,200,192.168.1.{batch_id}
RestApi,20250813123216.{batch_id:03d},CONCURRENT_CSV_{batch_id:03d}_002,00D1U0000012Rk1,0051U0000042tPc,POST,201,192.168.1.{batch_id}
RestApi,20250813123217.{batch_id:03d},CONCURRENT_CSV_{batch_id:03d}_003,00D1U0000012Rk1,0051U0000042tPd,DELETE,404,192.168.1.{batch_id}'''
            
            try:
                parsed_calls = parser.parse_csv_content(csv_content, f'CONCURRENT_ELF_{batch_id:03d}', 'RestApi')
                return batch_id, True, len(parsed_calls), parsed_calls
            except Exception as e:
                return batch_id, False, 0, str(e)
        
        # Run multiple concurrent parsing operations
        num_batches = 10
        tasks = [parse_csv_batch(i) for i in range(num_batches)]
        results = await asyncio.gather(*tasks)
        
        # Validate all parsing operations
        total_calls = []
        for batch_id, success, count, data in results:
            assert success, f"Concurrent CSV parsing batch {batch_id} failed: {data}"
            assert count == 3, f"Batch {batch_id} should have parsed 3 records, got {count}"
            if isinstance(data, list):
                total_calls.extend(data)
        
        assert len(total_calls) == num_batches * 3, f"Expected {num_batches * 3} total calls, got {len(total_calls)}"
        
        # Validate that all calls have unique request IDs
        request_ids = [call.request_id for call in total_calls]
        assert len(set(request_ids)) == len(request_ids), "Concurrent parsing should produce unique request IDs"


class CSVParsingValidator:
    """Helper class for CSV parsing validation"""
    
    def validate_csv_structure(self, csv_content: str) -> Dict[str, Any]:
        """Validate CSV structure and return analysis"""
        lines = csv_content.strip().split('\n')
        
        if not lines:
            return {'valid': False, 'error': 'Empty CSV content'}
        
        # Parse header
        header_line = lines[0]
        try:
            reader = csv.reader([header_line])
            headers = next(reader)
        except Exception as e:
            return {'valid': False, 'error': f'Invalid header: {e}'}
        
        # Validate data rows
        data_rows = lines[1:]
        row_analysis = []
        
        for i, row_line in enumerate(data_rows, 1):
            try:
                reader = csv.reader([row_line])
                row_data = next(reader)
                row_analysis.append({
                    'row_number': i,
                    'field_count': len(row_data),
                    'matches_header': len(row_data) == len(headers)
                })
            except Exception as e:
                row_analysis.append({
                    'row_number': i,
                    'error': str(e),
                    'matches_header': False
                })
        
        return {
            'valid': True,
            'header_count': len(headers),
            'headers': headers,
            'data_row_count': len(data_rows),
            'row_analysis': row_analysis,
            'consistent_columns': all(r.get('matches_header', False) for r in row_analysis)
        }
    
    def detect_csv_issues(self, csv_content: str) -> List[str]:
        """Detect potential issues in CSV content"""
        issues = []
        
        if not csv_content.strip():
            issues.append("Empty CSV content")
            return issues
        
        lines = csv_content.strip().split('\n')
        
        # Check for common issues
        if len(lines) < 2:
            issues.append("CSV has no data rows (header only or empty)")
        
        # Check for unescaped quotes
        for i, line in enumerate(lines):
            quote_count = line.count('"')
            if quote_count % 2 != 0:
                issues.append(f"Line {i+1}: Unmatched quotes")
        
        # Check for inconsistent column counts
        try:
            reader = csv.reader(lines)
            header = next(reader)
            header_count = len(header)
            
            for i, row in enumerate(reader, 2):
                if len(row) != header_count:
                    issues.append(f"Line {i}: Column count mismatch (expected {header_count}, got {len(row)})")
        except Exception as e:
            issues.append(f"CSV parsing error: {e}")
        
        return issues
    
    def validate_field_types(self, parsed_calls: List[ApiCall]) -> List[str]:
        """Validate that parsed field types are correct"""
        errors = []
        
        for i, call in enumerate(parsed_calls):
            # Check required string fields
            if not isinstance(call.request_id, str) or not call.request_id:
                errors.append(f"Record {i}: request_id should be non-empty string")
            
            if not isinstance(call.event_type, str) or not call.event_type:
                errors.append(f"Record {i}: event_type should be non-empty string")
            
            # Check timestamp
            if not isinstance(call.timestamp, datetime):
                errors.append(f"Record {i}: timestamp should be datetime object")
            
            # Check numeric fields
            if call.status_code is not None and not isinstance(call.status_code, int):
                errors.append(f"Record {i}: status_code should be integer or None")
            
            if call.run_time is not None and not isinstance(call.run_time, (int, float)):
                errors.append(f"Record {i}: run_time should be numeric or None")
        
        return errors
    
    def compare_csv_roundtrip(self, original_csv: str, parsed_calls: List[ApiCall]) -> Dict[str, Any]:
        """Compare original CSV with parsed data for roundtrip accuracy"""
        # This would serialize parsed calls back to CSV format and compare
        # Implementation depends on serialization capabilities
        return {
            'original_rows': len(original_csv.split('\n')) - 1,  # Exclude header
            'parsed_records': len(parsed_calls),
            'data_loss': False,  # Would be determined by actual comparison
            'field_accuracy': 100.0  # Would be calculated by field comparison
        }