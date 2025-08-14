"""
Performance monitoring utilities for database optimization
Provides comprehensive monitoring and analysis of database performance
"""

import asyncio
import asyncpg
import structlog
import time
import json
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime, timedelta
from dataclasses import dataclass, asdict
from enum import Enum
from pathlib import Path

from src.config.settings import settings

logger = structlog.get_logger()


class PerformanceLevel(Enum):
    EXCELLENT = "excellent"
    GOOD = "good" 
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass
class QueryPerformance:
    query_type: str
    execution_time: float
    rows_affected: int
    timestamp: datetime
    performance_level: PerformanceLevel
    optimization_suggestions: List[str]


@dataclass
class ConnectionPoolMetrics:
    size: int
    min_size: int
    max_size: int
    idle_size: int
    active_connections: int
    failed_connections: int
    retry_attempts: int
    last_health_check: Optional[datetime]
    pool_utilization_percent: float


@dataclass
class IndexUsageStats:
    schema_name: str
    table_name: str
    index_name: str
    idx_tup_read: int
    idx_tup_fetch: int
    usage_ratio: float
    status: str
    recommendations: List[str]


@dataclass
class TableStats:
    schema_name: str
    table_name: str
    n_tup_ins: int
    n_tup_upd: int
    n_tup_del: int
    n_live_tup: int
    n_dead_tup: int
    last_analyze: Optional[datetime]
    analyze_needed: bool
    table_size_mb: float
    index_size_mb: float


class DatabasePerformanceMonitor:
    """Comprehensive database performance monitoring and optimization"""
    
    def __init__(self, pool: Optional[asyncpg.Pool] = None):
        self.pool = pool
        self.performance_history: List[QueryPerformance] = []
        self.monitoring_enabled = settings.enable_performance_metrics
        
    async def create_pool_if_needed(self):
        """Create database pool if not provided"""
        if self.pool is None:
            dsn = f"postgresql://{settings.db_user}:{settings.db_password}@{settings.db_host}:{settings.db_port}/{settings.db_name}"
            self.pool = await asyncpg.create_pool(
                dsn,
                min_size=settings.db_pool_min,
                max_size=settings.db_pool_max,
                command_timeout=settings.db_command_timeout
            )
    
    async def get_connection_pool_metrics(self) -> ConnectionPoolMetrics:
        """Get comprehensive connection pool metrics"""
        if not self.pool:
            await self.create_pool_if_needed()
        
        pool_metrics = ConnectionPoolMetrics(
            size=self.pool.get_size(),
            min_size=self.pool.get_min_size(), 
            max_size=self.pool.get_max_size(),
            idle_size=self.pool.get_idle_size(),
            active_connections=self.pool.get_size() - self.pool.get_idle_size(),
            failed_connections=0,  # Would need custom tracking
            retry_attempts=0,      # Would need custom tracking
            last_health_check=datetime.utcnow(),
            pool_utilization_percent=(
                (self.pool.get_size() - self.pool.get_idle_size()) / 
                max(self.pool.get_size(), 1) * 100
            )
        )
        
        return pool_metrics
    
    async def analyze_slow_queries(self, min_duration_ms: float = 1000) -> List[Dict[str, Any]]:
        """Analyze slow queries using pg_stat_statements"""
        if not self.pool:
            await self.create_pool_if_needed()
        
        try:
            async with self.pool.acquire() as conn:
                slow_queries = await conn.fetch("""
                    SELECT 
                        query,
                        calls,
                        total_exec_time / 1000.0 as total_time_seconds,
                        mean_exec_time / 1000.0 as mean_time_seconds,
                        max_exec_time / 1000.0 as max_time_seconds,
                        stddev_exec_time / 1000.0 as stddev_time_seconds,
                        rows,
                        100.0 * shared_blks_hit / 
                            NULLIF(shared_blks_hit + shared_blks_read, 0) AS hit_percent
                    FROM pg_stat_statements 
                    WHERE mean_exec_time > $1
                    ORDER BY mean_exec_time DESC
                    LIMIT 20
                """, min_duration_ms)
                
                return [dict(row) for row in slow_queries]
                
        except Exception as e:
            logger.error("Failed to analyze slow queries", error=str(e))
            return []
    
    async def get_index_usage_statistics(self) -> List[IndexUsageStats]:
        """Comprehensive index usage analysis"""
        if not self.pool:
            await self.create_pool_if_needed()
        
        try:
            async with self.pool.acquire() as conn:
                index_stats = await conn.fetch("""
                    SELECT 
                        s.schemaname,
                        s.relname as tablename,
                        i.indexrelname as indexname,
                        s.idx_tup_read,
                        s.idx_tup_fetch,
                        CASE 
                            WHEN s.idx_tup_read > 0 
                            THEN ROUND((s.idx_tup_fetch::NUMERIC / s.idx_tup_read) * 100, 2)
                            ELSE 0
                        END as usage_ratio,
                        CASE 
                            WHEN s.idx_tup_read < 100 THEN 'UNUSED'
                            WHEN s.idx_tup_read < 1000 THEN 'LOW_USAGE'
                            WHEN (s.idx_tup_fetch::NUMERIC / NULLIF(s.idx_tup_read, 0)) < 0.1 THEN 'INEFFICIENT'
                            ELSE 'GOOD'
                        END as status
                    FROM pg_stat_user_tables s
                    JOIN pg_stat_user_indexes i ON s.relid = i.relid
                    WHERE s.schemaname IN ('public', 'custom_objects')
                    ORDER BY s.idx_tup_read DESC
                """)
                
                index_usage_stats = []
                for row in index_stats:
                    recommendations = []
                    status = row['status']
                    
                    if status == 'UNUSED':
                        recommendations.append("Consider dropping this index if it's not needed")
                    elif status == 'LOW_USAGE':
                        recommendations.append("Monitor usage patterns - may be candidate for removal")
                    elif status == 'INEFFICIENT':
                        recommendations.append("Index is read frequently but fetch ratio is low - investigate query patterns")
                    
                    index_usage_stats.append(IndexUsageStats(
                        schema_name=row['schemaname'],
                        table_name=row['tablename'], 
                        index_name=row['indexname'],
                        idx_tup_read=row['idx_tup_read'],
                        idx_tup_fetch=row['idx_tup_fetch'],
                        usage_ratio=float(row['usage_ratio']),
                        status=status,
                        recommendations=recommendations
                    ))
                
                return index_usage_stats
                
        except Exception as e:
            logger.error("Failed to get index usage statistics", error=str(e))
            return []
    
    async def get_table_statistics(self) -> List[TableStats]:
        """Comprehensive table statistics and health analysis"""
        if not self.pool:
            await self.create_pool_if_needed()
        
        try:
            async with self.pool.acquire() as conn:
                table_stats = await conn.fetch("""
                    SELECT 
                        s.schemaname,
                        s.relname as tablename,
                        s.n_tup_ins,
                        s.n_tup_upd,
                        s.n_tup_del,
                        s.n_live_tup,
                        s.n_dead_tup,
                        s.last_analyze,
                        CASE 
                            WHEN s.last_analyze IS NULL 
                                OR s.last_analyze < NOW() - INTERVAL '1 day'
                                OR (s.n_tup_ins + s.n_tup_upd + s.n_tup_del) > s.n_live_tup * 0.1 
                            THEN TRUE
                            ELSE FALSE
                        END as analyze_needed,
                        ROUND(pg_total_relation_size(s.relid) / 1024.0 / 1024.0, 2) as table_size_mb,
                        ROUND((pg_total_relation_size(s.relid) - pg_relation_size(s.relid)) / 1024.0 / 1024.0, 2) as index_size_mb
                    FROM pg_stat_user_tables s
                    WHERE s.schemaname IN ('public', 'custom_objects')
                    ORDER BY pg_total_relation_size(s.relid) DESC
                """)
                
                return [TableStats(**dict(row)) for row in table_stats]
                
        except Exception as e:
            logger.error("Failed to get table statistics", error=str(e))
            return []
    
    async def check_database_health(self) -> Dict[str, Any]:
        """Comprehensive database health check"""
        health_report = {
            "timestamp": datetime.utcnow().isoformat(),
            "overall_status": "unknown",
            "connection_pool": {},
            "performance_issues": [],
            "recommendations": [],
            "metrics": {}
        }
        
        try:
            if not self.pool:
                await self.create_pool_if_needed()
            
            # Connection pool health
            pool_metrics = await self.get_connection_pool_metrics()
            health_report["connection_pool"] = asdict(pool_metrics)
            
            # Check for connection pool issues
            if pool_metrics.pool_utilization_percent > 90:
                health_report["performance_issues"].append("High connection pool utilization")
                health_report["recommendations"].append("Consider increasing max pool size")
            
            # Slow query analysis
            slow_queries = await self.analyze_slow_queries(5000)  # 5+ second queries
            if slow_queries:
                health_report["performance_issues"].append(f"{len(slow_queries)} slow queries detected")
                health_report["recommendations"].append("Review and optimize slow queries")
            
            # Index usage analysis
            index_stats = await self.get_index_usage_statistics()
            unused_indexes = [idx for idx in index_stats if idx.status == 'UNUSED']
            if unused_indexes:
                health_report["performance_issues"].append(f"{len(unused_indexes)} unused indexes detected")
                health_report["recommendations"].append("Consider removing unused indexes")
            
            # Table statistics
            table_stats = await self.get_table_statistics()
            tables_needing_analyze = [tbl for tbl in table_stats if tbl.analyze_needed]
            if tables_needing_analyze:
                health_report["performance_issues"].append(f"{len(tables_needing_analyze)} tables need ANALYZE")
                health_report["recommendations"].append("Run ANALYZE on tables with stale statistics")
            
            # Calculate overall status
            issue_count = len(health_report["performance_issues"])
            if issue_count == 0:
                health_report["overall_status"] = "excellent"
            elif issue_count <= 2:
                health_report["overall_status"] = "good"
            elif issue_count <= 4:
                health_report["overall_status"] = "warning"
            else:
                health_report["overall_status"] = "critical"
            
            # Performance metrics summary
            health_report["metrics"] = {
                "total_tables": len(table_stats),
                "total_indexes": len(index_stats),
                "slow_queries_count": len(slow_queries),
                "unused_indexes_count": len(unused_indexes),
                "tables_needing_analyze": len(tables_needing_analyze),
                "connection_pool_utilization": pool_metrics.pool_utilization_percent
            }
            
        except Exception as e:
            logger.error("Database health check failed", error=str(e))
            health_report["overall_status"] = "error"
            health_report["performance_issues"].append(f"Health check failed: {str(e)}")
        
        return health_report
    
    async def optimize_database(self, dry_run: bool = True) -> Dict[str, Any]:
        """Perform database optimization tasks"""
        optimization_report = {
            "timestamp": datetime.utcnow().isoformat(),
            "dry_run": dry_run,
            "actions_taken": [],
            "recommendations": [],
            "performance_improvement": {}
        }
        
        try:
            if not self.pool:
                await self.create_pool_if_needed()
            
            async with self.pool.acquire() as conn:
                # Analyze tables that need it
                table_stats = await self.get_table_statistics()
                tables_needing_analyze = [tbl for tbl in table_stats if tbl.analyze_needed]
                
                if tables_needing_analyze and not dry_run:
                    await conn.execute("ANALYZE")
                    optimization_report["actions_taken"].append(f"Ran ANALYZE on {len(tables_needing_analyze)} tables")
                elif tables_needing_analyze:
                    optimization_report["recommendations"].append(f"Run ANALYZE on {len(tables_needing_analyze)} tables")
                
                # Refresh materialized views
                try:
                    if not dry_run:
                        await conn.execute("REFRESH MATERIALIZED VIEW CONCURRENTLY api_metrics_hourly")
                        optimization_report["actions_taken"].append("Refreshed materialized view api_metrics_hourly")
                    else:
                        optimization_report["recommendations"].append("Refresh materialized view api_metrics_hourly")
                except Exception as e:
                    logger.debug("Could not refresh materialized view concurrently", error=str(e))
                    if not dry_run:
                        await conn.execute("REFRESH MATERIALIZED VIEW api_metrics_hourly")
                        optimization_report["actions_taken"].append("Refreshed materialized view api_metrics_hourly (full refresh)")
                
                # Check for unused indexes
                index_stats = await self.get_index_usage_statistics()
                unused_indexes = [idx for idx in index_stats if idx.status == 'UNUSED' and idx.idx_tup_read == 0]
                
                if unused_indexes:
                    for idx in unused_indexes[:5]:  # Limit to 5 recommendations
                        optimization_report["recommendations"].append(
                            f"Consider dropping unused index: {idx.schema_name}.{idx.index_name} on table {idx.table_name}"
                        )
                
        except Exception as e:
            logger.error("Database optimization failed", error=str(e))
            optimization_report["recommendations"].append(f"Optimization failed: {str(e)}")
        
        return optimization_report
    
    async def export_performance_report(self, output_path: Optional[str] = None) -> str:
        """Export comprehensive performance report"""
        if output_path is None:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            output_path = f"/tmp/db_performance_report_{timestamp}.json"
        
        report = {
            "report_metadata": {
                "generated_at": datetime.utcnow().isoformat(),
                "database_host": settings.db_host,
                "database_name": settings.db_name,
                "report_version": "1.0"
            },
            "health_check": await self.check_database_health(),
            "slow_queries": await self.analyze_slow_queries(),
            "index_usage": [asdict(idx) for idx in await self.get_index_usage_statistics()],
            "table_statistics": [asdict(tbl) for tbl in await self.get_table_statistics()],
            "optimization_recommendations": await self.optimize_database(dry_run=True)
        }
        
        # Write report to file
        with open(output_path, 'w') as f:
            json.dump(report, f, indent=2, default=str)
        
        logger.info(f"Performance report exported to {output_path}")
        return output_path
    
    async def start_continuous_monitoring(self, interval_seconds: int = 300):
        """Start continuous performance monitoring"""
        logger.info(f"Starting continuous database performance monitoring (interval: {interval_seconds}s)")
        
        while True:
            try:
                health_report = await self.check_database_health()
                
                # Log performance issues
                if health_report["performance_issues"]:
                    logger.warning(
                        "Performance issues detected",
                        status=health_report["overall_status"],
                        issues=health_report["performance_issues"],
                        metrics=health_report["metrics"]
                    )
                
                # Auto-optimization for critical issues
                if health_report["overall_status"] == "critical":
                    logger.error("Critical performance issues detected - running auto-optimization")
                    optimization_report = await self.optimize_database(dry_run=False)
                    logger.info("Auto-optimization completed", actions=optimization_report["actions_taken"])
                
                await asyncio.sleep(interval_seconds)
                
            except Exception as e:
                logger.error("Continuous monitoring error", error=str(e))
                await asyncio.sleep(interval_seconds)


async def main():
    """Example usage of the performance monitor"""
    monitor = DatabasePerformanceMonitor()
    
    # Run health check
    health_report = await monitor.check_database_health()
    print(f"Database Health Status: {health_report['overall_status']}")
    
    if health_report['performance_issues']:
        print("Performance Issues:")
        for issue in health_report['performance_issues']:
            print(f"  - {issue}")
    
    if health_report['recommendations']:
        print("Recommendations:")
        for rec in health_report['recommendations']:
            print(f"  - {rec}")
    
    # Export full report
    report_path = await monitor.export_performance_report()
    print(f"Full performance report exported to: {report_path}")
    
    # Close pool
    if monitor.pool:
        await monitor.pool.close()


if __name__ == "__main__":
    asyncio.run(main())