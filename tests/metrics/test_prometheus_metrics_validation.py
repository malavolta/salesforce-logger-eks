"""
Comprehensive Prometheus Metrics Accuracy Validation Tests
Tests Prometheus metrics accuracy, aggregations, and Grafana dashboard compatibility
"""
import pytest
import asyncio
import asyncpg
import time
import json
import re
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from unittest.mock import patch, Mock
import requests
from prometheus_client import CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
from prometheus_client.parser import text_string_to_metric_families

from src.services.data_processor import DataProcessor
from src.services.metrics_exporter import ApiMetricsExporter
from src.models.api_call import ApiCall
from tests.fixtures.sample_data import create_sample_api_calls


class TestPrometheusMetricsValidation:
    """Comprehensive Prometheus metrics validation tests"""

    @pytest.fixture
    async def metrics_validation_db(self, test_env_vars, clean_database):
        """Set up database for metrics validation"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.fixture
    def metrics_validator(self):
        """Create metrics validation helper"""
        return PrometheusMetricsValidator()

    @pytest.fixture
    async def sample_metrics_data(self, metrics_validation_db):
        """Create sample data for metrics testing"""
        # Create diverse sample data
        test_data = create_sample_api_calls(100, 'METRICS_TEST_001')
        
        # Add specific patterns for metrics testing
        specialized_data = []
        base_time = datetime.utcnow() - timedelta(hours=1)
        
        # Add data with specific patterns for testing
        for i in range(50):
            api_call = ApiCall(
                request_id=f'METRICS_PATTERN_{i:03d}',
                event_log_id='METRICS_ELF_001',
                event_type='RestApi',
                timestamp=base_time + timedelta(minutes=i),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri=f'/api/metrics/test/{i}',
                method='GET' if i % 2 == 0 else 'POST',
                status_code=200 if i < 40 else (400 if i < 45 else 500),
                request_status='S' if i < 40 else 'F',
                run_time=50 + (i * 10),  # Increasing runtime pattern
                cpu_time=20 + (i * 5),   # Increasing CPU time pattern
                request_size=100 + (i * 20),
                response_size=200 + (i * 50),
                entity_name='Account' if i % 3 == 0 else ('Contact' if i % 3 == 1 else 'Opportunity'),
                client_ip='192.168.1.100'
            )
            specialized_data.append(api_call)
        
        all_data = test_data + specialized_data
        
        # Insert test data
        run_id = await metrics_validation_db.start_processing_run({
            'test_type': 'metrics_validation',
            'record_count': len(all_data)
        })
        
        result = await metrics_validation_db.bulk_insert_api_calls(all_data, run_id)
        assert result.success, "Sample data insertion should succeed"
        
        await metrics_validation_db.complete_processing_run(run_id, 'completed', 1, len(all_data), 0)
        
        return {
            'run_id': run_id,
            'total_records': len(all_data),
            'sample_data': all_data,
            'specialized_data': specialized_data
        }

    @pytest.mark.asyncio
    async def test_basic_prometheus_metrics_accuracy(self, metrics_validation_db, metrics_validator, sample_metrics_data):
        """Test basic Prometheus metrics accuracy against database"""
        print(f"\n📊 Testing basic Prometheus metrics accuracy")
        
        # Initialize metrics exporter
        metrics_exporter = ApiMetricsExporter(metrics_validation_db.pool)
        await metrics_exporter.update_metrics_from_database()
        
        # Get metrics in Prometheus format
        prometheus_metrics = metrics_exporter.get_prometheus_metrics()
        
        # Parse Prometheus metrics
        parsed_metrics = metrics_validator.parse_prometheus_metrics(prometheus_metrics)
        
        # Validate against database
        async with metrics_validation_db.pool.acquire() as conn:
            # Test total API calls metric
            db_total_calls = await conn.fetchval("SELECT COUNT(*) FROM api_calls")
            prometheus_total_calls = metrics_validator.get_metric_value(
                parsed_metrics, 'salesforce_api_calls_total'
            )
            
            print(f"  Total API calls: DB={db_total_calls}, Prometheus={prometheus_total_calls}")
            assert abs(db_total_calls - prometheus_total_calls) <= 1, \
                f"Total calls mismatch: DB={db_total_calls}, Prometheus={prometheus_total_calls}"
            
            # Test success rate metric
            db_successful_calls = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE request_status = 'S'"
            )
            db_success_rate = db_successful_calls / max(1, db_total_calls)
            
            prometheus_success_rate = metrics_validator.get_metric_value(
                parsed_metrics, 'salesforce_api_success_rate'
            )
            
            print(f"  Success rate: DB={db_success_rate:.3f}, Prometheus={prometheus_success_rate:.3f}")
            assert abs(db_success_rate - prometheus_success_rate) < 0.01, \
                f"Success rate mismatch: DB={db_success_rate:.3f}, Prometheus={prometheus_success_rate:.3f}"
            
            # Test average response time
            db_avg_response_time = await conn.fetchval(
                "SELECT AVG(run_time) FROM api_calls WHERE run_time IS NOT NULL"
            )
            db_avg_response_time_seconds = float(db_avg_response_time) / 1000 if db_avg_response_time else 0
            
            prometheus_avg_response_time = metrics_validator.get_metric_value(
                parsed_metrics, 'salesforce_api_response_time_seconds_avg'
            )
            
            if prometheus_avg_response_time is not None:
                print(f"  Avg response time: DB={db_avg_response_time_seconds:.3f}s, "
                      f"Prometheus={prometheus_avg_response_time:.3f}s")
                assert abs(db_avg_response_time_seconds - prometheus_avg_response_time) < 0.1, \
                    f"Avg response time mismatch: DB={db_avg_response_time_seconds:.3f}s, " \
                    f"Prometheus={prometheus_avg_response_time:.3f}s"

    @pytest.mark.asyncio
    async def test_prometheus_metrics_by_labels(self, metrics_validation_db, metrics_validator, sample_metrics_data):
        """Test Prometheus metrics with labels (method, status_code, etc.)"""
        print(f"\n🏷️ Testing Prometheus metrics with labels")
        
        metrics_exporter = ApiMetricsExporter(metrics_validation_db.pool)
        await metrics_exporter.update_metrics_from_database()
        
        prometheus_metrics = metrics_exporter.get_prometheus_metrics()
        parsed_metrics = metrics_validator.parse_prometheus_metrics(prometheus_metrics)
        
        # Test metrics by HTTP method
        async with metrics_validation_db.pool.acquire() as conn:
            # Get database counts by method
            db_method_counts = await conn.fetch("""
                SELECT method, COUNT(*) as count
                FROM api_calls 
                WHERE method IS NOT NULL
                GROUP BY method
            """)
            
            for method_row in db_method_counts:
                method = method_row['method']
                db_count = method_row['count']
                
                # Find corresponding Prometheus metric
                prometheus_count = metrics_validator.get_metric_value_with_labels(
                    parsed_metrics, 'salesforce_api_calls_total', {'method': method}
                )
                
                print(f"  Method {method}: DB={db_count}, Prometheus={prometheus_count}")
                
                if prometheus_count is not None:
                    assert abs(db_count - prometheus_count) <= 1, \
                        f"Method {method} count mismatch: DB={db_count}, Prometheus={prometheus_count}"
            
            # Test metrics by status code
            db_status_counts = await conn.fetch("""
                SELECT status_code, COUNT(*) as count
                FROM api_calls 
                WHERE status_code IS NOT NULL
                GROUP BY status_code
            """)
            
            for status_row in db_status_counts:
                status_code = str(status_row['status_code'])
                db_count = status_row['count']
                
                prometheus_count = metrics_validator.get_metric_value_with_labels(
                    parsed_metrics, 'salesforce_api_calls_total', {'status_code': status_code}
                )
                
                print(f"  Status {status_code}: DB={db_count}, Prometheus={prometheus_count}")
                
                if prometheus_count is not None:
                    assert abs(db_count - prometheus_count) <= 1, \
                        f"Status {status_code} count mismatch: DB={db_count}, Prometheus={prometheus_count}"
            
            # Test metrics by entity
            db_entity_counts = await conn.fetch("""
                SELECT entity_name, COUNT(*) as count
                FROM api_calls 
                WHERE entity_name IS NOT NULL
                GROUP BY entity_name
            """)
            
            for entity_row in db_entity_counts:
                entity_name = entity_row['entity_name']
                db_count = entity_row['count']
                
                prometheus_count = metrics_validator.get_metric_value_with_labels(
                    parsed_metrics, 'salesforce_api_calls_total', {'entity': entity_name}
                )
                
                print(f"  Entity {entity_name}: DB={db_count}, Prometheus={prometheus_count}")
                
                if prometheus_count is not None:
                    assert abs(db_count - prometheus_count) <= 1, \
                        f"Entity {entity_name} count mismatch: DB={db_count}, Prometheus={prometheus_count}"

    @pytest.mark.asyncio
    async def test_prometheus_histogram_metrics(self, metrics_validation_db, metrics_validator, sample_metrics_data):
        """Test Prometheus histogram metrics accuracy"""
        print(f"\n📈 Testing Prometheus histogram metrics")
        
        metrics_exporter = ApiMetricsExporter(metrics_validation_db.pool)
        await metrics_exporter.update_metrics_from_database()
        
        prometheus_metrics = metrics_exporter.get_prometheus_metrics()
        parsed_metrics = metrics_validator.parse_prometheus_metrics(prometheus_metrics)
        
        # Test response time histogram
        async with metrics_validation_db.pool.acquire() as conn:
            # Get response time distribution from database
            db_response_times = await conn.fetch("""
                SELECT run_time FROM api_calls 
                WHERE run_time IS NOT NULL 
                ORDER BY run_time
            """)
            
            if db_response_times:
                response_times_ms = [float(row['run_time']) for row in db_response_times]
                response_times_seconds = [rt / 1000 for rt in response_times_ms]
                
                # Test histogram buckets
                histogram_buckets = [0.1, 0.5, 1.0, 2.0, 5.0, 10.0]
                
                for bucket_le in histogram_buckets:
                    # Count values <= bucket limit in database
                    db_bucket_count = sum(1 for rt in response_times_seconds if rt <= bucket_le)
                    
                    # Get Prometheus histogram bucket
                    prometheus_bucket_count = metrics_validator.get_histogram_bucket_value(
                        parsed_metrics, 'salesforce_api_response_time_seconds', bucket_le
                    )
                    
                    print(f"  Histogram bucket le={bucket_le}: DB={db_bucket_count}, "
                          f"Prometheus={prometheus_bucket_count}")
                    
                    if prometheus_bucket_count is not None:
                        assert abs(db_bucket_count - prometheus_bucket_count) <= 1, \
                            f"Histogram bucket le={bucket_le} mismatch: " \
                            f"DB={db_bucket_count}, Prometheus={prometheus_bucket_count}"
                
                # Test histogram summary stats
                db_count = len(response_times_seconds)
                db_sum = sum(response_times_seconds)
                
                prometheus_count = metrics_validator.get_histogram_count(
                    parsed_metrics, 'salesforce_api_response_time_seconds'
                )
                prometheus_sum = metrics_validator.get_histogram_sum(
                    parsed_metrics, 'salesforce_api_response_time_seconds'
                )
                
                print(f"  Histogram count: DB={db_count}, Prometheus={prometheus_count}")
                print(f"  Histogram sum: DB={db_sum:.3f}, Prometheus={prometheus_sum:.3f}")
                
                if prometheus_count is not None:
                    assert abs(db_count - prometheus_count) <= 1, \
                        f"Histogram count mismatch: DB={db_count}, Prometheus={prometheus_count}"
                
                if prometheus_sum is not None:
                    assert abs(db_sum - prometheus_sum) < 1.0, \
                        f"Histogram sum mismatch: DB={db_sum:.3f}, Prometheus={prometheus_sum:.3f}"

    @pytest.mark.asyncio
    async def test_prometheus_metrics_time_series(self, metrics_validation_db, metrics_validator, sample_metrics_data):
        """Test Prometheus metrics time series behavior"""
        print(f"\n⏰ Testing Prometheus metrics time series behavior")
        
        metrics_exporter = ApiMetricsExporter(metrics_validation_db.pool)
        
        # Take multiple metric snapshots over time
        snapshots = []
        
        for snapshot_num in range(3):
            print(f"  Taking snapshot {snapshot_num + 1}/3")
            
            # Update metrics
            await metrics_exporter.update_metrics_from_database()
            
            # Get current metrics
            prometheus_metrics = metrics_exporter.get_prometheus_metrics()
            parsed_metrics = metrics_validator.parse_prometheus_metrics(prometheus_metrics)
            
            snapshot = {
                'timestamp': time.time(),
                'snapshot_num': snapshot_num,
                'metrics': parsed_metrics,
                'total_calls': metrics_validator.get_metric_value(parsed_metrics, 'salesforce_api_calls_total'),
                'success_rate': metrics_validator.get_metric_value(parsed_metrics, 'salesforce_api_success_rate')
            }
            snapshots.append(snapshot)
            
            # Add more data between snapshots
            if snapshot_num < 2:
                additional_data = create_sample_api_calls(20, f'TIMESERIES_ELF_{snapshot_num:03d}')
                
                run_id = await metrics_validation_db.start_processing_run({
                    'test_type': 'timeseries_validation',
                    'snapshot': snapshot_num
                })
                
                result = await metrics_validation_db.bulk_insert_api_calls(additional_data, run_id)
                await metrics_validation_db.complete_processing_run(run_id, 'completed', 1, len(additional_data), 0)
                
                await asyncio.sleep(1)  # Brief pause between snapshots
        
        # Analyze time series behavior
        print(f"\n⏰ TIME SERIES ANALYSIS:")
        
        for i, snapshot in enumerate(snapshots):
            print(f"   Snapshot {i + 1}: Total calls={snapshot['total_calls']}, "
                  f"Success rate={snapshot['success_rate']:.3f}")
        
        # Verify metrics increase over time (as we added data)
        for i in range(1, len(snapshots)):
            current_total = snapshots[i]['total_calls'] or 0
            previous_total = snapshots[i-1]['total_calls'] or 0
            
            assert current_total >= previous_total, \
                f"Total calls should increase over time: snapshot {i} ({current_total}) <= " \
                f"snapshot {i-1} ({previous_total})"
        
        # Verify metrics consistency
        for snapshot in snapshots:
            if snapshot['success_rate'] is not None:
                assert 0 <= snapshot['success_rate'] <= 1, \
                    f"Success rate should be between 0 and 1: {snapshot['success_rate']}"

    @pytest.mark.asyncio
    async def test_prometheus_metrics_edge_cases(self, metrics_validation_db, metrics_validator):
        """Test Prometheus metrics with edge cases and boundary conditions"""
        print(f"\n🔍 Testing Prometheus metrics edge cases")
        
        # Test with empty database
        print(f"  Testing with empty database")
        metrics_exporter = ApiMetricsExporter(metrics_validation_db.pool)
        await metrics_exporter.update_metrics_from_database()
        
        empty_metrics = metrics_exporter.get_prometheus_metrics()
        parsed_empty_metrics = metrics_validator.parse_prometheus_metrics(empty_metrics)
        
        # Should handle empty data gracefully
        total_calls_empty = metrics_validator.get_metric_value(parsed_empty_metrics, 'salesforce_api_calls_total')
        print(f"    Empty DB total calls: {total_calls_empty}")
        
        # Test with extreme values
        print(f"  Testing with extreme values")
        
        extreme_data = [
            ApiCall(
                request_id='EXTREME_001',
                event_log_id='EXTREME_ELF_001',
                event_type='RestApi',
                timestamp=datetime.utcnow(),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri='/extreme/test',
                method='GET',
                status_code=999,  # Unusual status code
                request_status='S',
                run_time=999999,  # Very high runtime (999 seconds)
                cpu_time=0,      # Zero CPU time
                request_size=0,  # Zero request size
                response_size=999999999,  # Very large response
                client_ip='192.168.1.100'
            ),
            ApiCall(
                request_id='EXTREME_002',
                event_log_id='EXTREME_ELF_001',
                event_type='RestApi',
                timestamp=datetime.utcnow(),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri='/extreme/test2',
                method='GET',
                status_code=0,     # Zero status code
                request_status='F',
                run_time=1,       # Minimum runtime
                cpu_time=999999,  # Very high CPU time
                request_size=999999999,  # Very large request
                response_size=0,  # Zero response size
                client_ip='192.168.1.100'
            )
        ]
        
        run_id = await metrics_validation_db.start_processing_run({'test_type': 'extreme_values'})
        result = await metrics_validation_db.bulk_insert_api_calls(extreme_data, run_id)
        await metrics_validation_db.complete_processing_run(run_id, 'completed', 1, len(extreme_data), 0)
        
        # Update metrics with extreme data
        await metrics_exporter.update_metrics_from_database()
        extreme_metrics = metrics_exporter.get_prometheus_metrics()
        parsed_extreme_metrics = metrics_validator.parse_prometheus_metrics(extreme_metrics)
        
        # Verify metrics handle extreme values
        total_calls_extreme = metrics_validator.get_metric_value(parsed_extreme_metrics, 'salesforce_api_calls_total')
        print(f"    Extreme values total calls: {total_calls_extreme}")
        
        # Should have at least the extreme records
        assert total_calls_extreme >= len(extreme_data), \
            f"Should count extreme values: {total_calls_extreme} >= {len(extreme_data)}"
        
        # Test with NULL/missing data
        print(f"  Testing with NULL/missing data")
        
        null_data = [
            ApiCall(
                request_id='NULL_001',
                event_log_id='NULL_ELF_001',
                event_type='RestApi',
                timestamp=datetime.utcnow(),
                organization_id='00D1U0000012Rk1',
                user_id='0051U0000042tPb',
                uri='/null/test',
                method=None,          # NULL method
                status_code=None,     # NULL status code
                request_status=None,  # NULL status
                run_time=None,        # NULL runtime
                cpu_time=None,        # NULL CPU time
                client_ip='192.168.1.100'
            )
        ]
        
        run_id = await metrics_validation_db.start_processing_run({'test_type': 'null_values'})
        result = await metrics_validation_db.bulk_insert_api_calls(null_data, run_id)
        await metrics_validation_db.complete_processing_run(run_id, 'completed', 1, len(null_data), 0)
        
        # Update metrics with NULL data
        await metrics_exporter.update_metrics_from_database()
        null_metrics = metrics_exporter.get_prometheus_metrics()
        parsed_null_metrics = metrics_validator.parse_prometheus_metrics(null_metrics)
        
        # Should handle NULL values gracefully
        total_calls_null = metrics_validator.get_metric_value(parsed_null_metrics, 'salesforce_api_calls_total')
        print(f"    NULL values total calls: {total_calls_null}")

    @pytest.mark.asyncio
    async def test_prometheus_metrics_consistency_across_updates(self, metrics_validation_db, metrics_validator, sample_metrics_data):
        """Test Prometheus metrics consistency across multiple updates"""
        print(f"\n🔄 Testing Prometheus metrics consistency across updates")
        
        metrics_exporter = ApiMetricsExporter(metrics_validation_db.pool)
        
        # Take multiple metric updates and verify consistency
        num_updates = 5
        update_results = []
        
        for update_num in range(num_updates):
            print(f"  Update {update_num + 1}/{num_updates}")
            
            # Update metrics
            start_time = time.time()
            await metrics_exporter.update_metrics_from_database()
            update_duration = time.time() - start_time
            
            # Get metrics
            prometheus_metrics = metrics_exporter.get_prometheus_metrics()
            parsed_metrics = metrics_validator.parse_prometheus_metrics(prometheus_metrics)
            
            # Extract key metrics
            result = {
                'update_num': update_num,
                'update_duration': update_duration,
                'total_calls': metrics_validator.get_metric_value(parsed_metrics, 'salesforce_api_calls_total'),
                'success_rate': metrics_validator.get_metric_value(parsed_metrics, 'salesforce_api_success_rate'),
                'avg_response_time': metrics_validator.get_metric_value(parsed_metrics, 'salesforce_api_response_time_seconds_avg'),
                'metrics_count': len(parsed_metrics)
            }
            update_results.append(result)
            
            await asyncio.sleep(0.5)  # Brief pause between updates
        
        # Analyze consistency
        print(f"\n🔄 CONSISTENCY ANALYSIS:")
        
        # All updates should return the same values (no new data added)
        first_update = update_results[0]
        
        for i, update in enumerate(update_results[1:], 1):
            print(f"   Update {i + 1}: total_calls={update['total_calls']}, "
                  f"success_rate={update['success_rate']:.3f}, "
                  f"duration={update['update_duration']:.3f}s")
            
            # Total calls should be consistent
            if first_update['total_calls'] is not None and update['total_calls'] is not None:
                assert update['total_calls'] == first_update['total_calls'], \
                    f"Total calls inconsistent: update {i+1} ({update['total_calls']}) != " \
                    f"update 1 ({first_update['total_calls']})"
            
            # Success rate should be consistent
            if first_update['success_rate'] is not None and update['success_rate'] is not None:
                assert abs(update['success_rate'] - first_update['success_rate']) < 0.001, \
                    f"Success rate inconsistent: update {i+1} ({update['success_rate']:.3f}) != " \
                    f"update 1 ({first_update['success_rate']:.3f})"
        
        # Update performance should be reasonable
        avg_update_duration = sum(r['update_duration'] for r in update_results) / len(update_results)
        max_update_duration = max(r['update_duration'] for r in update_results)
        
        print(f"   Average update duration: {avg_update_duration:.3f}s")
        print(f"   Maximum update duration: {max_update_duration:.3f}s")
        
        assert avg_update_duration < 5.0, f"Average update too slow: {avg_update_duration:.3f}s"
        assert max_update_duration < 10.0, f"Maximum update too slow: {max_update_duration:.3f}s"

    @pytest.mark.asyncio
    async def test_prometheus_metrics_format_compliance(self, metrics_validation_db, metrics_validator, sample_metrics_data):
        """Test Prometheus metrics format compliance"""
        print(f"\n📋 Testing Prometheus metrics format compliance")
        
        metrics_exporter = ApiMetricsExporter(metrics_validation_db.pool)
        await metrics_exporter.update_metrics_from_database()
        
        prometheus_metrics = metrics_exporter.get_prometheus_metrics()
        
        # Test format compliance
        compliance_results = metrics_validator.validate_prometheus_format(prometheus_metrics)
        
        print(f"  Format validation results:")
        for check, result in compliance_results.items():
            print(f"    {check}: {'✅ PASS' if result['valid'] else '❌ FAIL'}")
            if not result['valid']:
                print(f"      Error: {result['error']}")
        
        # All format checks should pass
        for check, result in compliance_results.items():
            assert result['valid'], f"Prometheus format compliance failed: {check} - {result['error']}"
        
        # Test specific Prometheus requirements
        assert prometheus_metrics, "Metrics output should not be empty"
        assert isinstance(prometheus_metrics, str), "Metrics should be string format"
        
        # Should contain standard Prometheus metric types
        required_patterns = [
            r'# HELP \w+',  # Help text
            r'# TYPE \w+ (counter|gauge|histogram|summary)',  # Type declarations
            r'\w+{.*} \d+',  # Metric with labels and value
        ]
        
        for pattern in required_patterns:
            assert re.search(pattern, prometheus_metrics), \
                f"Prometheus output missing required pattern: {pattern}"


class PrometheusMetricsValidator:
    """Helper class for validating Prometheus metrics"""
    
    def parse_prometheus_metrics(self, metrics_text: str) -> Dict[str, Any]:
        """Parse Prometheus metrics text format"""
        parsed_metrics = {}
        
        try:
            for family in text_string_to_metric_families(metrics_text):
                metric_name = family.name
                metric_type = family.type
                
                parsed_metrics[metric_name] = {
                    'name': metric_name,
                    'type': metric_type,
                    'help': family.documentation,
                    'samples': []
                }
                
                for sample in family.samples:
                    sample_data = {
                        'name': sample.name,
                        'labels': dict(sample.labels),
                        'value': sample.value,
                        'timestamp': sample.timestamp
                    }
                    parsed_metrics[metric_name]['samples'].append(sample_data)
                    
        except Exception as e:
            print(f"Error parsing Prometheus metrics: {e}")
            
        return parsed_metrics
    
    def get_metric_value(self, parsed_metrics: Dict[str, Any], metric_name: str) -> Optional[float]:
        """Get value of a simple metric (without labels)"""
        if metric_name not in parsed_metrics:
            return None
        
        samples = parsed_metrics[metric_name]['samples']
        
        # Find sample without labels or with empty labels
        for sample in samples:
            if not sample['labels'] or sample['name'] == metric_name:
                return sample['value']
        
        # If no exact match, return first sample value
        if samples:
            return samples[0]['value']
        
        return None
    
    def get_metric_value_with_labels(self, parsed_metrics: Dict[str, Any], metric_name: str, labels: Dict[str, str]) -> Optional[float]:
        """Get value of a metric with specific labels"""
        if metric_name not in parsed_metrics:
            return None
        
        samples = parsed_metrics[metric_name]['samples']
        
        for sample in samples:
            if self._labels_match(sample['labels'], labels):
                return sample['value']
        
        return None
    
    def get_histogram_bucket_value(self, parsed_metrics: Dict[str, Any], metric_name: str, le_value: float) -> Optional[float]:
        """Get histogram bucket value for specific 'le' (less than or equal) value"""
        bucket_metric_name = f"{metric_name}_bucket"
        
        if bucket_metric_name not in parsed_metrics:
            return None
        
        samples = parsed_metrics[bucket_metric_name]['samples']
        
        for sample in samples:
            if sample['labels'].get('le') == str(le_value):
                return sample['value']
        
        return None
    
    def get_histogram_count(self, parsed_metrics: Dict[str, Any], metric_name: str) -> Optional[float]:
        """Get histogram total count"""
        count_metric_name = f"{metric_name}_count"
        return self.get_metric_value(parsed_metrics, count_metric_name)
    
    def get_histogram_sum(self, parsed_metrics: Dict[str, Any], metric_name: str) -> Optional[float]:
        """Get histogram total sum"""
        sum_metric_name = f"{metric_name}_sum"
        return self.get_metric_value(parsed_metrics, sum_metric_name)
    
    def validate_prometheus_format(self, metrics_text: str) -> Dict[str, Dict[str, Any]]:
        """Validate Prometheus metrics format compliance"""
        validation_results = {}
        
        # Test 1: Basic format validation
        try:
            list(text_string_to_metric_families(metrics_text))
            validation_results['basic_format'] = {'valid': True, 'error': None}
        except Exception as e:
            validation_results['basic_format'] = {'valid': False, 'error': str(e)}
        
        # Test 2: Required headers
        has_help = bool(re.search(r'# HELP', metrics_text))
        has_type = bool(re.search(r'# TYPE', metrics_text))
        
        validation_results['has_help_comments'] = {
            'valid': has_help,
            'error': 'Missing HELP comments' if not has_help else None
        }
        
        validation_results['has_type_comments'] = {
            'valid': has_type,
            'error': 'Missing TYPE comments' if not has_type else None
        }
        
        # Test 3: Metric naming conventions
        metric_names = re.findall(r'^([a-zA-Z_:][a-zA-Z0-9_:]*)', metrics_text, re.MULTILINE)
        invalid_names = [name for name in metric_names if not re.match(r'^[a-zA-Z_:][a-zA-Z0-9_:]*$', name)]
        
        validation_results['metric_naming'] = {
            'valid': len(invalid_names) == 0,
            'error': f'Invalid metric names: {invalid_names}' if invalid_names else None
        }
        
        # Test 4: Label format
        label_patterns = re.findall(r'{([^}]*)}', metrics_text)
        invalid_labels = []
        
        for label_pattern in label_patterns:
            if label_pattern:  # Skip empty label sets
                labels = label_pattern.split(',')
                for label in labels:
                    if '=' not in label:
                        invalid_labels.append(label.strip())
        
        validation_results['label_format'] = {
            'valid': len(invalid_labels) == 0,
            'error': f'Invalid label formats: {invalid_labels}' if invalid_labels else None
        }
        
        # Test 5: Value format
        value_lines = re.findall(r'^[a-zA-Z_:][a-zA-Z0-9_:]*.*? ([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)$', metrics_text, re.MULTILINE)
        
        validation_results['value_format'] = {
            'valid': len(value_lines) > 0,
            'error': 'No valid metric values found' if len(value_lines) == 0 else None
        }
        
        return validation_results
    
    def _labels_match(self, sample_labels: Dict[str, str], target_labels: Dict[str, str]) -> bool:
        """Check if sample labels match target labels"""
        for key, value in target_labels.items():
            if sample_labels.get(key) != value:
                return False
        return True
    
    def extract_metric_families(self, metrics_text: str) -> List[str]:
        """Extract all metric family names from Prometheus metrics"""
        families = []
        
        try:
            for family in text_string_to_metric_families(metrics_text):
                families.append(family.name)
        except Exception:
            pass
        
        return families
    
    def calculate_metric_statistics(self, parsed_metrics: Dict[str, Any]) -> Dict[str, Any]:
        """Calculate statistics about the metrics"""
        stats = {
            'total_metrics': len(parsed_metrics),
            'metric_types': {},
            'total_samples': 0,
            'metrics_with_labels': 0,
            'unique_label_keys': set()
        }
        
        for metric_name, metric_data in parsed_metrics.items():
            metric_type = metric_data.get('type', 'unknown')
            stats['metric_types'][metric_type] = stats['metric_types'].get(metric_type, 0) + 1
            
            samples = metric_data.get('samples', [])
            stats['total_samples'] += len(samples)
            
            has_labels = any(sample.get('labels') for sample in samples)
            if has_labels:
                stats['metrics_with_labels'] += 1
            
            for sample in samples:
                if sample.get('labels'):
                    stats['unique_label_keys'].update(sample['labels'].keys())
        
        stats['unique_label_keys'] = list(stats['unique_label_keys'])
        
        return stats