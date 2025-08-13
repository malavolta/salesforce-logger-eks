"""
Comprehensive Data Integrity Validation Tests
Tests data consistency from Salesforce to PostgreSQL with edge cases
"""
import pytest
import asyncio
import asyncpg
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional
import hashlib
import json
from decimal import Decimal

from src.collector.event_log_parser import EventLogParser
from src.services.data_processor import DataProcessor
from src.models.api_call import ApiCall
from tests.fixtures.sample_data import create_sample_api_calls, create_performance_test_data


class TestDataIntegrity:
    """Comprehensive data integrity validation tests"""

    @pytest.fixture
    async def data_processor(self, test_env_vars, clean_database):
        """Create and initialize data processor for testing"""
        processor = DataProcessor()
        await processor.create_pool()
        await processor.ensure_database_schema()
        yield processor
        await processor.close()

    @pytest.fixture
    def integrity_validator(self):
        """Create data integrity validator"""
        return DataIntegrityValidator()

    @pytest.mark.asyncio
    async def test_exact_record_count_preservation(self, data_processor, integrity_validator):
        """Test that exact number of records are preserved through pipeline"""
        # Generate test data with known count
        input_records = create_sample_api_calls(1000, "INTEGRITY_TEST_001")
        
        # Process through pipeline
        run_id = await data_processor.start_processing_run({
            'test_type': 'integrity_record_count',
            'expected_records': len(input_records)
        })
        
        result = await data_processor.bulk_insert_api_calls(input_records, run_id)
        await data_processor.complete_processing_run(run_id, 'completed', 1, len(input_records), 0)
        
        # Validate exact count
        async with data_processor.pool.acquire() as conn:
            actual_count = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE processing_run_id = $1", run_id
            )
        
        assert actual_count == len(input_records), \
            f"Record count mismatch: expected {len(input_records)}, got {actual_count}"
        
        # Validate processing run metadata
        run_stats = await data_processor.get_processing_run_stats(run_id)
        assert run_stats['records_processed'] == len(input_records)

    @pytest.mark.asyncio
    async def test_data_transformation_accuracy(self, data_processor, integrity_validator):
        """Test that data transformations are accurate and preserve original values"""
        # Create test data with known values
        test_records = [
            ApiCall(
                request_id='TRANSFORM_TEST_001',
                event_log_id='ELF_TRANSFORM_001',
                event_type='RestApi',
                timestamp=datetime(2025, 8, 13, 12, 30, 45, 123456),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri='/services/data/v60.0/sobjects/Account/001XX000004DdNY',
                method='POST',
                status_code=201,
                request_status='S',
                run_time=1234,
                cpu_time=567,
                request_size=2048,
                response_size=4096,
                entity_name='Account',
                client_ip='192.168.1.100'
            )
        ]
        
        # Insert and retrieve
        run_id = await data_processor.start_processing_run({'test_type': 'transformation_accuracy'})
        await data_processor.bulk_insert_api_calls(test_records, run_id)
        
        # Retrieve and validate exact values
        async with data_processor.pool.acquire() as conn:
            retrieved = await conn.fetchrow(
                "SELECT * FROM api_calls WHERE request_id = $1", 'TRANSFORM_TEST_001'
            )
        
        original = test_records[0]
        
        # Validate all critical fields
        assert retrieved['request_id'] == original.request_id
        assert retrieved['event_type'] == original.event_type
        assert retrieved['organization_id'] == original.organization_id
        assert retrieved['user_id'] == original.user_id
        assert retrieved['uri'] == original.uri
        assert retrieved['method'] == original.method
        assert retrieved['status_code'] == original.status_code
        assert retrieved['run_time'] == original.run_time
        assert retrieved['cpu_time'] == original.cpu_time
        assert retrieved['request_size'] == original.request_size
        assert retrieved['response_size'] == original.response_size
        assert retrieved['entity_name'] == original.entity_name
        assert retrieved['client_ip'] == original.client_ip
        
        # Validate timestamp precision (PostgreSQL might truncate microseconds)
        time_diff = abs((retrieved['timestamp'] - original.timestamp).total_seconds())
        assert time_diff < 0.001, f"Timestamp precision loss: {time_diff}s difference"

    @pytest.mark.asyncio
    async def test_duplicate_handling(self, data_processor, integrity_validator):
        """Test proper handling of duplicate records"""
        # Create duplicate records
        base_record = ApiCall(
            request_id='DUPLICATE_TEST_001',
            event_log_id='ELF_DUP_001',
            event_type='RestApi',
            timestamp=datetime.utcnow(),
            organization_id='00D1U0000012Rk1',
            user_id='0051U0000042tPb',
            uri='/test/duplicate',
            method='GET',
            status_code=200
        )
        
        # Insert same record multiple times
        run_id = await data_processor.start_processing_run({'test_type': 'duplicate_handling'})
        
        # First insertion
        result1 = await data_processor.bulk_insert_api_calls([base_record], run_id)
        assert result1.success
        
        # Second insertion (should handle duplicate)
        result2 = await data_processor.bulk_insert_api_calls([base_record], run_id)
        
        # Verify only one record exists
        async with data_processor.pool.acquire() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE request_id = $1", 
                'DUPLICATE_TEST_001'
            )
        
        assert count == 1, f"Duplicate handling failed: found {count} records instead of 1"

    @pytest.mark.asyncio
    async def test_null_and_empty_value_handling(self, data_processor, integrity_validator):
        """Test handling of NULL and empty values"""
        # Create record with various NULL/empty scenarios
        test_record = ApiCall(
            request_id='NULL_TEST_001',
            event_log_id='ELF_NULL_001',
            event_type='RestApi',
            timestamp=datetime.utcnow(),
            organization_id='00D1U0000012Rk1',
            user_id=None,  # NULL value
            uri='',  # Empty string
            method='GET',
            status_code=None,  # NULL numeric
            request_status='',  # Empty status
            run_time=0,  # Zero value
            cpu_time=None,
            request_size=None,
            response_size=0,
            entity_name=None,
            client_ip=''
        )
        
        run_id = await data_processor.start_processing_run({'test_type': 'null_empty_handling'})
        result = await data_processor.bulk_insert_api_calls([test_record], run_id)
        
        # Should handle gracefully
        assert result.success, "Failed to handle NULL/empty values"
        
        # Verify stored values
        async with data_processor.pool.acquire() as conn:
            retrieved = await conn.fetchrow(
                "SELECT * FROM api_calls WHERE request_id = $1", 'NULL_TEST_001'
            )
        
        assert retrieved is not None
        assert retrieved['user_id'] is None
        assert retrieved['uri'] == ''
        assert retrieved['status_code'] is None
        assert retrieved['run_time'] == 0

    @pytest.mark.asyncio
    async def test_extreme_value_boundaries(self, data_processor, integrity_validator):
        """Test handling of extreme values at data type boundaries"""
        # Create record with boundary values
        extreme_record = ApiCall(
            request_id='EXTREME_TEST_001',
            event_log_id='ELF_EXTREME_001',
            event_type='RestApi',
            timestamp=datetime.min.replace(year=1900),  # Very old date
            organization_id='00D1U0000012Rk1',
            user_id='0051U0000042tPb',
            uri='/' + 'x' * 2000,  # Very long URI
            method='GET',
            status_code=999,  # High status code
            run_time=2147483647,  # Max 32-bit integer
            cpu_time=0,  # Minimum value
            request_size=999999999,  # Large size
            response_size=0,
            entity_name='x' * 255,  # Long entity name
            client_ip='255.255.255.255'  # Max IP
        )
        
        run_id = await data_processor.start_processing_run({'test_type': 'extreme_values'})
        result = await data_processor.bulk_insert_api_calls([extreme_record], run_id)
        
        # Should handle extreme values gracefully
        if result.success:
            # Verify values were stored correctly
            async with data_processor.pool.acquire() as conn:
                retrieved = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", 'EXTREME_TEST_001'
                )
            
            assert retrieved is not None
            assert retrieved['run_time'] == 2147483647
            assert len(retrieved['entity_name']) <= 255  # Should be truncated if necessary

    @pytest.mark.asyncio
    async def test_malformed_data_handling(self, data_processor, integrity_validator):
        """Test system behavior with malformed data"""
        parser = EventLogParser()
        
        # Test malformed CSV data
        malformed_csv_data = [
            # Missing columns
            "RestApi,20250813123215.543,54g3xYl1FXCgCBl7DXpdgF",
            # Invalid timestamp
            "RestApi,INVALID_DATE,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1",
            # Invalid numeric values
            "RestApi,20250813123215.543,54g3xYl1FXCgCBl7DXpdgF,00D1U0000012Rk1,0051U0000042tPb,NOT_A_NUMBER",
            # SQL injection attempt
            "RestApi,20250813123215.543,'; DROP TABLE api_calls; --,00D1U0000012Rk1"
        ]
        
        run_id = await data_processor.start_processing_run({'test_type': 'malformed_data'})
        processed_count = 0
        error_count = 0
        
        for malformed_line in malformed_csv_data:
            try:
                # Try to parse malformed data
                csv_content = "EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,RUN_TIME\n" + malformed_line
                api_calls = parser.parse_csv_content(csv_content, 'MALFORMED_ELF_001', 'RestApi')
                
                if api_calls:
                    result = await data_processor.bulk_insert_api_calls(api_calls, run_id)
                    if result.success:
                        processed_count += 1
                    else:
                        error_count += 1
                else:
                    error_count += 1
                    
            except Exception as e:
                error_count += 1
                # Should log error but not crash
                assert "DROP TABLE" not in str(e), "Potential SQL injection vulnerability"
        
        # System should handle errors gracefully
        assert error_count > 0, "System should detect malformed data"
        
        # Verify no harmful data was inserted
        async with data_processor.pool.acquire() as conn:
            injection_check = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE request_id LIKE '%DROP TABLE%'"
            )
            assert injection_check == 0, "SQL injection prevention failed"

    @pytest.mark.asyncio
    async def test_large_dataset_consistency(self, data_processor, integrity_validator):
        """Test data consistency with large datasets (100k+ records)"""
        # Generate large test dataset
        large_dataset = create_performance_test_data(100000)
        
        # Calculate checksum of input data
        input_checksum = integrity_validator.calculate_dataset_checksum(large_dataset)
        
        run_id = await data_processor.start_processing_run({
            'test_type': 'large_dataset_consistency',
            'input_checksum': input_checksum,
            'record_count': len(large_dataset)
        })
        
        # Process in batches to avoid memory issues
        batch_size = 5000
        total_processed = 0
        
        for i in range(0, len(large_dataset), batch_size):
            batch = large_dataset[i:i + batch_size]
            result = await data_processor.bulk_insert_api_calls(batch, run_id)
            assert result.success, f"Batch {i//batch_size + 1} failed to process"
            total_processed += len(batch)
        
        await data_processor.complete_processing_run(run_id, 'completed', 1, total_processed, 0)
        
        # Verify data consistency
        async with data_processor.pool.acquire() as conn:
            # Check record count
            stored_count = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE processing_run_id = $1", run_id
            )
            assert stored_count == len(large_dataset), \
                f"Large dataset count mismatch: expected {len(large_dataset)}, got {stored_count}"
            
            # Sample verification - check random records
            sample_indices = [0, len(large_dataset)//4, len(large_dataset)//2, 
                            3*len(large_dataset)//4, len(large_dataset)-1]
            
            for idx in sample_indices:
                original = large_dataset[idx]
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", original.request_id
                )
                assert stored is not None, f"Record {idx} not found in database"
                assert stored['event_type'] == original.event_type
                assert stored['organization_id'] == original.organization_id

    @pytest.mark.asyncio
    async def test_concurrent_insert_consistency(self, data_processor, integrity_validator):
        """Test data consistency under concurrent operations"""
        async def concurrent_insert(batch_id: int):
            """Insert batch of records concurrently"""
            batch_records = create_sample_api_calls(
                100, f"CONCURRENT_ELF_{batch_id:03d}"
            )
            
            # Update request IDs to be unique per batch
            for i, record in enumerate(batch_records):
                record.request_id = f"CONCURRENT_REQ_{batch_id:03d}_{i:03d}"
            
            run_id = await data_processor.start_processing_run({
                'test_type': 'concurrent_insert',
                'batch_id': batch_id
            })
            
            result = await data_processor.bulk_insert_api_calls(batch_records, run_id)
            return result.success, len(batch_records), batch_id
        
        # Run multiple concurrent inserts
        num_concurrent = 10
        tasks = [concurrent_insert(i) for i in range(num_concurrent)]
        results = await asyncio.gather(*tasks)
        
        # Verify all inserts succeeded
        total_expected = 0
        for success, count, batch_id in results:
            assert success, f"Concurrent insert batch {batch_id} failed"
            total_expected += count
        
        # Verify total record count
        async with data_processor.pool.acquire() as conn:
            actual_count = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE request_id LIKE 'CONCURRENT_REQ_%'"
            )
        
        assert actual_count == total_expected, \
            f"Concurrent insert consistency failed: expected {total_expected}, got {actual_count}"

    @pytest.mark.asyncio
    async def test_data_type_precision(self, data_processor, integrity_validator):
        """Test precision of different data types"""
        # Test timestamp precision
        precise_timestamp = datetime(2025, 8, 13, 12, 30, 45, 123456)
        
        # Test decimal precision
        test_record = ApiCall(
            request_id='PRECISION_TEST_001',
            event_log_id='ELF_PRECISION_001',
            event_type='RestApi',
            timestamp=precise_timestamp,
            organization_id='00D1U0000012Rk1',
            user_id='0051U0000042tPb',
            uri='/test/precision',
            method='GET',
            status_code=200,
            run_time=123456789,  # Large integer
            cpu_time=987654321,
            request_size=1024,
            response_size=2048
        )
        
        run_id = await data_processor.start_processing_run({'test_type': 'precision_test'})
        result = await data_processor.bulk_insert_api_calls([test_record], run_id)
        assert result.success
        
        # Retrieve and check precision
        async with data_processor.pool.acquire() as conn:
            retrieved = await conn.fetchrow(
                "SELECT * FROM api_calls WHERE request_id = $1", 'PRECISION_TEST_001'
            )
        
        # Check integer precision
        assert retrieved['run_time'] == 123456789
        assert retrieved['cpu_time'] == 987654321
        
        # Check timestamp precision (allow for minimal database rounding)
        time_diff = abs((retrieved['timestamp'] - precise_timestamp).total_seconds())
        assert time_diff < 0.001, f"Timestamp precision loss: {time_diff}s"


class DataIntegrityValidator:
    """Helper class for data integrity validation"""
    
    def calculate_dataset_checksum(self, dataset: List[ApiCall]) -> str:
        """Calculate checksum for a dataset"""
        # Create a deterministic string representation
        data_string = ""
        for record in sorted(dataset, key=lambda x: x.request_id):
            data_string += f"{record.request_id}|{record.event_type}|{record.timestamp}|{record.organization_id}"
        
        return hashlib.md5(data_string.encode()).hexdigest()
    
    def validate_record_consistency(self, original: ApiCall, retrieved: Dict[str, Any]) -> List[str]:
        """Validate consistency between original and retrieved record"""
        errors = []
        
        if retrieved['request_id'] != original.request_id:
            errors.append(f"request_id mismatch: {retrieved['request_id']} != {original.request_id}")
        
        if retrieved['event_type'] != original.event_type:
            errors.append(f"event_type mismatch: {retrieved['event_type']} != {original.event_type}")
        
        # Add more field validations as needed
        
        return errors
    
    def check_data_completeness(self, dataset: List[ApiCall]) -> Dict[str, Any]:
        """Check completeness of dataset"""
        stats = {
            'total_records': len(dataset),
            'null_fields': {},
            'empty_fields': {},
            'duplicate_ids': 0
        }
        
        # Check for duplicates
        request_ids = [record.request_id for record in dataset]
        stats['duplicate_ids'] = len(request_ids) - len(set(request_ids))
        
        # Check for null/empty fields
        for record in dataset:
            for field_name, field_value in record.__dict__.items():
                if field_value is None:
                    stats['null_fields'][field_name] = stats['null_fields'].get(field_name, 0) + 1
                elif isinstance(field_value, str) and field_value == '':
                    stats['empty_fields'][field_name] = stats['empty_fields'].get(field_name, 0) + 1
        
        return stats