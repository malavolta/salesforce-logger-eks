"""
Comprehensive Memory Usage Profiling Tests
Tests memory usage patterns, leak detection, and optimization validation
"""
import pytest
import asyncio
import asyncpg
import time
import psutil
import gc
import sys
import tracemalloc
import json
import threading
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from collections import defaultdict
import weakref

from src.services.data_processor import DataProcessor
from src.models.api_call import ApiCall
from tests.fixtures.sample_data import create_performance_test_data


class TestMemoryProfiling:
    """Comprehensive memory profiling tests"""

    @pytest.fixture
    async def memory_profiling_db(self, test_env_vars, clean_database):
        """Set up database for memory profiling"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.fixture
    def memory_profiler(self):
        """Create memory profiling helper"""
        return MemoryProfiler()

    @pytest.mark.asyncio
    async def test_memory_usage_linear_scaling(self, memory_profiling_db, memory_profiler):
        """Test that memory usage scales linearly with data size"""
        print(f"\n📊 Testing memory usage linear scaling")
        
        # Test different batch sizes to analyze memory scaling
        test_sizes = [1000, 5000, 10000, 20000, 50000]
        memory_measurements = []
        
        for batch_size in test_sizes:
            print(f"  Testing batch size: {batch_size:,} records")
            
            # Force garbage collection before measurement
            gc.collect()
            
            # Start memory tracking
            memory_profiler.start_profiling(f"batch_size_{batch_size}")
            initial_memory = memory_profiler.get_current_memory()
            
            # Generate test data
            test_data = create_performance_test_data(batch_size)
            after_generation_memory = memory_profiler.get_current_memory()
            
            # Update request IDs for uniqueness
            for i, record in enumerate(test_data):
                record.request_id = f'SCALING_{batch_size}_{i:06d}'
            
            # Process data
            run_id = await memory_profiling_db.start_processing_run({
                'test_type': 'memory_scaling',
                'batch_size': batch_size
            })
            
            result = await memory_profiling_db.bulk_insert_api_calls(test_data, run_id)
            assert result.success, f"Batch size {batch_size} should succeed"
            
            await memory_profiling_db.complete_processing_run(run_id, 'completed', 1, len(test_data), 0)
            
            after_processing_memory = memory_profiler.get_current_memory()
            
            # Cleanup
            del test_data
            gc.collect()
            final_memory = memory_profiler.get_current_memory()
            
            memory_profiler.stop_profiling()
            
            # Calculate memory usage
            generation_memory = after_generation_memory - initial_memory
            processing_memory = after_processing_memory - after_generation_memory
            cleanup_effectiveness = after_processing_memory - final_memory
            
            measurement = {
                'batch_size': batch_size,
                'initial_memory_mb': initial_memory,
                'generation_memory_mb': generation_memory,
                'processing_memory_mb': processing_memory,
                'cleanup_effectiveness_mb': cleanup_effectiveness,
                'memory_per_record_kb': (generation_memory * 1024) / batch_size,
                'processing_overhead_kb': (processing_memory * 1024) / batch_size
            }
            memory_measurements.append(measurement)
            
            print(f"    Memory per record: {measurement['memory_per_record_kb']:.2f} KB")
            print(f"    Processing overhead: {measurement['processing_overhead_kb']:.2f} KB")
            print(f"    Cleanup effectiveness: {cleanup_effectiveness:.1f} MB")
        
        # Analyze scaling linearity
        print(f"\n📈 MEMORY SCALING ANALYSIS:")
        
        # Calculate memory per record for different batch sizes
        memory_per_record_values = [m['memory_per_record_kb'] for m in memory_measurements]
        avg_memory_per_record = sum(memory_per_record_values) / len(memory_per_record_values)
        memory_variance = sum((x - avg_memory_per_record) ** 2 for x in memory_per_record_values) / len(memory_per_record_values)
        memory_std_dev = memory_variance ** 0.5
        
        print(f"   Average memory per record: {avg_memory_per_record:.2f} KB")
        print(f"   Memory variance: {memory_variance:.2f}")
        print(f"   Memory std deviation: {memory_std_dev:.2f} KB")
        print(f"   Coefficient of variation: {(memory_std_dev / avg_memory_per_record) * 100:.1f}%")
        
        # Test linearity - memory per record should be relatively consistent
        cv = (memory_std_dev / avg_memory_per_record) * 100
        assert cv < 30, f"Memory scaling not linear enough: CV={cv:.1f}% (should be <30%)"
        assert avg_memory_per_record < 50, f"Memory per record too high: {avg_memory_per_record:.2f} KB"
        
        # Cleanup should be effective
        avg_cleanup = sum(m['cleanup_effectiveness_mb'] for m in memory_measurements) / len(memory_measurements)
        assert avg_cleanup > 0, "Memory cleanup should be effective"

    @pytest.mark.asyncio
    async def test_memory_leak_detection(self, memory_profiling_db, memory_profiler):
        """Test for memory leaks during repeated operations"""
        print(f"\n🔍 Testing memory leak detection")
        
        memory_profiler.start_profiling("memory_leak_detection")
        
        # Perform repeated operations and monitor memory growth
        num_iterations = 20
        records_per_iteration = 2000
        memory_snapshots = []
        
        for iteration in range(num_iterations):
            iteration_start_memory = memory_profiler.get_current_memory()
            
            # Generate data
            test_data = create_performance_test_data(records_per_iteration)
            for i, record in enumerate(test_data):
                record.request_id = f'LEAK_TEST_{iteration:03d}_{i:05d}'
            
            # Process data
            run_id = await memory_profiling_db.start_processing_run({
                'test_type': 'memory_leak_detection',
                'iteration': iteration
            })
            
            result = await memory_profiling_db.bulk_insert_api_calls(test_data, run_id)
            assert result.success, f"Iteration {iteration} should succeed"
            
            await memory_profiling_db.complete_processing_run(run_id, 'completed', 1, len(test_data), 0)
            
            # Force cleanup
            del test_data
            gc.collect()
            
            iteration_end_memory = memory_profiler.get_current_memory()
            memory_change = iteration_end_memory - iteration_start_memory
            
            memory_snapshots.append({
                'iteration': iteration,
                'start_memory_mb': iteration_start_memory,
                'end_memory_mb': iteration_end_memory,
                'memory_change_mb': memory_change
            })
            
            print(f"  Iteration {iteration + 1}/{num_iterations}: "
                  f"Memory change: {memory_change:+.2f} MB "
                  f"(Total: {iteration_end_memory:.1f} MB)")
        
        memory_profiler.stop_profiling()
        
        # Analyze memory leak patterns
        print(f"\n🔍 MEMORY LEAK ANALYSIS:")
        
        # Calculate memory growth trend
        memory_values = [s['end_memory_mb'] for s in memory_snapshots]
        memory_changes = [s['memory_change_mb'] for s in memory_snapshots]
        
        # Linear regression to detect growth trend
        n = len(memory_values)
        sum_x = sum(range(n))
        sum_y = sum(memory_values)
        sum_xy = sum(i * memory_values[i] for i in range(n))
        sum_x2 = sum(i * i for i in range(n))
        
        slope = (n * sum_xy - sum_x * sum_y) / (n * sum_x2 - sum_x * sum_x)
        
        # Calculate statistics
        avg_memory_change = sum(memory_changes) / len(memory_changes)
        positive_changes = [c for c in memory_changes if c > 0]
        negative_changes = [c for c in memory_changes if c < 0]
        
        print(f"   Memory growth slope: {slope:.3f} MB/iteration")
        print(f"   Average memory change: {avg_memory_change:+.3f} MB")
        print(f"   Positive changes: {len(positive_changes)}/{n}")
        print(f"   Negative changes: {len(negative_changes)}/{n}")
        print(f"   Total memory growth: {memory_values[-1] - memory_values[0]:+.2f} MB")
        
        # Memory leak assertions
        assert slope < 0.5, f"Potential memory leak: growth slope {slope:.3f} MB/iteration"
        assert abs(avg_memory_change) < 1.0, f"Average memory change too high: {avg_memory_change:.3f} MB"
        
        # Most iterations should not show significant memory growth
        significant_growth_count = sum(1 for c in memory_changes if c > 5.0)
        assert significant_growth_count < n * 0.2, \
            f"Too many iterations with significant memory growth: {significant_growth_count}/{n}"

    @pytest.mark.asyncio
    async def test_memory_peak_and_recovery(self, memory_profiling_db, memory_profiler):
        """Test memory peak usage and recovery patterns"""
        print(f"\n⛰️ Testing memory peak and recovery patterns")
        
        memory_profiler.start_profiling("memory_peak_recovery")
        
        # Measure baseline memory
        baseline_memory = memory_profiler.get_current_memory()
        print(f"  Baseline memory: {baseline_memory:.1f} MB")
        
        # Test progressively larger loads
        load_sizes = [5000, 15000, 30000, 50000, 75000]
        peak_measurements = []
        
        for load_size in load_sizes:
            print(f"  Testing load size: {load_size:,} records")
            
            pre_load_memory = memory_profiler.get_current_memory()
            
            # Generate large load
            large_dataset = create_performance_test_data(load_size)
            for i, record in enumerate(large_dataset):
                record.request_id = f'PEAK_TEST_{load_size}_{i:06d}'
            
            peak_memory_after_generation = memory_profiler.get_current_memory()
            
            # Process load
            run_id = await memory_profiling_db.start_processing_run({
                'test_type': 'memory_peak_recovery',
                'load_size': load_size
            })
            
            # Process in chunks to simulate real-world scenario
            chunk_size = 5000
            peak_memory_during_processing = pre_load_memory
            
            for chunk_start in range(0, len(large_dataset), chunk_size):
                chunk = large_dataset[chunk_start:chunk_start + chunk_size]
                result = await memory_profiling_db.bulk_insert_api_calls(chunk, run_id)
                assert result.success, f"Chunk processing should succeed"
                
                current_memory = memory_profiler.get_current_memory()
                peak_memory_during_processing = max(peak_memory_during_processing, current_memory)
            
            await memory_profiling_db.complete_processing_run(run_id, 'completed', 1, len(large_dataset), 0)
            
            # Force cleanup
            del large_dataset
            gc.collect()
            
            # Wait for memory to settle
            await asyncio.sleep(1)
            post_cleanup_memory = memory_profiler.get_current_memory()
            
            # Additional aggressive cleanup
            gc.collect()
            await asyncio.sleep(0.5)
            final_memory = memory_profiler.get_current_memory()
            
            measurement = {
                'load_size': load_size,
                'pre_load_memory_mb': pre_load_memory,
                'peak_generation_memory_mb': peak_memory_after_generation,
                'peak_processing_memory_mb': peak_memory_during_processing,
                'post_cleanup_memory_mb': post_cleanup_memory,
                'final_memory_mb': final_memory,
                'peak_increase_mb': peak_memory_during_processing - pre_load_memory,
                'recovery_efficiency': (peak_memory_during_processing - final_memory) / max(1, peak_memory_during_processing - pre_load_memory)
            }
            peak_measurements.append(measurement)
            
            print(f"    Peak increase: {measurement['peak_increase_mb']:.1f} MB")
            print(f"    Recovery efficiency: {measurement['recovery_efficiency']:.2f}")
            print(f"    Final memory: {final_memory:.1f} MB")
        
        memory_profiler.stop_profiling()
        
        print(f"\n⛰️ MEMORY PEAK AND RECOVERY ANALYSIS:")
        
        # Analyze peak scaling
        peak_increases = [m['peak_increase_mb'] for m in peak_measurements]
        recovery_efficiencies = [m['recovery_efficiency'] for m in peak_measurements]
        
        avg_recovery_efficiency = sum(recovery_efficiencies) / len(recovery_efficiencies)
        max_peak_increase = max(peak_increases)
        
        print(f"   Maximum peak increase: {max_peak_increase:.1f} MB")
        print(f"   Average recovery efficiency: {avg_recovery_efficiency:.2f}")
        print(f"   Memory return to baseline: {peak_measurements[-1]['final_memory_mb'] - baseline_memory:+.1f} MB")
        
        # Performance assertions
        assert max_peak_increase < 1000, f"Peak memory increase too high: {max_peak_increase:.1f} MB"
        assert avg_recovery_efficiency > 0.7, f"Memory recovery efficiency too low: {avg_recovery_efficiency:.2f}"
        
        # Should return close to baseline
        final_vs_baseline = peak_measurements[-1]['final_memory_mb'] - baseline_memory
        assert abs(final_vs_baseline) < 50, f"Memory not returning to baseline: {final_vs_baseline:+.1f} MB"

    @pytest.mark.asyncio
    async def test_concurrent_memory_usage(self, memory_profiling_db, memory_profiler):
        """Test memory usage patterns under concurrent operations"""
        print(f"\n🧵 Testing concurrent memory usage patterns")
        
        memory_profiler.start_profiling("concurrent_memory_usage")
        
        async def concurrent_memory_worker(worker_id: int, records_per_worker: int = 3000):
            """Worker that processes data while monitoring memory"""
            worker_start_memory = memory_profiler.get_current_memory()
            
            # Generate worker data
            worker_data = create_performance_test_data(records_per_worker)
            for i, record in enumerate(worker_data):
                record.request_id = f'CONCURRENT_MEM_{worker_id:03d}_{i:05d}'
            
            after_generation_memory = memory_profiler.get_current_memory()
            
            # Process data
            run_id = await memory_profiling_db.start_processing_run({
                'test_type': 'concurrent_memory',
                'worker_id': worker_id,
                'records': records_per_worker
            })
            
            result = await memory_profiling_db.bulk_insert_api_calls(worker_data, run_id)
            
            peak_memory = memory_profiler.get_current_memory()
            
            await memory_profiling_db.complete_processing_run(run_id, 'completed', 1, len(worker_data), 0)
            
            # Cleanup
            del worker_data
            gc.collect()
            
            final_memory = memory_profiler.get_current_memory()
            
            return {
                'worker_id': worker_id,
                'success': result.success,
                'start_memory_mb': worker_start_memory,
                'generation_memory_mb': after_generation_memory,
                'peak_memory_mb': peak_memory,
                'final_memory_mb': final_memory,
                'memory_used_mb': peak_memory - worker_start_memory,
                'memory_recovered_mb': peak_memory - final_memory
            }
        
        # Run concurrent workers
        num_workers = 10
        records_per_worker = 3000
        
        baseline_memory = memory_profiler.get_current_memory()
        print(f"  Starting {num_workers} concurrent workers with {records_per_worker:,} records each")
        print(f"  Baseline memory: {baseline_memory:.1f} MB")
        
        start_time = time.time()
        tasks = [concurrent_memory_worker(i, records_per_worker) for i in range(num_workers)]
        worker_results = await asyncio.gather(*tasks)
        duration = time.time() - start_time
        
        # Force final cleanup
        gc.collect()
        await asyncio.sleep(1)
        final_system_memory = memory_profiler.get_current_memory()
        
        memory_profiler.stop_profiling()
        
        # Analyze concurrent memory usage
        successful_workers = [r for r in worker_results if r['success']]
        memory_used_values = [r['memory_used_mb'] for r in successful_workers]
        memory_recovered_values = [r['memory_recovered_mb'] for r in successful_workers]
        
        total_memory_used = sum(memory_used_values)
        total_memory_recovered = sum(memory_recovered_values)
        avg_memory_per_worker = total_memory_used / len(successful_workers)
        recovery_rate = total_memory_recovered / max(1, total_memory_used)
        
        print(f"\n🧵 CONCURRENT MEMORY ANALYSIS:")
        print(f"   Successful workers: {len(successful_workers)}/{num_workers}")
        print(f"   Total duration: {duration:.2f} seconds")
        print(f"   Total memory used: {total_memory_used:.1f} MB")
        print(f"   Average memory per worker: {avg_memory_per_worker:.1f} MB")
        print(f"   Memory recovery rate: {recovery_rate:.2f}")
        print(f"   System memory change: {final_system_memory - baseline_memory:+.1f} MB")
        
        # Concurrent memory assertions
        assert len(successful_workers) >= num_workers * 0.9, \
            f"Too many worker failures: {len(successful_workers)}/{num_workers}"
        assert avg_memory_per_worker < 200, f"Average worker memory too high: {avg_memory_per_worker:.1f} MB"
        assert recovery_rate > 0.6, f"Memory recovery rate too low: {recovery_rate:.2f}"
        
        # System should not retain excessive memory
        system_memory_growth = final_system_memory - baseline_memory
        assert system_memory_growth < 100, f"Excessive system memory growth: {system_memory_growth:.1f} MB"

    @pytest.mark.asyncio
    async def test_garbage_collection_effectiveness(self, memory_profiling_db, memory_profiler):
        """Test garbage collection effectiveness"""
        print(f"\n🗑️ Testing garbage collection effectiveness")
        
        memory_profiler.start_profiling("garbage_collection_test")
        
        # Enable detailed garbage collection tracking
        initial_gc_counts = gc.get_counts()
        
        # Create objects that should be garbage collected
        test_cycles = 10
        objects_per_cycle = 5000
        gc_effectiveness_measurements = []
        
        for cycle in range(test_cycles):
            cycle_start_memory = memory_profiler.get_current_memory()
            
            # Create objects that reference each other (potential circular references)
            test_objects = []
            large_data_objects = []
            
            for i in range(objects_per_cycle):
                # Create ApiCall objects
                api_call = ApiCall(
                    request_id=f'GC_TEST_{cycle:03d}_{i:05d}',
                    event_log_id=f'GC_ELF_{cycle:03d}',
                    event_type='RestApi',
                    timestamp=datetime.utcnow(),
                    organization_id='00D1U0000012Rk1',
                    user_id=f'0051U000004{i % 100:02d}ABC',
                    uri=f'/api/gc/test/{cycle}/{i}',
                    method='GET',
                    status_code=200,
                    client_ip='192.168.1.100'
                )
                test_objects.append(api_call)
                
                # Create large data objects to increase memory pressure
                large_data = {'data': 'X' * 1000, 'reference': api_call}
                large_data_objects.append(large_data)
                
                # Create circular references
                if i > 0:
                    test_objects[i].previous = test_objects[i-1]
                    test_objects[i-1].next = test_objects[i]
            
            after_creation_memory = memory_profiler.get_current_memory()
            
            # Get GC stats before cleanup
            gc_before = gc.get_counts()
            
            # Remove references (but keep circular references)
            del test_objects
            del large_data_objects
            
            # Memory before GC
            before_gc_memory = memory_profiler.get_current_memory()
            
            # Force garbage collection
            collected_objects = []
            for generation in range(3):
                collected = gc.collect(generation)
                collected_objects.append(collected)
            
            after_gc_memory = memory_profiler.get_current_memory()
            gc_after = gc.get_counts()
            
            # Calculate effectiveness
            memory_created = after_creation_memory - cycle_start_memory
            memory_freed_before_gc = after_creation_memory - before_gc_memory
            memory_freed_by_gc = before_gc_memory - after_gc_memory
            total_memory_freed = memory_freed_before_gc + memory_freed_by_gc
            gc_effectiveness = total_memory_freed / max(1, memory_created)
            
            measurement = {
                'cycle': cycle,
                'objects_created': objects_per_cycle * 2,  # api_calls + large_data
                'memory_created_mb': memory_created,
                'memory_freed_before_gc_mb': memory_freed_before_gc,
                'memory_freed_by_gc_mb': memory_freed_by_gc,
                'total_memory_freed_mb': total_memory_freed,
                'gc_effectiveness': gc_effectiveness,
                'objects_collected': sum(collected_objects),
                'gc_counts_before': gc_before,
                'gc_counts_after': gc_after
            }
            gc_effectiveness_measurements.append(measurement)
            
            print(f"  Cycle {cycle + 1}: GC effectiveness: {gc_effectiveness:.2f}, "
                  f"Objects collected: {sum(collected_objects):,}, "
                  f"Memory freed: {total_memory_freed:.1f} MB")
        
        memory_profiler.stop_profiling()
        
        # Analyze GC effectiveness
        print(f"\n🗑️ GARBAGE COLLECTION ANALYSIS:")
        
        avg_effectiveness = sum(m['gc_effectiveness'] for m in gc_effectiveness_measurements) / len(gc_effectiveness_measurements)
        total_objects_collected = sum(m['objects_collected'] for m in gc_effectiveness_measurements)
        total_memory_freed = sum(m['total_memory_freed_mb'] for m in gc_effectiveness_measurements)
        
        final_gc_counts = gc.get_counts()
        gc_counts_change = [final_gc_counts[i] - initial_gc_counts[i] for i in range(3)]
        
        print(f"   Average GC effectiveness: {avg_effectiveness:.2f}")
        print(f"   Total objects collected: {total_objects_collected:,}")
        print(f"   Total memory freed: {total_memory_freed:.1f} MB")
        print(f"   GC counts change: {gc_counts_change}")
        
        # GC effectiveness assertions
        assert avg_effectiveness > 0.7, f"GC effectiveness too low: {avg_effectiveness:.2f}"
        assert total_objects_collected > 0, "GC should collect some objects"
        assert total_memory_freed > 10, f"Should free significant memory: {total_memory_freed:.1f} MB"

    @pytest.mark.asyncio
    async def test_memory_fragmentation_analysis(self, memory_profiling_db, memory_profiler):
        """Test memory fragmentation patterns"""
        print(f"\n🧩 Testing memory fragmentation analysis")
        
        memory_profiler.start_profiling("memory_fragmentation")
        
        # Test memory allocation/deallocation patterns that might cause fragmentation
        fragmentation_test_cycles = 15
        allocation_sizes = [1000, 5000, 10000, 2000, 8000]  # Varied sizes to promote fragmentation
        
        fragmentation_measurements = []
        
        for cycle in range(fragmentation_test_cycles):
            cycle_start_memory = memory_profiler.get_current_memory()
            
            # Allocate objects of various sizes
            allocated_objects = []
            
            for size in allocation_sizes:
                # Create differently sized data sets
                data_set = create_performance_test_data(size)
                for i, record in enumerate(data_set):
                    record.request_id = f'FRAG_{cycle:03d}_{size:05d}_{i:05d}'
                
                allocated_objects.append(data_set)
            
            peak_memory = memory_profiler.get_current_memory()
            
            # Deallocate in different order (not LIFO) to promote fragmentation
            # Remove every other allocation first
            for i in range(0, len(allocated_objects), 2):
                del allocated_objects[i]
                allocated_objects[i] = None
            
            after_partial_dealloc = memory_profiler.get_current_memory()
            gc.collect()
            after_partial_gc = memory_profiler.get_current_memory()
            
            # Remove remaining allocations
            allocated_objects.clear()
            gc.collect()
            
            final_memory = memory_profiler.get_current_memory()
            
            # Calculate fragmentation indicators
            total_allocated = peak_memory - cycle_start_memory
            partial_freed = peak_memory - after_partial_gc
            total_freed = peak_memory - final_memory
            
            fragmentation_indicator = (partial_freed / max(1, total_allocated)) if total_allocated > 0 else 0
            recovery_efficiency = (total_freed / max(1, total_allocated)) if total_allocated > 0 else 0
            
            measurement = {
                'cycle': cycle,
                'total_allocated_mb': total_allocated,
                'partial_freed_mb': partial_freed,
                'total_freed_mb': total_freed,
                'fragmentation_indicator': fragmentation_indicator,
                'recovery_efficiency': recovery_efficiency,
                'memory_retained_mb': peak_memory - final_memory
            }
            fragmentation_measurements.append(measurement)
            
            print(f"  Cycle {cycle + 1}: Recovery efficiency: {recovery_efficiency:.2f}, "
                  f"Fragmentation indicator: {fragmentation_indicator:.2f}")
        
        memory_profiler.stop_profiling()
        
        # Analyze fragmentation patterns
        print(f"\n🧩 MEMORY FRAGMENTATION ANALYSIS:")
        
        avg_recovery_efficiency = sum(m['recovery_efficiency'] for m in fragmentation_measurements) / len(fragmentation_measurements)
        avg_fragmentation_indicator = sum(m['fragmentation_indicator'] for m in fragmentation_measurements) / len(fragmentation_measurements)
        total_retained = sum(m['memory_retained_mb'] for m in fragmentation_measurements)
        
        # Look for trends in recovery efficiency (should not degrade significantly over time)
        early_measurements = fragmentation_measurements[:5]
        late_measurements = fragmentation_measurements[-5:]
        
        early_avg_recovery = sum(m['recovery_efficiency'] for m in early_measurements) / len(early_measurements)
        late_avg_recovery = sum(m['recovery_efficiency'] for m in late_measurements) / len(late_measurements)
        recovery_degradation = early_avg_recovery - late_avg_recovery
        
        print(f"   Average recovery efficiency: {avg_recovery_efficiency:.2f}")
        print(f"   Average fragmentation indicator: {avg_fragmentation_indicator:.2f}")
        print(f"   Total memory retained: {total_retained:.1f} MB")
        print(f"   Recovery degradation over time: {recovery_degradation:+.3f}")
        
        # Fragmentation assertions
        assert avg_recovery_efficiency > 0.8, f"Recovery efficiency too low: {avg_recovery_efficiency:.2f}"
        assert recovery_degradation < 0.1, f"Recovery degradation too high: {recovery_degradation:.3f}"
        assert total_retained < 200, f"Too much memory retained: {total_retained:.1f} MB"


class MemoryProfiler:
    """Memory profiling helper with detailed tracking"""
    
    def __init__(self):
        self.process = psutil.Process()
        self.profiling_sessions = {}
        self.current_session = None
        self.tracemalloc_enabled = False
    
    def start_profiling(self, session_name: str):
        """Start a memory profiling session"""
        if not self.tracemalloc_enabled:
            tracemalloc.start()
            self.tracemalloc_enabled = True
        
        self.current_session = session_name
        self.profiling_sessions[session_name] = {
            'start_time': time.time(),
            'start_memory': self.get_current_memory(),
            'snapshots': [],
            'tracemalloc_start': tracemalloc.take_snapshot()
        }
    
    def stop_profiling(self) -> Dict[str, Any]:
        """Stop profiling and return session results"""
        if not self.current_session:
            return {}
        
        session = self.profiling_sessions[self.current_session]
        session['end_time'] = time.time()
        session['end_memory'] = self.get_current_memory()
        session['duration'] = session['end_time'] - session['start_time']
        session['memory_delta'] = session['end_memory'] - session['start_memory']
        
        if self.tracemalloc_enabled:
            session['tracemalloc_end'] = tracemalloc.take_snapshot()
            session['tracemalloc_stats'] = self._analyze_tracemalloc_diff(
                session['tracemalloc_start'], 
                session['tracemalloc_end']
            )
        
        results = session.copy()
        self.current_session = None
        
        return results
    
    def get_current_memory(self) -> float:
        """Get current memory usage in MB"""
        try:
            return self.process.memory_info().rss / 1024 / 1024
        except Exception:
            return 0.0
    
    def take_snapshot(self, label: str = None):
        """Take a memory snapshot"""
        if not self.current_session:
            return
        
        snapshot = {
            'timestamp': time.time(),
            'memory_mb': self.get_current_memory(),
            'label': label
        }
        
        if self.tracemalloc_enabled:
            snapshot['tracemalloc'] = tracemalloc.take_snapshot()
        
        self.profiling_sessions[self.current_session]['snapshots'].append(snapshot)
    
    def get_memory_stats(self) -> Dict[str, Any]:
        """Get detailed memory statistics"""
        try:
            memory_info = self.process.memory_info()
            memory_percent = self.process.memory_percent()
            
            # Get system memory info
            system_memory = psutil.virtual_memory()
            
            return {
                'process_memory_mb': memory_info.rss / 1024 / 1024,
                'process_virtual_mb': memory_info.vms / 1024 / 1024,
                'process_memory_percent': memory_percent,
                'system_total_mb': system_memory.total / 1024 / 1024,
                'system_available_mb': system_memory.available / 1024 / 1024,
                'system_used_percent': system_memory.percent,
                'gc_counts': gc.get_counts()
            }
        except Exception:
            return {}
    
    def _analyze_tracemalloc_diff(self, start_snapshot, end_snapshot) -> Dict[str, Any]:
        """Analyze tracemalloc snapshot differences"""
        try:
            top_stats = end_snapshot.compare_to(start_snapshot, 'lineno')
            
            # Get top memory allocations
            top_allocations = []
            for stat in top_stats[:10]:  # Top 10
                top_allocations.append({
                    'file': stat.traceback.format()[0] if stat.traceback.format() else 'unknown',
                    'size_mb': stat.size_diff / 1024 / 1024,
                    'count_diff': stat.count_diff
                })
            
            total_size_diff = sum(stat.size_diff for stat in top_stats)
            
            return {
                'total_size_diff_mb': total_size_diff / 1024 / 1024,
                'top_allocations': top_allocations,
                'num_traced_files': len(top_stats)
            }
        except Exception:
            return {'error': 'Failed to analyze tracemalloc diff'}
    
    def generate_memory_report(self, session_name: str = None) -> str:
        """Generate a detailed memory report"""
        if session_name and session_name in self.profiling_sessions:
            session = self.profiling_sessions[session_name]
        elif self.current_session and self.current_session in self.profiling_sessions:
            session = self.profiling_sessions[self.current_session]
        else:
            return "No profiling session found"
        
        report_lines = [
            f"Memory Profiling Report: {session_name or self.current_session}",
            "=" * 50,
            f"Duration: {session.get('duration', 0):.2f} seconds",
            f"Memory Delta: {session.get('memory_delta', 0):+.2f} MB",
            f"Start Memory: {session.get('start_memory', 0):.2f} MB",
            f"End Memory: {session.get('end_memory', 0):.2f} MB",
            f"Snapshots Taken: {len(session.get('snapshots', []))}",
        ]
        
        # Add tracemalloc stats if available
        if 'tracemalloc_stats' in session:
            stats = session['tracemalloc_stats']
            report_lines.extend([
                "",
                "Tracemalloc Analysis:",
                f"  Total Size Diff: {stats.get('total_size_diff_mb', 0):+.2f} MB",
                f"  Files Tracked: {stats.get('num_traced_files', 0)}",
            ])
            
            if 'top_allocations' in stats:
                report_lines.append("  Top Allocations:")
                for alloc in stats['top_allocations'][:5]:
                    report_lines.append(f"    {alloc['size_mb']:+.2f} MB: {alloc['file']}")
        
        return "\n".join(report_lines)