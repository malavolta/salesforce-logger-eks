"""
Extreme Load Stress Tests with 500,000+ Records
Tests system performance, memory usage, and stability under extreme load conditions
"""
import pytest
import asyncio
import asyncpg
import time
import psutil
import gc
import json
import random
import math
from datetime import datetime, timedelta, timezone
from typing import Dict, Any, List, Optional, Tuple
from concurrent.futures import ThreadPoolExecutor
from collections import defaultdict
import threading

from src.services.data_processor import DataProcessor
from src.models.api_call import ApiCall
from tests.fixtures.sample_data import create_performance_test_data


class TestExtremeLoadStress:
    """Extreme load stress tests with 500k+ records"""

    @pytest.fixture
    async def stress_test_db(self, test_env_vars, clean_database):
        """Set up database for stress testing with optimized configuration"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.fixture
    def performance_monitor(self):
        """Create performance monitoring helper"""
        return PerformanceMonitor()

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_500k_records_bulk_insert_stress(self, stress_test_db, performance_monitor):
        """Test bulk insertion of 500,000 records"""
        record_count = 500000
        batch_size = 5000
        
        print(f"\n🚀 Starting extreme stress test with {record_count:,} records")
        
        # Start performance monitoring
        performance_monitor.start_monitoring()
        
        # Generate test data in chunks to manage memory
        total_processed = 0
        run_id = await stress_test_db.start_processing_run({
            'test_type': 'extreme_stress_500k',
            'target_records': record_count,
            'batch_size': batch_size
        })
        
        start_time = time.time()
        
        # Process in batches to avoid memory issues
        for batch_num in range(0, record_count, batch_size):
            batch_start = time.time()
            current_batch_size = min(batch_size, record_count - batch_num)
            
            # Generate batch data
            print(f"  Generating batch {batch_num // batch_size + 1} ({current_batch_size:,} records)...")
            batch_data = create_performance_test_data(current_batch_size)
            
            # Update request IDs to ensure uniqueness
            for i, record in enumerate(batch_data):
                record.request_id = f'STRESS_500K_{batch_num + i:08d}'
            
            # Insert batch
            print(f"  Inserting batch {batch_num // batch_size + 1}...")
            result = await stress_test_db.bulk_insert_api_calls(batch_data, run_id)
            
            assert result.success, f"Batch {batch_num // batch_size + 1} insertion failed"
            
            total_processed += current_batch_size
            batch_duration = time.time() - batch_start
            batch_rate = current_batch_size / batch_duration
            
            # Monitor performance
            memory_info = performance_monitor.get_current_memory_usage()
            
            print(f"  ✅ Batch {batch_num // batch_size + 1} completed: "
                  f"{current_batch_size:,} records in {batch_duration:.2f}s "
                  f"({batch_rate:,.0f} records/sec) "
                  f"[Memory: {memory_info['current_mb']:.1f}MB]")
            
            # Force garbage collection between batches
            del batch_data
            gc.collect()
            
            # Check memory pressure
            if memory_info['current_mb'] > 2000:  # 2GB limit
                print(f"  ⚠️ High memory usage detected: {memory_info['current_mb']:.1f}MB")
                # Additional cleanup if needed
                gc.collect()
        
        total_duration = time.time() - start_time
        overall_rate = total_processed / total_duration
        
        # Complete processing run
        await stress_test_db.complete_processing_run(run_id, 'completed', 1, total_processed, 0)
        
        # Stop monitoring and get final metrics
        final_metrics = performance_monitor.stop_monitoring()
        
        print(f"\n📊 EXTREME STRESS TEST RESULTS:")
        print(f"   Total Records: {total_processed:,}")
        print(f"   Total Duration: {total_duration:.2f} seconds")
        print(f"   Overall Rate: {overall_rate:,.0f} records/second")
        print(f"   Peak Memory: {final_metrics['peak_memory_mb']:.1f} MB")
        print(f"   Average CPU: {final_metrics['avg_cpu_percent']:.1f}%")
        
        # Verify data integrity
        async with stress_test_db.pool.acquire() as conn:
            actual_count = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE processing_run_id = $1", run_id
            )
        
        assert actual_count == record_count, \
            f"Data integrity check failed: expected {record_count:,}, got {actual_count:,}"
        
        # Performance assertions
        assert overall_rate > 1000, f"Performance too slow: {overall_rate:.0f} records/sec (expected >1000)"
        assert final_metrics['peak_memory_mb'] < 4000, f"Memory usage too high: {final_metrics['peak_memory_mb']:.1f}MB"
        
        print(f"   ✅ All assertions passed!")

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_1_million_records_chunked_processing(self, stress_test_db, performance_monitor):
        """Test processing of 1 million records with memory-efficient chunking"""
        record_count = 1000000
        chunk_size = 10000
        
        print(f"\n🔥 Starting MEGA stress test with {record_count:,} records")
        
        performance_monitor.start_monitoring()
        
        run_id = await stress_test_db.start_processing_run({
            'test_type': 'mega_stress_1m',
            'target_records': record_count,
            'chunk_size': chunk_size
        })
        
        start_time = time.time()
        total_processed = 0
        
        # Process in chunks with progress tracking
        for chunk_num in range(0, record_count, chunk_size):
            chunk_start = time.time()
            current_chunk_size = min(chunk_size, record_count - chunk_num)
            
            # Generate chunk data efficiently
            chunk_data = []
            base_time = datetime.utcnow() - timedelta(hours=24)
            
            for i in range(current_chunk_size):
                record_id = chunk_num + i
                api_call = ApiCall(
                    request_id=f'MEGA_1M_{record_id:08d}',
                    event_log_id=f'MEGA_ELF_{record_id // 1000:04d}',
                    event_type=random.choice(['RestApi', 'API']),
                    timestamp=base_time + timedelta(seconds=record_id),
                    organization_id='00D1U0000012Rk1',
                    user_id=f'0051U000004{record_id % 1000:03d}ABC',
                    uri=f'/api/endpoint/{record_id}',
                    method=random.choice(['GET', 'POST', 'PUT', 'DELETE']),
                    status_code=random.choice([200, 201, 400, 404, 500]),
                    request_status='S' if random.random() < 0.95 else 'F',
                    run_time=random.randint(10, 1000),
                    cpu_time=random.randint(5, 500),
                    request_size=random.randint(100, 2000),
                    response_size=random.randint(200, 5000),
                    client_ip=f'10.{(record_id >> 16) & 255}.{(record_id >> 8) & 255}.{record_id & 255}'
                )
                chunk_data.append(api_call)
            
            # Insert chunk
            result = await stress_test_db.bulk_insert_api_calls(chunk_data, run_id)
            assert result.success, f"Chunk {chunk_num // chunk_size + 1} insertion failed"
            
            total_processed += current_chunk_size
            chunk_duration = time.time() - chunk_start
            chunk_rate = current_chunk_size / chunk_duration
            
            # Progress reporting
            progress_percent = (total_processed / record_count) * 100
            elapsed_time = time.time() - start_time
            estimated_total = elapsed_time / (total_processed / record_count)
            remaining_time = estimated_total - elapsed_time
            
            memory_info = performance_monitor.get_current_memory_usage()
            
            print(f"  Progress: {progress_percent:.1f}% ({total_processed:,}/{record_count:,}) "
                  f"Chunk rate: {chunk_rate:,.0f} rec/sec "
                  f"ETA: {remaining_time:.0f}s "
                  f"Memory: {memory_info['current_mb']:.1f}MB")
            
            # Cleanup
            del chunk_data
            gc.collect()
            
            # Safety check for memory pressure
            if memory_info['current_mb'] > 3000:  # 3GB safety limit
                print(f"  🛑 Memory pressure safety stop at {memory_info['current_mb']:.1f}MB")
                break
        
        total_duration = time.time() - start_time
        overall_rate = total_processed / total_duration
        
        await stress_test_db.complete_processing_run(run_id, 'completed', 1, total_processed, 0)
        final_metrics = performance_monitor.stop_monitoring()
        
        print(f"\n📊 MEGA STRESS TEST RESULTS:")
        print(f"   Processed: {total_processed:,} records")
        print(f"   Duration: {total_duration:.2f} seconds ({total_duration/60:.1f} minutes)")
        print(f"   Rate: {overall_rate:,.0f} records/second")
        print(f"   Peak Memory: {final_metrics['peak_memory_mb']:.1f} MB")
        
        # Verify at least substantial processing occurred
        assert total_processed >= 100000, f"Should process at least 100k records, got {total_processed:,}"
        assert overall_rate > 500, f"Rate too slow: {overall_rate:.0f} records/sec"

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_concurrent_high_throughput_stress(self, stress_test_db, performance_monitor):
        """Test concurrent high-throughput operations"""
        print(f"\n⚡ Starting concurrent high-throughput stress test")
        
        performance_monitor.start_monitoring()
        
        async def concurrent_batch_processor(worker_id: int, batch_size: int = 2000):
            """Process batches concurrently"""
            worker_records = []
            base_time = datetime.utcnow() - timedelta(hours=worker_id)
            
            for i in range(batch_size):
                record_id = worker_id * 10000 + i
                api_call = ApiCall(
                    request_id=f'CONCURRENT_{worker_id:02d}_{i:04d}',
                    event_log_id=f'CONCURRENT_ELF_{worker_id:02d}',
                    event_type='RestApi',
                    timestamp=base_time + timedelta(seconds=i),
                    organization_id='00D1U0000012Rk1',
                    user_id=f'0051U00000{worker_id:02d}{i % 100:02d}ABC',
                    uri=f'/api/worker/{worker_id}/item/{i}',
                    method=random.choice(['GET', 'POST']),
                    status_code=random.choice([200, 201, 400]),
                    run_time=random.randint(10, 200),
                    client_ip=f'192.168.{worker_id}.{i % 256}'
                )
                worker_records.append(api_call)
            
            # Process worker batch
            run_id = await stress_test_db.start_processing_run({
                'test_type': 'concurrent_stress',
                'worker_id': worker_id,
                'batch_size': batch_size
            })
            
            start_time = time.time()
            result = await stress_test_db.bulk_insert_api_calls(worker_records, run_id)
            duration = time.time() - start_time
            
            await stress_test_db.complete_processing_run(run_id, 'completed', 1, len(worker_records), 0)
            
            return {
                'worker_id': worker_id,
                'success': result.success,
                'records': len(worker_records),
                'duration': duration,
                'rate': len(worker_records) / duration
            }
        
        # Run multiple concurrent workers
        num_workers = 20
        batch_size_per_worker = 5000
        
        print(f"  Starting {num_workers} concurrent workers, {batch_size_per_worker:,} records each...")
        
        start_time = time.time()
        tasks = [concurrent_batch_processor(i, batch_size_per_worker) for i in range(num_workers)]
        results = await asyncio.gather(*tasks)
        total_duration = time.time() - start_time
        
        # Analyze results
        successful_workers = [r for r in results if r['success']]
        total_records = sum(r['records'] for r in successful_workers)
        average_rate = sum(r['rate'] for r in successful_workers) / len(successful_workers)
        overall_rate = total_records / total_duration
        
        final_metrics = performance_monitor.stop_monitoring()
        
        print(f"\n📊 CONCURRENT STRESS TEST RESULTS:")
        print(f"   Workers: {len(successful_workers)}/{num_workers} successful")
        print(f"   Total Records: {total_records:,}")
        print(f"   Total Duration: {total_duration:.2f} seconds")
        print(f"   Overall Rate: {overall_rate:,.0f} records/second")
        print(f"   Average Worker Rate: {average_rate:,.0f} records/second")
        print(f"   Peak Memory: {final_metrics['peak_memory_mb']:.1f} MB")
        print(f"   Peak CPU: {final_metrics['peak_cpu_percent']:.1f}%")
        
        # Verify database consistency
        async with stress_test_db.pool.acquire() as conn:
            stored_count = await conn.fetchval(
                "SELECT COUNT(*) FROM api_calls WHERE request_id LIKE 'CONCURRENT_%'"
            )
        
        assert stored_count == total_records, \
            f"Concurrent data integrity failed: expected {total_records}, got {stored_count}"
        
        # Performance assertions
        assert len(successful_workers) >= num_workers * 0.9, \
            f"Too many worker failures: {len(successful_workers)}/{num_workers}"
        assert overall_rate > 2000, f"Concurrent rate too slow: {overall_rate:.0f} records/sec"

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_memory_pressure_resilience(self, stress_test_db, performance_monitor):
        """Test system resilience under memory pressure"""
        print(f"\n🧠 Starting memory pressure resilience test")
        
        performance_monitor.start_monitoring()
        
        # Start with manageable batch and gradually increase
        initial_batch_size = 1000
        max_batch_size = 50000
        growth_factor = 1.5
        
        current_batch_size = initial_batch_size
        total_processed = 0
        batch_number = 0
        
        while current_batch_size <= max_batch_size:
            batch_number += 1
            print(f"  Memory pressure test batch {batch_number}: {current_batch_size:,} records")
            
            # Generate increasingly large batches
            batch_data = create_performance_test_data(int(current_batch_size))
            
            # Update request IDs for uniqueness
            for i, record in enumerate(batch_data):
                record.request_id = f'MEMORY_PRESS_{batch_number:03d}_{i:06d}'
            
            # Monitor memory before insertion
            memory_before = performance_monitor.get_current_memory_usage()
            
            run_id = await stress_test_db.start_processing_run({
                'test_type': 'memory_pressure',
                'batch_number': batch_number,
                'batch_size': current_batch_size,
                'memory_before_mb': memory_before['current_mb']
            })
            
            try:
                start_time = time.time()
                result = await stress_test_db.bulk_insert_api_calls(batch_data, run_id)
                duration = time.time() - start_time
                
                if result.success:
                    total_processed += len(batch_data)
                    await stress_test_db.complete_processing_run(run_id, 'completed', 1, len(batch_data), 0)
                    
                    memory_after = performance_monitor.get_current_memory_usage()
                    memory_used = memory_after['current_mb'] - memory_before['current_mb']
                    rate = len(batch_data) / duration
                    
                    print(f"    ✅ Success: {len(batch_data):,} records in {duration:.2f}s "
                          f"({rate:,.0f} rec/sec) Memory: +{memory_used:.1f}MB "
                          f"(now {memory_after['current_mb']:.1f}MB)")
                    
                    # Check for memory pressure threshold
                    if memory_after['current_mb'] > 3500:  # 3.5GB threshold
                        print(f"    🛑 Memory pressure threshold reached: {memory_after['current_mb']:.1f}MB")
                        break
                else:
                    print(f"    ❌ Failed to process batch {batch_number}")
                    await stress_test_db.complete_processing_run(run_id, 'failed', 1, 0, len(batch_data))
                    break
                    
            except Exception as e:
                print(f"    ❌ Exception in batch {batch_number}: {e}")
                await stress_test_db.complete_processing_run(run_id, 'error', 1, 0, len(batch_data))
                break
            
            # Cleanup and increase batch size
            del batch_data
            gc.collect()
            current_batch_size = int(current_batch_size * growth_factor)
        
        final_metrics = performance_monitor.stop_monitoring()
        
        print(f"\n📊 MEMORY PRESSURE TEST RESULTS:")
        print(f"   Batches Processed: {batch_number}")
        print(f"   Total Records: {total_processed:,}")
        print(f"   Peak Memory: {final_metrics['peak_memory_mb']:.1f} MB")
        print(f"   Memory Efficiency: {total_processed / final_metrics['peak_memory_mb']:.0f} records/MB")
        
        # System should handle at least some significant load
        assert total_processed >= 10000, f"Should handle at least 10k records under pressure, got {total_processed:,}"
        assert batch_number >= 3, f"Should complete at least 3 batches, completed {batch_number}"

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_database_connection_pool_stress(self, stress_test_db, performance_monitor):
        """Test database connection pool under extreme concurrent load"""
        print(f"\n🔗 Starting database connection pool stress test")
        
        performance_monitor.start_monitoring()
        
        async def connection_stress_worker(worker_id: int, operations_per_worker: int = 100):
            """Worker that performs many database operations"""
            worker_stats = {
                'worker_id': worker_id,
                'operations_completed': 0,
                'operations_failed': 0,
                'total_duration': 0
            }
            
            for op_num in range(operations_per_worker):
                try:
                    start_time = time.time()
                    
                    # Perform database operation
                    async with stress_test_db.pool.acquire() as conn:
                        # Simulate work with the connection
                        await asyncio.sleep(random.uniform(0.001, 0.01))  # 1-10ms work
                        
                        # Perform a real query
                        result = await conn.fetchval(
                            "SELECT COUNT(*) FROM api_calls WHERE organization_id = $1",
                            '00D1U0000012Rk1'
                        )
                        
                        # Simulate more work
                        await asyncio.sleep(random.uniform(0.001, 0.005))  # 1-5ms more work
                    
                    duration = time.time() - start_time
                    worker_stats['operations_completed'] += 1
                    worker_stats['total_duration'] += duration
                    
                except Exception as e:
                    worker_stats['operations_failed'] += 1
                    print(f"    Worker {worker_id} operation {op_num} failed: {e}")
            
            return worker_stats
        
        # Create high concurrency load
        num_workers = 50
        operations_per_worker = 200
        total_expected_operations = num_workers * operations_per_worker
        
        print(f"  Starting {num_workers} workers, {operations_per_worker} operations each "
              f"({total_expected_operations:,} total operations)")
        
        start_time = time.time()
        tasks = [connection_stress_worker(i, operations_per_worker) for i in range(num_workers)]
        worker_results = await asyncio.gather(*tasks)
        total_duration = time.time() - start_time
        
        # Analyze connection pool performance
        total_completed = sum(w['operations_completed'] for w in worker_results)
        total_failed = sum(w['operations_failed'] for w in worker_results)
        average_op_duration = sum(w['total_duration'] for w in worker_results) / max(1, total_completed)
        operations_per_second = total_completed / total_duration
        
        final_metrics = performance_monitor.stop_monitoring()
        
        print(f"\n📊 CONNECTION POOL STRESS RESULTS:")
        print(f"   Total Operations: {total_completed:,} completed, {total_failed:,} failed")
        print(f"   Success Rate: {(total_completed / total_expected_operations) * 100:.1f}%")
        print(f"   Duration: {total_duration:.2f} seconds")
        print(f"   Operations/Second: {operations_per_second:,.0f}")
        print(f"   Average Operation Duration: {average_op_duration * 1000:.2f}ms")
        print(f"   Peak Memory: {final_metrics['peak_memory_mb']:.1f} MB")
        
        # Pool performance assertions
        success_rate = total_completed / total_expected_operations
        assert success_rate >= 0.95, f"Connection pool success rate too low: {success_rate:.2f}"
        assert operations_per_second >= 1000, f"Connection pool throughput too low: {operations_per_second:.0f} ops/sec"
        assert average_op_duration < 0.1, f"Average operation too slow: {average_op_duration:.3f}s"

    @pytest.mark.asyncio
    @pytest.mark.slow
    async def test_sustained_load_endurance(self, stress_test_db, performance_monitor):
        """Test sustained load over extended period"""
        print(f"\n⏱️ Starting sustained load endurance test (shortened for CI)")
        
        performance_monitor.start_monitoring()
        
        # Reduced duration for CI environment (30 seconds instead of 5 minutes)
        test_duration_seconds = 30
        batch_interval_seconds = 2
        records_per_batch = 1000
        
        print(f"  Running sustained load for {test_duration_seconds} seconds")
        print(f"  {records_per_batch:,} records every {batch_interval_seconds} seconds")
        
        start_time = time.time()
        batch_number = 0
        total_processed = 0
        
        while (time.time() - start_time) < test_duration_seconds:
            batch_number += 1
            batch_start = time.time()
            
            # Generate batch
            batch_data = []
            base_time = datetime.utcnow()
            
            for i in range(records_per_batch):
                record_id = (batch_number - 1) * records_per_batch + i
                api_call = ApiCall(
                    request_id=f'SUSTAINED_{batch_number:04d}_{i:04d}',
                    event_log_id=f'SUSTAINED_ELF_{batch_number:04d}',
                    event_type='RestApi',
                    timestamp=base_time + timedelta(milliseconds=i),
                    organization_id='00D1U0000012Rk1',
                    user_id=f'0051U000004{record_id % 100:02d}ABC',
                    uri=f'/api/sustained/{batch_number}/{i}',
                    method=random.choice(['GET', 'POST']),
                    status_code=200,
                    run_time=random.randint(10, 100),
                    client_ip=f'10.0.{batch_number % 256}.{i % 256}'
                )
                batch_data.append(api_call)
            
            # Process batch
            run_id = await stress_test_db.start_processing_run({
                'test_type': 'sustained_load',
                'batch_number': batch_number,
                'batch_size': len(batch_data)
            })
            
            result = await stress_test_db.bulk_insert_api_calls(batch_data, run_id)
            
            if result.success:
                total_processed += len(batch_data)
                await stress_test_db.complete_processing_run(run_id, 'completed', 1, len(batch_data), 0)
            else:
                await stress_test_db.complete_processing_run(run_id, 'failed', 1, 0, len(batch_data))
            
            batch_duration = time.time() - batch_start
            memory_info = performance_monitor.get_current_memory_usage()
            
            print(f"  Batch {batch_number}: {len(batch_data):,} records in {batch_duration:.2f}s "
                  f"(Total: {total_processed:,}) Memory: {memory_info['current_mb']:.1f}MB")
            
            # Cleanup
            del batch_data
            gc.collect()
            
            # Wait for next interval
            elapsed = time.time() - batch_start
            if elapsed < batch_interval_seconds:
                await asyncio.sleep(batch_interval_seconds - elapsed)
        
        actual_duration = time.time() - start_time
        final_metrics = performance_monitor.stop_monitoring()
        
        print(f"\n📊 SUSTAINED LOAD ENDURANCE RESULTS:")
        print(f"   Test Duration: {actual_duration:.2f} seconds")
        print(f"   Batches Processed: {batch_number}")
        print(f"   Total Records: {total_processed:,}")
        print(f"   Average Rate: {total_processed / actual_duration:,.0f} records/second")
        print(f"   Peak Memory: {final_metrics['peak_memory_mb']:.1f} MB")
        print(f"   Memory Stability: {final_metrics.get('memory_stable', 'N/A')}")
        
        # Endurance assertions
        expected_batches = test_duration_seconds // batch_interval_seconds
        assert batch_number >= expected_batches * 0.8, \
            f"Should complete at least 80% of expected batches: {batch_number}/{expected_batches}"
        assert total_processed >= expected_batches * records_per_batch * 0.8, \
            f"Should process at least 80% of expected records: {total_processed:,}"


class PerformanceMonitor:
    """Performance monitoring helper for stress tests"""
    
    def __init__(self):
        self.process = psutil.Process()
        self.monitoring = False
        self.start_time = None
        self.metrics_history = []
        self.monitor_thread = None
        self.stop_event = threading.Event()
    
    def start_monitoring(self):
        """Start performance monitoring"""
        self.monitoring = True
        self.start_time = time.time()
        self.metrics_history = []
        self.stop_event.clear()
        
        # Start monitoring thread
        self.monitor_thread = threading.Thread(target=self._monitor_loop)
        self.monitor_thread.daemon = True
        self.monitor_thread.start()
    
    def stop_monitoring(self) -> Dict[str, Any]:
        """Stop monitoring and return summary metrics"""
        self.monitoring = False
        self.stop_event.set()
        
        if self.monitor_thread:
            self.monitor_thread.join(timeout=1.0)
        
        if not self.metrics_history:
            return {'error': 'No metrics collected'}
        
        # Calculate summary statistics
        memory_values = [m['memory_mb'] for m in self.metrics_history]
        cpu_values = [m['cpu_percent'] for m in self.metrics_history]
        
        return {
            'duration_seconds': time.time() - self.start_time,
            'samples_collected': len(self.metrics_history),
            'peak_memory_mb': max(memory_values),
            'avg_memory_mb': sum(memory_values) / len(memory_values),
            'min_memory_mb': min(memory_values),
            'peak_cpu_percent': max(cpu_values),
            'avg_cpu_percent': sum(cpu_values) / len(cpu_values),
            'memory_stable': self._is_memory_stable(memory_values)
        }
    
    def get_current_memory_usage(self) -> Dict[str, float]:
        """Get current memory usage"""
        try:
            memory_info = self.process.memory_info()
            return {
                'current_mb': memory_info.rss / 1024 / 1024,
                'virtual_mb': memory_info.vms / 1024 / 1024
            }
        except Exception:
            return {'current_mb': 0, 'virtual_mb': 0}
    
    def _monitor_loop(self):
        """Background monitoring loop"""
        while not self.stop_event.wait(0.5):  # Sample every 500ms
            try:
                memory_info = self.process.memory_info()
                cpu_percent = self.process.cpu_percent()
                
                metric = {
                    'timestamp': time.time(),
                    'memory_mb': memory_info.rss / 1024 / 1024,
                    'virtual_mb': memory_info.vms / 1024 / 1024,
                    'cpu_percent': cpu_percent
                }
                
                self.metrics_history.append(metric)
                
                # Keep history manageable
                if len(self.metrics_history) > 1000:
                    self.metrics_history = self.metrics_history[-500:]
                    
            except Exception:
                pass  # Continue monitoring despite errors
    
    def _is_memory_stable(self, memory_values: List[float]) -> bool:
        """Check if memory usage is stable (not continuously growing)"""
        if len(memory_values) < 10:
            return True
        
        # Check if there's a clear upward trend
        recent_values = memory_values[-10:]
        first_half = recent_values[:5]
        second_half = recent_values[5:]
        
        avg_first = sum(first_half) / len(first_half)
        avg_second = sum(second_half) / len(second_half)
        
        # Memory is stable if growth is less than 20%
        growth_rate = (avg_second - avg_first) / avg_first
        return growth_rate < 0.2