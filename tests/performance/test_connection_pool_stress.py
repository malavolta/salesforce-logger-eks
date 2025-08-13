"""
Comprehensive Database Connection Pool Stress Tests
Tests connection pooling under various load conditions, connection exhaustion, and recovery scenarios
"""
import pytest
import asyncio
import asyncpg
import time
import random
import threading
from datetime import datetime, timedelta
from typing import Dict, Any, List, Optional, Tuple
from collections import defaultdict
import statistics

from src.services.data_processor import DataProcessor
from src.models.api_call import ApiCall


class TestConnectionPoolStress:
    """Comprehensive database connection pool stress tests"""

    @pytest.fixture
    async def pool_stress_db(self, test_env_vars, clean_database):
        """Set up database for connection pool stress testing"""
        data_processor = DataProcessor()
        await data_processor.create_pool()
        await data_processor.ensure_database_schema()
        yield data_processor
        await data_processor.close()

    @pytest.fixture
    def connection_monitor(self):
        """Create connection pool monitoring helper"""
        return ConnectionPoolMonitor()

    @pytest.mark.asyncio
    async def test_high_concurrency_connection_stress(self, pool_stress_db, connection_monitor):
        """Test connection pool under high concurrency load"""
        print(f"\n🔗 Testing high concurrency connection stress")
        
        connection_monitor.start_monitoring(pool_stress_db.pool)
        
        async def concurrent_connection_worker(worker_id: int, operations_count: int = 100):
            """Worker that performs many database operations"""
            worker_stats = {
                'worker_id': worker_id,
                'operations_attempted': 0,
                'operations_successful': 0,
                'operations_failed': 0,
                'total_connection_time': 0,
                'total_query_time': 0,
                'errors': []
            }
            
            for op_num in range(operations_count):
                worker_stats['operations_attempted'] += 1
                
                try:
                    connection_start = time.time()
                    
                    # Acquire connection from pool
                    async with pool_stress_db.pool.acquire() as conn:
                        connection_acquired = time.time()
                        connection_time = connection_acquired - connection_start
                        worker_stats['total_connection_time'] += connection_time
                        
                        # Perform various types of database operations
                        query_start = time.time()
                        
                        # Mix of operations to stress different aspects
                        operation_type = random.choice(['count', 'select', 'insert_check', 'complex_query'])
                        
                        if operation_type == 'count':
                            result = await conn.fetchval("SELECT COUNT(*) FROM api_calls")
                        elif operation_type == 'select':
                            result = await conn.fetch(
                                "SELECT * FROM api_calls WHERE organization_id = $1 LIMIT 10",
                                '00D1U0000012Rk1'
                            )
                        elif operation_type == 'insert_check':
                            # Check if we can insert (without actually inserting)
                            result = await conn.fetchval(
                                "SELECT 1 FROM information_schema.tables WHERE table_name = 'api_calls'"
                            )
                        elif operation_type == 'complex_query':
                            # More complex query to stress the connection
                            result = await conn.fetch("""
                                SELECT event_type, COUNT(*) as count, AVG(run_time) as avg_runtime
                                FROM api_calls 
                                WHERE timestamp >= NOW() - INTERVAL '1 hour'
                                GROUP BY event_type
                                LIMIT 5
                            """)
                        
                        query_end = time.time()
                        query_time = query_end - query_start
                        worker_stats['total_query_time'] += query_time
                        
                        # Simulate some processing time
                        await asyncio.sleep(random.uniform(0.001, 0.005))  # 1-5ms processing
                    
                    worker_stats['operations_successful'] += 1
                    
                except Exception as e:
                    worker_stats['operations_failed'] += 1
                    worker_stats['errors'].append(str(e))
                    
                    # Brief pause on error to avoid overwhelming the system
                    await asyncio.sleep(0.01)
            
            return worker_stats
        
        # Test with high concurrency
        num_workers = 100  # High concurrency to stress pool
        operations_per_worker = 50
        
        print(f"  Starting {num_workers} concurrent workers, {operations_per_worker} operations each")
        
        start_time = time.time()
        tasks = [concurrent_connection_worker(i, operations_per_worker) for i in range(num_workers)]
        worker_results = await asyncio.gather(*tasks, return_exceptions=True)
        total_duration = time.time() - start_time
        
        connection_monitor.stop_monitoring()
        
        # Filter out exceptions and analyze results
        successful_results = [r for r in worker_results if isinstance(r, dict)]
        failed_workers = len(worker_results) - len(successful_results)
        
        # Aggregate statistics
        total_operations_attempted = sum(r['operations_attempted'] for r in successful_results)
        total_operations_successful = sum(r['operations_successful'] for r in successful_results)
        total_operations_failed = sum(r['operations_failed'] for r in successful_results)
        
        avg_connection_time = sum(r['total_connection_time'] for r in successful_results) / max(1, total_operations_successful)
        avg_query_time = sum(r['total_query_time'] for r in successful_results) / max(1, total_operations_successful)
        
        success_rate = total_operations_successful / max(1, total_operations_attempted)
        operations_per_second = total_operations_successful / total_duration
        
        # Get connection pool metrics
        pool_metrics = connection_monitor.get_summary()
        
        print(f"\n🔗 HIGH CONCURRENCY STRESS RESULTS:")
        print(f"   Workers: {len(successful_results)}/{num_workers} successful ({failed_workers} failed)")
        print(f"   Operations: {total_operations_successful}/{total_operations_attempted} successful")
        print(f"   Success Rate: {success_rate:.3f}")
        print(f"   Duration: {total_duration:.2f} seconds")
        print(f"   Operations/Second: {operations_per_second:.0f}")
        print(f"   Avg Connection Time: {avg_connection_time * 1000:.2f} ms")
        print(f"   Avg Query Time: {avg_query_time * 1000:.2f} ms")
        print(f"   Pool Stats: {pool_metrics}")
        
        # Performance assertions
        assert success_rate >= 0.95, f"Success rate too low: {success_rate:.3f}"
        assert len(successful_results) >= num_workers * 0.9, f"Too many worker failures: {failed_workers}"
        assert avg_connection_time < 0.1, f"Connection acquisition too slow: {avg_connection_time:.3f}s"
        assert operations_per_second >= 500, f"Throughput too low: {operations_per_second:.0f} ops/sec"

    @pytest.mark.asyncio
    async def test_connection_pool_exhaustion_recovery(self, pool_stress_db, connection_monitor):
        """Test connection pool behavior when exhausted and recovery"""
        print(f"\n💧 Testing connection pool exhaustion and recovery")
        
        connection_monitor.start_monitoring(pool_stress_db.pool)
        
        # Get pool configuration
        pool_size = pool_stress_db.pool.get_size()
        max_size = pool_stress_db.pool.get_max_size()
        
        print(f"  Pool configuration: size={pool_size}, max_size={max_size}")
        
        # Create more workers than pool size to force exhaustion
        num_exhaustion_workers = max_size + 20
        hold_time = 2.0  # Time to hold connections
        
        async def connection_holder(worker_id: int, hold_duration: float):
            """Worker that holds connections for a specified duration"""
            start_time = time.time()
            
            try:
                # Try to acquire connection (might timeout if pool exhausted)
                async with asyncio.timeout(5.0):  # 5 second timeout
                    async with pool_stress_db.pool.acquire() as conn:
                        acquired_time = time.time()
                        acquisition_time = acquired_time - start_time
                        
                        # Hold connection for specified duration
                        await asyncio.sleep(hold_duration)
                        
                        # Perform a simple operation to verify connection is still valid
                        result = await conn.fetchval("SELECT 1")
                        
                        release_time = time.time()
                        
                        return {
                            'worker_id': worker_id,
                            'success': True,
                            'acquisition_time': acquisition_time,
                            'hold_duration': hold_duration,
                            'total_time': release_time - start_time
                        }
            except asyncio.TimeoutError:
                return {
                    'worker_id': worker_id,
                    'success': False,
                    'error': 'timeout',
                    'total_time': time.time() - start_time
                }
            except Exception as e:
                return {
                    'worker_id': worker_id,
                    'success': False,
                    'error': str(e),
                    'total_time': time.time() - start_time
                }
        
        # Phase 1: Exhaust the connection pool
        print(f"  Phase 1: Exhausting pool with {num_exhaustion_workers} workers holding connections for {hold_time}s")
        
        exhaustion_start = time.time()
        exhaustion_tasks = [connection_holder(i, hold_time) for i in range(num_exhaustion_workers)]
        exhaustion_results = await asyncio.gather(*exhaustion_tasks, return_exceptions=True)
        exhaustion_duration = time.time() - exhaustion_start
        
        # Analyze exhaustion results
        successful_holders = [r for r in exhaustion_results if isinstance(r, dict) and r.get('success')]
        failed_holders = [r for r in exhaustion_results if isinstance(r, dict) and not r.get('success')]
        exception_holders = [r for r in exhaustion_results if not isinstance(r, dict)]
        
        print(f"    Successful holders: {len(successful_holders)}")
        print(f"    Failed holders: {len(failed_holders)}")
        print(f"    Exception holders: {len(exception_holders)}")
        
        # Phase 2: Test recovery - new operations should work after connections are released
        print(f"  Phase 2: Testing pool recovery with quick operations")
        
        async def quick_operation(worker_id: int):
            """Quick operation to test pool recovery"""
            try:
                start_time = time.time()
                async with pool_stress_db.pool.acquire() as conn:
                    result = await conn.fetchval("SELECT COUNT(*) FROM api_calls")
                    duration = time.time() - start_time
                    return {
                        'worker_id': worker_id,
                        'success': True,
                        'duration': duration,
                        'result': result
                    }
            except Exception as e:
                return {
                    'worker_id': worker_id,
                    'success': False,
                    'error': str(e),
                    'duration': time.time() - start_time
                }
        
        # Wait a bit for connections to be fully released
        await asyncio.sleep(0.5)
        
        recovery_workers = 20
        recovery_start = time.time()
        recovery_tasks = [quick_operation(i) for i in range(recovery_workers)]
        recovery_results = await asyncio.gather(*recovery_tasks)
        recovery_duration = time.time() - recovery_start
        
        successful_recovery = [r for r in recovery_results if r.get('success')]
        failed_recovery = [r for r in recovery_results if not r.get('success')]
        
        connection_monitor.stop_monitoring()
        
        # Analysis
        pool_metrics = connection_monitor.get_summary()
        
        print(f"\n💧 POOL EXHAUSTION AND RECOVERY RESULTS:")
        print(f"   Exhaustion Phase:")
        print(f"     Successful connections: {len(successful_holders)}/{num_exhaustion_workers}")
        print(f"     Expected to succeed: ~{max_size} (pool max size)")
        print(f"     Failed due to exhaustion: {len(failed_holders)}")
        print(f"   Recovery Phase:")
        print(f"     Successful operations: {len(successful_recovery)}/{recovery_workers}")
        print(f"     Failed operations: {len(failed_recovery)}")
        print(f"     Recovery duration: {recovery_duration:.2f}s")
        
        # Recovery assertions
        recovery_success_rate = len(successful_recovery) / recovery_workers
        assert recovery_success_rate >= 0.95, f"Pool recovery failed: {recovery_success_rate:.3f} success rate"
        
        # Pool should handle approximately max_size connections successfully
        successful_connections = len(successful_holders)
        assert successful_connections >= max_size * 0.8, \
            f"Pool didn't handle expected connections: {successful_connections}/{max_size}"

    @pytest.mark.asyncio
    async def test_connection_pool_timeout_behavior(self, pool_stress_db, connection_monitor):
        """Test connection pool timeout behavior under various scenarios"""
        print(f"\n⏰ Testing connection pool timeout behavior")
        
        connection_monitor.start_monitoring(pool_stress_db.pool)
        
        # Test different timeout scenarios
        timeout_scenarios = [
            {'name': 'Quick timeout', 'timeout': 0.1, 'expected_timeouts': 'many'},
            {'name': 'Medium timeout', 'timeout': 1.0, 'expected_timeouts': 'some'},
            {'name': 'Long timeout', 'timeout': 5.0, 'expected_timeouts': 'few'}
        ]
        
        max_pool_size = pool_stress_db.pool.get_max_size()
        
        for scenario in timeout_scenarios:
            print(f"  Testing {scenario['name']} (timeout: {scenario['timeout']}s)")
            
            async def connection_worker_with_timeout(worker_id: int, timeout: float):
                """Worker that attempts connection with specific timeout"""
                start_time = time.time()
                
                try:
                    # Use asyncio.timeout for connection acquisition
                    async with asyncio.timeout(timeout):
                        async with pool_stress_db.pool.acquire() as conn:
                            # Hold connection for longer than timeout to force conflicts
                            await asyncio.sleep(0.5)
                            result = await conn.fetchval("SELECT 1")
                            
                            return {
                                'worker_id': worker_id,
                                'success': True,
                                'duration': time.time() - start_time,
                                'timeout_used': timeout
                            }
                            
                except asyncio.TimeoutError:
                    return {
                        'worker_id': worker_id,
                        'success': False,
                        'error': 'timeout',
                        'duration': time.time() - start_time,
                        'timeout_used': timeout
                    }
                except Exception as e:
                    return {
                        'worker_id': worker_id,
                        'success': False,
                        'error': str(e),
                        'duration': time.time() - start_time,
                        'timeout_used': timeout
                    }
            
            # Create more workers than pool size to force timeouts
            num_workers = max_pool_size + 10
            timeout_value = scenario['timeout']
            
            start_time = time.time()
            tasks = [connection_worker_with_timeout(i, timeout_value) for i in range(num_workers)]
            results = await asyncio.gather(*tasks)
            scenario_duration = time.time() - start_time
            
            # Analyze timeout behavior
            successful_workers = [r for r in results if r.get('success')]
            timeout_workers = [r for r in results if r.get('error') == 'timeout']
            other_failed_workers = [r for r in results if not r.get('success') and r.get('error') != 'timeout']
            
            timeout_rate = len(timeout_workers) / num_workers
            success_rate = len(successful_workers) / num_workers
            
            print(f"    Results: {len(successful_workers)} success, "
                  f"{len(timeout_workers)} timeout, {len(other_failed_workers)} other failures")
            print(f"    Timeout rate: {timeout_rate:.2f}, Success rate: {success_rate:.2f}")
            
            # Validate timeout behavior expectations
            if scenario['expected_timeouts'] == 'many':
                assert timeout_rate >= 0.3, f"Expected many timeouts, got {timeout_rate:.2f}"
            elif scenario['expected_timeouts'] == 'some':
                assert 0.1 <= timeout_rate <= 0.8, f"Expected some timeouts, got {timeout_rate:.2f}"
            elif scenario['expected_timeouts'] == 'few':
                assert timeout_rate <= 0.3, f"Expected few timeouts, got {timeout_rate:.2f}"
            
            # Brief pause between scenarios
            await asyncio.sleep(1)
        
        connection_monitor.stop_monitoring()

    @pytest.mark.asyncio
    async def test_connection_pool_long_running_operations(self, pool_stress_db, connection_monitor):
        """Test connection pool with long-running operations"""
        print(f"\n⏳ Testing connection pool with long-running operations")
        
        connection_monitor.start_monitoring(pool_stress_db.pool)
        
        async def long_running_worker(worker_id: int, operation_duration: float):
            """Worker that performs long-running database operations"""
            start_time = time.time()
            
            try:
                async with pool_stress_db.pool.acquire() as conn:
                    acquisition_time = time.time() - start_time
                    
                    # Simulate long-running operation with periodic database activity
                    operation_start = time.time()
                    
                    # Break operation into chunks to keep connection active
                    num_chunks = max(1, int(operation_duration / 0.5))  # 500ms chunks
                    chunk_duration = operation_duration / num_chunks
                    
                    for chunk in range(num_chunks):
                        # Perform some database work
                        result = await conn.fetchval(
                            "SELECT COUNT(*) FROM api_calls WHERE organization_id = $1",
                            '00D1U0000012Rk1'
                        )
                        
                        # Simulate processing time
                        await asyncio.sleep(chunk_duration)
                    
                    total_operation_time = time.time() - operation_start
                    total_time = time.time() - start_time
                    
                    return {
                        'worker_id': worker_id,
                        'success': True,
                        'acquisition_time': acquisition_time,
                        'operation_time': total_operation_time,
                        'total_time': total_time,
                        'planned_duration': operation_duration
                    }
                    
            except Exception as e:
                return {
                    'worker_id': worker_id,
                    'success': False,
                    'error': str(e),
                    'total_time': time.time() - start_time,
                    'planned_duration': operation_duration
                }
        
        # Test different long-running operation durations
        operation_durations = [2.0, 5.0, 10.0]  # 2s, 5s, 10s operations
        max_pool_size = pool_stress_db.pool.get_max_size()
        
        for duration in operation_durations:
            print(f"  Testing {duration}s long-running operations")
            
            # Use fewer workers than pool size to avoid immediate exhaustion
            num_long_workers = min(max_pool_size - 2, 5)
            
            # Start long-running workers
            long_start_time = time.time()
            long_tasks = [long_running_worker(i, duration) for i in range(num_long_workers)]
            
            # While long operations are running, test short operations
            await asyncio.sleep(duration / 4)  # Let long operations start
            
            async def short_operation(worker_id: int):
                """Short operation that should still work while long operations run"""
                try:
                    start_time = time.time()
                    async with asyncio.timeout(2.0):  # Should complete quickly
                        async with pool_stress_db.pool.acquire() as conn:
                            result = await conn.fetchval("SELECT 1")
                            return {
                                'worker_id': worker_id,
                                'success': True,
                                'duration': time.time() - start_time
                            }
                except Exception as e:
                    return {
                        'worker_id': worker_id,
                        'success': False,
                        'error': str(e),
                        'duration': time.time() - start_time
                    }
            
            # Run short operations while long operations are active
            num_short_workers = 10
            short_tasks = [short_operation(i) for i in range(num_short_workers)]
            short_results = await asyncio.gather(*short_tasks)
            
            # Wait for long operations to complete
            long_results = await asyncio.gather(*long_tasks)
            long_duration = time.time() - long_start_time
            
            # Analyze results
            successful_long = [r for r in long_results if r.get('success')]
            successful_short = [r for r in short_results if r.get('success')]
            
            long_success_rate = len(successful_long) / num_long_workers
            short_success_rate = len(successful_short) / num_short_workers
            
            avg_short_duration = sum(r['duration'] for r in successful_short) / max(1, len(successful_short))
            
            print(f"    Long operations: {len(successful_long)}/{num_long_workers} successful "
                  f"({long_success_rate:.2f})")
            print(f"    Short operations: {len(successful_short)}/{num_short_workers} successful "
                  f"({short_success_rate:.2f})")
            print(f"    Average short operation duration: {avg_short_duration:.3f}s")
            
            # Assertions for long-running operation handling
            assert long_success_rate >= 0.8, f"Long operations success rate too low: {long_success_rate:.2f}"
            assert short_success_rate >= 0.8, f"Short operations blocked by long operations: {short_success_rate:.2f}"
            assert avg_short_duration < 1.0, f"Short operations too slow during long operations: {avg_short_duration:.3f}s"
        
        connection_monitor.stop_monitoring()

    @pytest.mark.asyncio
    async def test_connection_pool_error_recovery(self, pool_stress_db, connection_monitor):
        """Test connection pool recovery from various error conditions"""
        print(f"\n🔧 Testing connection pool error recovery")
        
        connection_monitor.start_monitoring(pool_stress_db.pool)
        
        # Test recovery from different error scenarios
        error_scenarios = [
            {
                'name': 'Invalid query errors',
                'error_generator': lambda conn: conn.execute("SELECT * FROM nonexistent_table"),
                'expected_error': 'relation "nonexistent_table" does not exist'
            },
            {
                'name': 'Syntax errors',
                'error_generator': lambda conn: conn.execute("INVALID SQL SYNTAX HERE"),
                'expected_error': 'syntax error'
            },
            {
                'name': 'Constraint violations',
                'error_generator': lambda conn: conn.execute(
                    "INSERT INTO api_calls (request_id, event_log_id, event_type, timestamp, organization_id, user_id) "
                    "VALUES ('test', 'test', 'test', NOW(), 'test', NULL)"  # Missing required fields
                ),
                'expected_error': 'not-null constraint'
            }
        ]
        
        for scenario in error_scenarios:
            print(f"  Testing recovery from: {scenario['name']}")
            
            async def error_inducing_worker(worker_id: int):
                """Worker that intentionally causes errors"""
                results = []
                
                # Perform operations that will cause errors
                for op in range(3):
                    try:
                        async with pool_stress_db.pool.acquire() as conn:
                            # This should fail
                            await scenario['error_generator'](conn)
                            results.append({'op': op, 'success': True, 'error': None})
                    except Exception as e:
                        results.append({'op': op, 'success': False, 'error': str(e)})
                
                return {'worker_id': worker_id, 'operations': results}
            
            async def normal_worker(worker_id: int):
                """Worker that performs normal operations"""
                try:
                    async with pool_stress_db.pool.acquire() as conn:
                        result = await conn.fetchval("SELECT COUNT(*) FROM api_calls")
                        return {
                            'worker_id': worker_id,
                            'success': True,
                            'result': result
                        }
                except Exception as e:
                    return {
                        'worker_id': worker_id,
                        'success': False,
                        'error': str(e)
                    }
            
            # Run error-inducing workers
            num_error_workers = 5
            error_tasks = [error_inducing_worker(i) for i in range(num_error_workers)]
            error_results = await asyncio.gather(*error_tasks, return_exceptions=True)
            
            # Immediately test that normal operations still work (pool should recover)
            num_normal_workers = 10
            normal_tasks = [normal_worker(i) for i in range(num_normal_workers)]
            normal_results = await asyncio.gather(*normal_tasks)
            
            # Analyze recovery
            successful_normal = [r for r in normal_results if isinstance(r, dict) and r.get('success')]
            failed_normal = [r for r in normal_results if isinstance(r, dict) and not r.get('success')]
            
            recovery_success_rate = len(successful_normal) / num_normal_workers
            
            print(f"    Error workers completed: {len([r for r in error_results if isinstance(r, dict)])}")
            print(f"    Normal operations after errors: {len(successful_normal)}/{num_normal_workers} successful")
            print(f"    Recovery success rate: {recovery_success_rate:.2f}")
            
            # Pool should recover completely from errors
            assert recovery_success_rate >= 0.95, \
                f"Pool didn't recover from {scenario['name']}: {recovery_success_rate:.2f}"
        
        connection_monitor.stop_monitoring()

    @pytest.mark.asyncio
    async def test_connection_pool_metrics_and_monitoring(self, pool_stress_db, connection_monitor):
        """Test connection pool metrics and monitoring capabilities"""
        print(f"\n📊 Testing connection pool metrics and monitoring")
        
        connection_monitor.start_monitoring(pool_stress_db.pool)
        
        # Baseline metrics
        initial_metrics = {
            'size': pool_stress_db.pool.get_size(),
            'max_size': pool_stress_db.pool.get_max_size(),
            'min_size': pool_stress_db.pool.get_min_size()
        }
        
        print(f"  Initial pool metrics: {initial_metrics}")
        
        # Perform various operations while monitoring
        async def monitored_operation(worker_id: int, operation_type: str):
            """Operation that's monitored for metrics"""
            start_time = time.time()
            
            try:
                async with pool_stress_db.pool.acquire() as conn:
                    connection_monitor.record_connection_acquired(worker_id, time.time() - start_time)
                    
                    if operation_type == 'quick':
                        await asyncio.sleep(0.01)
                        result = await conn.fetchval("SELECT 1")
                    elif operation_type == 'medium':
                        await asyncio.sleep(0.1)
                        result = await conn.fetch("SELECT * FROM api_calls LIMIT 5")
                    elif operation_type == 'slow':
                        await asyncio.sleep(0.5)
                        result = await conn.fetch("""
                            SELECT event_type, COUNT(*) 
                            FROM api_calls 
                            GROUP BY event_type
                        """)
                    
                    connection_monitor.record_operation_completed(worker_id, operation_type, True)
                    
                    return {
                        'worker_id': worker_id,
                        'operation_type': operation_type,
                        'success': True,
                        'duration': time.time() - start_time
                    }
                    
            except Exception as e:
                connection_monitor.record_operation_completed(worker_id, operation_type, False)
                return {
                    'worker_id': worker_id,
                    'operation_type': operation_type,
                    'success': False,
                    'error': str(e),
                    'duration': time.time() - start_time
                }
        
        # Run mixed workload to generate metrics
        operation_types = ['quick', 'medium', 'slow']
        num_workers_per_type = 15
        
        all_tasks = []
        for op_type in operation_types:
            for i in range(num_workers_per_type):
                worker_id = len(all_tasks)
                all_tasks.append(monitored_operation(worker_id, op_type))
        
        print(f"  Running {len(all_tasks)} monitored operations...")
        results = await asyncio.gather(*all_tasks)
        
        # Get final metrics
        final_metrics = connection_monitor.stop_monitoring()
        
        # Analyze metrics
        successful_operations = [r for r in results if r.get('success')]
        operations_by_type = defaultdict(list)
        
        for result in successful_operations:
            operations_by_type[result['operation_type']].append(result['duration'])
        
        print(f"\n📊 CONNECTION POOL METRICS ANALYSIS:")
        print(f"   Total operations: {len(results)}")
        print(f"   Successful operations: {len(successful_operations)}")
        
        for op_type, durations in operations_by_type.items():
            avg_duration = statistics.mean(durations)
            median_duration = statistics.median(durations)
            print(f"   {op_type} operations: count={len(durations)}, "
                  f"avg={avg_duration:.3f}s, median={median_duration:.3f}s")
        
        print(f"   Pool metrics summary: {final_metrics}")
        
        # Validate metrics collection
        assert len(successful_operations) >= len(all_tasks) * 0.9, "Most operations should succeed"
        assert 'connection_acquisition_times' in final_metrics, "Should track connection acquisition times"
        assert 'operation_counts' in final_metrics, "Should track operation counts"
        
        # Performance metrics should be reasonable
        if final_metrics.get('avg_connection_time'):
            assert final_metrics['avg_connection_time'] < 0.1, \
                f"Average connection time too high: {final_metrics['avg_connection_time']:.3f}s"


class ConnectionPoolMonitor:
    """Connection pool monitoring and metrics collection"""
    
    def __init__(self):
        self.monitoring = False
        self.start_time = None
        self.pool_reference = None
        self.connection_acquisitions = []
        self.operation_counts = defaultdict(int)
        self.operation_successes = defaultdict(int)
        self.pool_size_history = []
        self.monitoring_thread = None
        self.stop_event = threading.Event()
    
    def start_monitoring(self, pool):
        """Start monitoring the connection pool"""
        self.monitoring = True
        self.start_time = time.time()
        self.pool_reference = pool
        self.connection_acquisitions = []
        self.operation_counts.clear()
        self.operation_successes.clear()
        self.pool_size_history = []
        self.stop_event.clear()
        
        # Start monitoring thread for pool size tracking
        self.monitoring_thread = threading.Thread(target=self._monitor_pool_size)
        self.monitoring_thread.daemon = True
        self.monitoring_thread.start()
    
    def stop_monitoring(self) -> Dict[str, Any]:
        """Stop monitoring and return summary metrics"""
        self.monitoring = False
        self.stop_event.set()
        
        if self.monitoring_thread:
            self.monitoring_thread.join(timeout=1.0)
        
        # Calculate summary metrics
        summary = {
            'monitoring_duration': time.time() - self.start_time if self.start_time else 0,
            'total_connection_acquisitions': len(self.connection_acquisitions),
            'connection_acquisition_times': self.connection_acquisitions.copy(),
            'operation_counts': dict(self.operation_counts),
            'operation_successes': dict(self.operation_successes),
            'pool_size_history': self.pool_size_history.copy()
        }
        
        # Calculate derived metrics
        if self.connection_acquisitions:
            summary['avg_connection_time'] = statistics.mean(self.connection_acquisitions)
            summary['max_connection_time'] = max(self.connection_acquisitions)
            summary['min_connection_time'] = min(self.connection_acquisitions)
        
        if self.pool_size_history:
            pool_sizes = [entry['size'] for entry in self.pool_size_history]
            summary['avg_pool_size'] = statistics.mean(pool_sizes)
            summary['max_pool_size'] = max(pool_sizes)
            summary['min_pool_size'] = min(pool_sizes)
        
        # Calculate success rates
        for op_type in self.operation_counts:
            total = self.operation_counts[op_type]
            successes = self.operation_successes[op_type]
            summary[f'{op_type}_success_rate'] = successes / max(1, total)
        
        return summary
    
    def record_connection_acquired(self, worker_id: int, acquisition_time: float):
        """Record a connection acquisition event"""
        if self.monitoring:
            self.connection_acquisitions.append(acquisition_time)
    
    def record_operation_completed(self, worker_id: int, operation_type: str, success: bool):
        """Record an operation completion"""
        if self.monitoring:
            self.operation_counts[operation_type] += 1
            if success:
                self.operation_successes[operation_type] += 1
    
    def get_current_pool_metrics(self) -> Dict[str, Any]:
        """Get current pool metrics"""
        if not self.pool_reference:
            return {}
        
        try:
            return {
                'current_size': self.pool_reference.get_size(),
                'max_size': self.pool_reference.get_max_size(),
                'min_size': self.pool_reference.get_min_size()
            }
        except Exception:
            return {}
    
    def get_summary(self) -> Dict[str, Any]:
        """Get current monitoring summary"""
        if not self.monitoring:
            return {}
        
        current_metrics = self.get_current_pool_metrics()
        
        return {
            'monitoring_active': self.monitoring,
            'elapsed_time': time.time() - self.start_time if self.start_time else 0,
            'connection_acquisitions': len(self.connection_acquisitions),
            'operation_types': list(self.operation_counts.keys()),
            'current_pool_metrics': current_metrics
        }
    
    def _monitor_pool_size(self):
        """Background thread to monitor pool size"""
        while not self.stop_event.wait(0.5):  # Check every 500ms
            if self.pool_reference:
                try:
                    size_info = {
                        'timestamp': time.time(),
                        'size': self.pool_reference.get_size()
                    }
                    self.pool_size_history.append(size_info)
                    
                    # Keep history manageable
                    if len(self.pool_size_history) > 1000:
                        self.pool_size_history = self.pool_size_history[-500:]
                        
                except Exception:
                    pass  # Continue monitoring despite errors