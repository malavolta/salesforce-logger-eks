"""
Comprehensive Timezone and Timestamp Validation Tests
Tests timezone handling, timestamp precision, and temporal data integrity
"""
import pytest
import asyncio
import asyncpg
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional
import pytz
from zoneinfo import ZoneInfo
import calendar
import time

from src.collector.event_log_parser import EventLogParser
from src.services.data_processor import DataProcessor
from src.models.api_call import ApiCall


class TestTimezoneTimestampValidation:
    """Comprehensive timezone and timestamp validation tests"""

    @pytest.fixture
    async def timestamp_validation_db(self, test_env_vars, clean_database):
        """Set up database for timestamp validation testing"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.fixture
    def timestamp_validator(self):
        """Create timestamp validation helper"""
        return TimestampValidator()

    @pytest.mark.asyncio
    async def test_salesforce_timestamp_format_parsing(self, timestamp_validation_db, timestamp_validator):
        """Test parsing of various Salesforce timestamp formats"""
        # Test different Salesforce timestamp formats found in EventLog files
        timestamp_formats = [
            {
                'format': 'Standard Salesforce format',
                'csv_timestamp': '20250813123215.543',
                'expected_dt': datetime(2025, 8, 13, 12, 32, 15, 543000, timezone.utc)
            },
            {
                'format': 'High precision microseconds',
                'csv_timestamp': '20250813123215.123456',
                'expected_dt': datetime(2025, 8, 13, 12, 32, 15, 123456, timezone.utc)
            },
            {
                'format': 'No fractional seconds',
                'csv_timestamp': '20250813123215',
                'expected_dt': datetime(2025, 8, 13, 12, 32, 15, 0, timezone.utc)
            },
            {
                'format': 'Minimal fractional precision',
                'csv_timestamp': '20250813123215.1',
                'expected_dt': datetime(2025, 8, 13, 12, 32, 15, 100000, timezone.utc)
            },
            {
                'format': 'Edge case - midnight',
                'csv_timestamp': '20250813000000.000',
                'expected_dt': datetime(2025, 8, 13, 0, 0, 0, 0, timezone.utc)
            },
            {
                'format': 'Edge case - end of day',
                'csv_timestamp': '20250813235959.999',
                'expected_dt': datetime(2025, 8, 13, 23, 59, 59, 999000, timezone.utc)
            }
        ]

        parser = EventLogParser()

        for i, test_case in enumerate(timestamp_formats):
            # Create CSV with specific timestamp format
            csv_content = f"""EVENT_TYPE,TIMESTAMP,REQUEST_ID,ORGANIZATION_ID,USER_ID,METHOD,STATUS_CODE,URI
RestApi,{test_case['csv_timestamp']},TIMESTAMP_TEST_{i:03d},00D1U0000012Rk1,0051U0000042tPb,GET,200,/test/timestamp"""

            # Parse CSV
            parsed_calls = parser.parse_csv_content(
                csv_content, f'TIMESTAMP_ELF_{i:03d}', 'RestApi'
            )

            assert len(parsed_calls) == 1, f"Should parse one record for format: {test_case['format']}"
            
            parsed_call = parsed_calls[0]
            expected_timestamp = test_case['expected_dt']

            # Validate parsed timestamp
            time_diff = abs((parsed_call.timestamp - expected_timestamp).total_seconds())
            assert time_diff < 0.001, \
                f"Timestamp parsing failed for {test_case['format']}: " \
                f"expected {expected_timestamp}, got {parsed_call.timestamp}, diff: {time_diff}s"

            # Store in database and validate persistence
            run_id = await timestamp_validation_db.start_processing_run({
                'test_type': 'timestamp_parsing',
                'format': test_case['format'],
                'original_csv_timestamp': test_case['csv_timestamp']
            })

            result = await timestamp_validation_db.bulk_insert_api_calls(parsed_calls, run_id)
            assert result.success, f"Database insertion failed for format: {test_case['format']}"

            # Retrieve and validate database storage
            async with timestamp_validation_db.pool.acquire() as conn:
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", f'TIMESTAMP_TEST_{i:03d}'
                )

            assert stored is not None
            stored_timestamp = stored['timestamp']

            # Validate database timestamp precision
            db_time_diff = abs((stored_timestamp - expected_timestamp).total_seconds())
            assert db_time_diff < 0.001, \
                f"Database timestamp precision lost for {test_case['format']}: " \
                f"expected {expected_timestamp}, stored {stored_timestamp}, diff: {db_time_diff}s"

    @pytest.mark.asyncio
    async def test_timezone_conversion_accuracy(self, timestamp_validation_db, timestamp_validator):
        """Test timezone conversion accuracy and UTC normalization"""
        # Test various timezone scenarios
        timezone_test_cases = [
            {
                'name': 'UTC timezone',
                'input_tz': timezone.utc,
                'local_time': datetime(2025, 8, 13, 12, 30, 45, 123456),
                'expected_utc': datetime(2025, 8, 13, 12, 30, 45, 123456, timezone.utc)
            },
            {
                'name': 'US Eastern Standard Time',
                'input_tz': ZoneInfo('America/New_York'),
                'local_time': datetime(2025, 1, 15, 12, 30, 45, 123456),  # Winter time
                'expected_utc': datetime(2025, 1, 15, 17, 30, 45, 123456, timezone.utc)
            },
            {
                'name': 'US Eastern Daylight Time',
                'input_tz': ZoneInfo('America/New_York'),
                'local_time': datetime(2025, 8, 13, 12, 30, 45, 123456),  # Summer time
                'expected_utc': datetime(2025, 8, 13, 16, 30, 45, 123456, timezone.utc)
            },
            {
                'name': 'Tokyo timezone',
                'input_tz': ZoneInfo('Asia/Tokyo'),
                'local_time': datetime(2025, 8, 13, 21, 30, 45, 123456),
                'expected_utc': datetime(2025, 8, 13, 12, 30, 45, 123456, timezone.utc)
            },
            {
                'name': 'London timezone (BST)',
                'input_tz': ZoneInfo('Europe/London'),
                'local_time': datetime(2025, 8, 13, 13, 30, 45, 123456),  # Summer time
                'expected_utc': datetime(2025, 8, 13, 12, 30, 45, 123456, timezone.utc)
            },
            {
                'name': 'London timezone (GMT)',
                'input_tz': ZoneInfo('Europe/London'),
                'local_time': datetime(2025, 1, 15, 12, 30, 45, 123456),  # Winter time
                'expected_utc': datetime(2025, 1, 15, 12, 30, 45, 123456, timezone.utc)
            }
        ]

        for i, test_case in enumerate(timezone_test_cases):
            # Create timestamp with specific timezone
            local_dt = test_case['local_time'].replace(tzinfo=test_case['input_tz'])
            
            # Convert to UTC (this simulates what the system should do)
            utc_dt = local_dt.astimezone(timezone.utc).replace(tzinfo=timezone.utc)

            timezone_call = ApiCall(
                request_id=f'TIMEZONE_TEST_{i:03d}',
                event_log_id='TIMEZONE_ELF_001',
                event_type='RestApi',
                timestamp=utc_dt,  # System should always store UTC
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri=f'/test/timezone/{i}',
                method='GET',
                status_code=200,
                request_status='S',
                client_ip='192.168.1.100'
            )

            run_id = await timestamp_validation_db.start_processing_run({
                'test_type': 'timezone_conversion',
                'timezone_name': test_case['name'],
                'original_local_time': test_case['local_time'].isoformat(),
                'expected_utc_time': test_case['expected_utc'].isoformat()
            })

            result = await timestamp_validation_db.bulk_insert_api_calls([timezone_call], run_id)
            assert result.success, f"Timezone test failed for {test_case['name']}"

            # Retrieve and validate UTC storage
            async with timestamp_validation_db.pool.acquire() as conn:
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", f'TIMEZONE_TEST_{i:03d}'
                )

            assert stored is not None
            stored_timestamp = stored['timestamp']

            # Validate UTC conversion accuracy
            expected_utc = test_case['expected_utc']
            time_diff = abs((stored_timestamp - expected_utc).total_seconds())
            assert time_diff < 0.001, \
                f"Timezone conversion failed for {test_case['name']}: " \
                f"expected {expected_utc}, got {stored_timestamp}, diff: {time_diff}s"

    @pytest.mark.asyncio
    async def test_daylight_saving_time_transitions(self, timestamp_validation_db, timestamp_validator):
        """Test handling of Daylight Saving Time transitions"""
        # Test timestamps around DST transitions
        dst_transition_cases = [
            {
                'name': 'Spring forward (US)',
                'timezone': ZoneInfo('America/New_York'),
                'before_transition': datetime(2025, 3, 9, 1, 30, 0),  # 1:30 AM before spring forward
                'after_transition': datetime(2025, 3, 9, 3, 30, 0),   # 3:30 AM after spring forward
                'expected_diff_hours': 1  # Only 1 hour difference due to DST
            },
            {
                'name': 'Fall back (US)',
                'timezone': ZoneInfo('America/New_York'),
                'before_transition': datetime(2025, 11, 2, 1, 30, 0),  # 1:30 AM before fall back
                'after_transition': datetime(2025, 11, 2, 1, 30, 0),   # 1:30 AM after fall back (ambiguous)
                'expected_diff_hours': 0  # Same local time, but different UTC
            },
            {
                'name': 'Spring forward (Europe)',
                'timezone': ZoneInfo('Europe/London'),
                'before_transition': datetime(2025, 3, 30, 0, 30, 0),  # 0:30 AM before spring forward
                'after_transition': datetime(2025, 3, 30, 2, 30, 0),   # 2:30 AM after spring forward
                'expected_diff_hours': 1
            }
        ]

        for i, dst_case in enumerate(dst_transition_cases):
            tz = dst_case['timezone']
            
            # Create timestamps before and after DST transition
            before_local = dst_case['before_transition'].replace(tzinfo=tz)
            after_local = dst_case['after_transition'].replace(tzinfo=tz)
            
            # Convert to UTC
            before_utc = before_local.astimezone(timezone.utc).replace(tzinfo=timezone.utc)
            after_utc = after_local.astimezone(timezone.utc).replace(tzinfo=timezone.utc)

            # Create test records
            dst_calls = [
                ApiCall(
                    request_id=f'DST_BEFORE_{i:03d}',
                    event_log_id='DST_ELF_001',
                    event_type='RestApi',
                    timestamp=before_utc,
                    organization_id='00D1U0000012Rk1',
                    user_id='0051U0000042tPb',
                    uri=f'/test/dst/before/{i}',
                    method='GET',
                    status_code=200,
                    client_ip='192.168.1.100'
                ),
                ApiCall(
                    request_id=f'DST_AFTER_{i:03d}',
                    event_log_id='DST_ELF_001',
                    event_type='RestApi',
                    timestamp=after_utc,
                    organization_id='00D1U0000012Rk1',
                    user_id='0051U0000042tPb',
                    uri=f'/test/dst/after/{i}',
                    method='GET',
                    status_code=200,
                    client_ip='192.168.1.100'
                )
            ]

            run_id = await timestamp_validation_db.start_processing_run({
                'test_type': 'dst_transition',
                'dst_case': dst_case['name'],
                'timezone': str(tz),
                'before_local': dst_case['before_transition'].isoformat(),
                'after_local': dst_case['after_transition'].isoformat()
            })

            result = await timestamp_validation_db.bulk_insert_api_calls(dst_calls, run_id)
            assert result.success, f"DST test failed for {dst_case['name']}"

            # Retrieve and validate DST handling
            async with timestamp_validation_db.pool.acquire() as conn:
                before_stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", f'DST_BEFORE_{i:03d}'
                )
                after_stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", f'DST_AFTER_{i:03d}'
                )

            assert before_stored is not None and after_stored is not None

            # Validate that UTC timestamps are stored correctly
            before_stored_utc = before_stored['timestamp']
            after_stored_utc = after_stored['timestamp']

            # Verify UTC conversion is correct
            assert abs((before_stored_utc - before_utc).total_seconds()) < 0.001
            assert abs((after_stored_utc - after_utc).total_seconds()) < 0.001

    @pytest.mark.asyncio
    async def test_timestamp_precision_boundaries(self, timestamp_validation_db, timestamp_validator):
        """Test timestamp precision at various boundaries"""
        precision_test_cases = [
            {
                'name': 'Maximum microsecond precision',
                'timestamp': datetime(2025, 8, 13, 12, 30, 45, 999999, timezone.utc),
                'expected_precision': 'microsecond'
            },
            {
                'name': 'Millisecond precision',
                'timestamp': datetime(2025, 8, 13, 12, 30, 45, 123000, timezone.utc),
                'expected_precision': 'millisecond'
            },
            {
                'name': 'Second precision',
                'timestamp': datetime(2025, 8, 13, 12, 30, 45, 0, timezone.utc),
                'expected_precision': 'second'
            },
            {
                'name': 'Unix epoch start',
                'timestamp': datetime(1970, 1, 1, 0, 0, 0, 0, timezone.utc),
                'expected_precision': 'second'
            },
            {
                'name': 'Y2038 approach',
                'timestamp': datetime(2038, 1, 19, 3, 14, 7, 999999, timezone.utc),
                'expected_precision': 'microsecond'
            },
            {
                'name': 'Far future',
                'timestamp': datetime(2099, 12, 31, 23, 59, 59, 999999, timezone.utc),
                'expected_precision': 'microsecond'
            }
        ]

        for i, test_case in enumerate(precision_test_cases):
            precision_call = ApiCall(
                request_id=f'PRECISION_{i:03d}',
                event_log_id='PRECISION_ELF_001',
                event_type='RestApi',
                timestamp=test_case['timestamp'],
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri=f'/test/precision/{i}',
                method='GET',
                status_code=200,
                client_ip='192.168.1.100'
            )

            run_id = await timestamp_validation_db.start_processing_run({
                'test_type': 'precision_boundary',
                'precision_case': test_case['name'],
                'original_timestamp': test_case['timestamp'].isoformat(),
                'expected_precision': test_case['expected_precision']
            })

            result = await timestamp_validation_db.bulk_insert_api_calls([precision_call], run_id)
            assert result.success, f"Precision test failed for {test_case['name']}"

            # Retrieve and validate precision preservation
            async with timestamp_validation_db.pool.acquire() as conn:
                stored = await conn.fetchrow(
                    "SELECT * FROM api_calls WHERE request_id = $1", f'PRECISION_{i:03d}'
                )

            assert stored is not None
            stored_timestamp = stored['timestamp']
            original_timestamp = test_case['timestamp']

            # Calculate precision loss
            time_diff = abs((stored_timestamp - original_timestamp).total_seconds())
            
            if test_case['expected_precision'] == 'microsecond':
                max_allowed_diff = 0.000001  # 1 microsecond
            elif test_case['expected_precision'] == 'millisecond':
                max_allowed_diff = 0.001     # 1 millisecond
            else:
                max_allowed_diff = 1.0       # 1 second

            assert time_diff <= max_allowed_diff, \
                f"Precision loss too high for {test_case['name']}: " \
                f"expected <= {max_allowed_diff}s, got {time_diff}s"

    @pytest.mark.asyncio
    async def test_timestamp_ordering_consistency(self, timestamp_validation_db, timestamp_validator):
        """Test that timestamp ordering is preserved correctly"""
        # Create a sequence of timestamps with microsecond differences
        base_time = datetime(2025, 8, 13, 12, 30, 45, 0, timezone.utc)
        ordered_timestamps = [
            base_time + timedelta(microseconds=i * 100) for i in range(100)
        ]

        # Create records with ordered timestamps
        ordered_calls = []
        for i, ts in enumerate(ordered_timestamps):
            call = ApiCall(
                request_id=f'ORDER_TEST_{i:04d}',
                event_log_id='ORDER_ELF_001',
                event_type='RestApi',
                timestamp=ts,
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri=f'/test/order/{i}',
                method='GET',
                status_code=200,
                client_ip='192.168.1.100'
            )
            ordered_calls.append(call)

        # Insert in random order to test database ordering
        import random
        shuffled_calls = ordered_calls.copy()
        random.shuffle(shuffled_calls)

        run_id = await timestamp_validation_db.start_processing_run({
            'test_type': 'timestamp_ordering',
            'record_count': len(ordered_calls),
            'microsecond_interval': 100
        })

        # Insert in batches to simulate real-world scenario
        batch_size = 20
        for i in range(0, len(shuffled_calls), batch_size):
            batch = shuffled_calls[i:i + batch_size]
            result = await timestamp_validation_db.bulk_insert_api_calls(batch, run_id)
            assert result.success, f"Batch {i // batch_size} insertion failed"

        # Retrieve records ordered by timestamp
        async with timestamp_validation_db.pool.acquire() as conn:
            retrieved_records = await conn.fetch("""
                SELECT request_id, timestamp FROM api_calls 
                WHERE processing_run_id = $1 
                ORDER BY timestamp ASC
            """, run_id)

        assert len(retrieved_records) == len(ordered_calls)

        # Validate that ordering is preserved
        for i in range(len(retrieved_records)):
            expected_request_id = f'ORDER_TEST_{i:04d}'
            actual_request_id = retrieved_records[i]['request_id']
            
            assert actual_request_id == expected_request_id, \
                f"Timestamp ordering failed at position {i}: " \
                f"expected {expected_request_id}, got {actual_request_id}"

        # Validate that timestamps are in ascending order
        for i in range(1, len(retrieved_records)):
            prev_ts = retrieved_records[i-1]['timestamp']
            curr_ts = retrieved_records[i]['timestamp']
            
            assert curr_ts >= prev_ts, \
                f"Timestamp ordering violation at position {i}: " \
                f"{prev_ts} should be <= {curr_ts}"

    @pytest.mark.asyncio
    async def test_concurrent_timestamp_handling(self, timestamp_validation_db, timestamp_validator):
        """Test timestamp handling under concurrent operations"""
        async def create_timestamped_batch(batch_id: int):
            """Create a batch of records with precise timestamps"""
            base_time = datetime(2025, 8, 13, 12, 30, 45, 0, timezone.utc)
            batch_calls = []
            
            for i in range(10):
                # Create timestamps with batch-specific offset
                ts = base_time + timedelta(milliseconds=batch_id * 100 + i * 10)
                
                call = ApiCall(
                    request_id=f'CONCURRENT_{batch_id:03d}_{i:03d}',
                    event_log_id=f'CONCURRENT_ELF_{batch_id:03d}',
                    event_type='RestApi',
                    timestamp=ts,
                    organization_id='00D1U0000012Rk1',
                    user_id='0051U0000042tPb',
                    uri=f'/test/concurrent/{batch_id}/{i}',
                    method='GET',
                    status_code=200,
                    client_ip='192.168.1.100'
                )
                batch_calls.append(call)
            
            # Insert batch
            run_id = await timestamp_validation_db.start_processing_run({
                'test_type': 'concurrent_timestamp',
                'batch_id': batch_id,
                'batch_size': len(batch_calls)
            })
            
            result = await timestamp_validation_db.bulk_insert_api_calls(batch_calls, run_id)
            return batch_id, result.success, len(batch_calls)

        # Run multiple concurrent batches
        num_batches = 5
        tasks = [create_timestamped_batch(i) for i in range(num_batches)]
        results = await asyncio.gather(*tasks)

        # Verify all batches succeeded
        total_expected = 0
        for batch_id, success, count in results:
            assert success, f"Concurrent batch {batch_id} failed"
            total_expected += count

        # Verify all records were inserted with correct timestamps
        async with timestamp_validation_db.pool.acquire() as conn:
            all_records = await conn.fetch("""
                SELECT request_id, timestamp FROM api_calls 
                WHERE request_id LIKE 'CONCURRENT_%' 
                ORDER BY timestamp ASC
            """)

        assert len(all_records) == total_expected, \
            f"Expected {total_expected} concurrent records, got {len(all_records)}"

        # Verify timestamp consistency across concurrent operations
        for i in range(1, len(all_records)):
            prev_ts = all_records[i-1]['timestamp']
            curr_ts = all_records[i]['timestamp']
            
            # Timestamps should be in order (with possible ties)
            assert curr_ts >= prev_ts, \
                f"Concurrent timestamp ordering violation: {prev_ts} > {curr_ts}"


class TimestampValidator:
    """Helper class for timestamp validation operations"""
    
    def parse_salesforce_timestamp(self, sf_timestamp: str) -> datetime:
        """Parse Salesforce timestamp format: YYYYMMDDHHMMSS.sss"""
        if '.' in sf_timestamp:
            base_part, frac_part = sf_timestamp.split('.')
            # Pad or truncate fractional part to 6 digits (microseconds)
            frac_part = frac_part.ljust(6, '0')[:6]
            timestamp_str = base_part + frac_part
        else:
            timestamp_str = sf_timestamp + '000000'
        
        # Parse: YYYYMMDDHHMMSS + microseconds
        dt = datetime.strptime(timestamp_str[:14], '%Y%m%d%H%M%S')
        microseconds = int(timestamp_str[14:20]) if len(timestamp_str) > 14 else 0
        
        return dt.replace(microsecond=microseconds, tzinfo=timezone.utc)
    
    def calculate_precision_loss(self, original: datetime, stored: datetime) -> float:
        """Calculate precision loss between original and stored timestamps"""
        return abs((stored - original).total_seconds())
    
    def validate_timezone_conversion(self, local_dt: datetime, expected_utc: datetime, tolerance_seconds: float = 0.001) -> bool:
        """Validate timezone conversion accuracy"""
        if local_dt.tzinfo is None:
            return False
        
        converted_utc = local_dt.astimezone(timezone.utc).replace(tzinfo=timezone.utc)
        time_diff = abs((converted_utc - expected_utc).total_seconds())
        
        return time_diff <= tolerance_seconds
    
    def is_dst_transition_time(self, dt: datetime, tz) -> bool:
        """Check if datetime falls during a DST transition"""
        try:
            # Try to localize the datetime
            localized = tz.localize(dt)
            return False
        except:
            # If localization fails, it might be during DST transition
            return True
    
    def get_database_timestamp_precision(self) -> str:
        """Determine database timestamp precision"""
        # This would query the database to determine timestamp precision
        # PostgreSQL typically supports microsecond precision
        return 'microsecond'
    
    def validate_ordering_consistency(self, timestamps: List[datetime]) -> List[str]:
        """Validate that timestamps maintain proper ordering"""
        errors = []
        
        for i in range(1, len(timestamps)):
            if timestamps[i] < timestamps[i-1]:
                errors.append(f"Ordering violation at index {i}: {timestamps[i-1]} > {timestamps[i]}")
        
        return errors
    
    def analyze_timestamp_distribution(self, timestamps: List[datetime]) -> Dict[str, Any]:
        """Analyze timestamp distribution for patterns"""
        if not timestamps:
            return {}
        
        sorted_timestamps = sorted(timestamps)
        
        return {
            'count': len(timestamps),
            'earliest': sorted_timestamps[0],
            'latest': sorted_timestamps[-1],
            'span_seconds': (sorted_timestamps[-1] - sorted_timestamps[0]).total_seconds(),
            'average_interval': (sorted_timestamps[-1] - sorted_timestamps[0]).total_seconds() / max(1, len(timestamps) - 1),
            'unique_timestamps': len(set(timestamps)),
            'duplicate_count': len(timestamps) - len(set(timestamps))
        }