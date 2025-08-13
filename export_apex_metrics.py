#!/usr/bin/env python3
"""
Export Apex metrics from PostgreSQL to Prometheus format
"""

import asyncio
import asyncpg
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST
from datetime import datetime, timedelta
import os

# Create a custom registry for Apex metrics
apex_registry = CollectorRegistry()

# Apex Execution Metrics
apex_executions_total = Counter(
    'salesforce_apex_executions_total',
    'Total number of Apex code executions',
    ['organization_id', 'entry_point', 'quiddity'],
    registry=apex_registry
)

apex_cpu_time = Histogram(
    'salesforce_apex_cpu_time_milliseconds',
    'CPU time consumed by Apex executions',
    ['organization_id', 'entry_point'],
    buckets=[10, 50, 100, 250, 500, 1000, 2500, 5000, 10000],
    registry=apex_registry
)

apex_db_time = Histogram(
    'salesforce_apex_db_time_milliseconds',
    'Database time consumed by Apex executions',
    ['organization_id', 'entry_point'],
    buckets=[10, 50, 100, 250, 500, 1000, 2500, 5000, 10000],
    registry=apex_registry
)

apex_soql_queries = Gauge(
    'salesforce_apex_soql_queries_average',
    'Average number of SOQL queries per Apex execution',
    ['organization_id', 'entry_point'],
    registry=apex_registry
)

apex_long_running = Gauge(
    'salesforce_apex_long_running_count',
    'Number of long-running Apex executions',
    ['organization_id'],
    registry=apex_registry
)

# Apex Callout Metrics
apex_callouts_total = Counter(
    'salesforce_apex_callouts_total',
    'Total number of Apex callouts',
    ['organization_id', 'url', 'method'],
    registry=apex_registry
)

apex_callout_time = Histogram(
    'salesforce_apex_callout_time_milliseconds',
    'Response time for Apex callouts',
    ['organization_id', 'url', 'method'],
    buckets=[10, 50, 100, 250, 500, 1000, 2500, 5000, 10000],
    registry=apex_registry
)

apex_callout_success_rate = Gauge(
    'salesforce_apex_callout_success_rate',
    'Success rate percentage for Apex callouts',
    ['organization_id', 'service'],
    registry=apex_registry
)

async def update_apex_metrics():
    """Update Apex metrics from PostgreSQL"""
    
    # Connect to database
    dsn = f"postgresql://sfadmin:sfpass123@localhost:15432/salesforce_logs"
    pool = await asyncpg.create_pool(dsn, min_size=2, max_size=10)
    
    try:
        async with pool.acquire() as conn:
            # Get Apex execution metrics
            executions = await conn.fetch("""
                SELECT 
                    organization_id,
                    entry_point,
                    quiddity,
                    COUNT(*) as count,
                    AVG(cpu_time) as avg_cpu,
                    AVG(db_total_time) as avg_db,
                    AVG(number_soql_queries) as avg_soql,
                    SUM(CASE WHEN is_long_running_request THEN 1 ELSE 0 END) as long_running
                FROM apex_executions
                GROUP BY organization_id, entry_point, quiddity
            """)
            
            for row in executions:
                org_id = row['organization_id'] or 'unknown'
                entry_point = row['entry_point'] or 'unknown'
                quiddity = row['quiddity'] or 'unknown'
                
                # Update counters
                for _ in range(int(row['count'])):
                    apex_executions_total.labels(
                        organization_id=org_id,
                        entry_point=entry_point,
                        quiddity=quiddity
                    ).inc()
                
                # Update histograms with average values
                if row['avg_cpu']:
                    apex_cpu_time.labels(
                        organization_id=org_id,
                        entry_point=entry_point
                    ).observe(float(row['avg_cpu']))
                
                if row['avg_db']:
                    apex_db_time.labels(
                        organization_id=org_id,
                        entry_point=entry_point
                    ).observe(float(row['avg_db']))
                
                # Update gauges
                if row['avg_soql']:
                    apex_soql_queries.labels(
                        organization_id=org_id,
                        entry_point=entry_point
                    ).set(float(row['avg_soql']))
                
                if row['long_running']:
                    apex_long_running.labels(
                        organization_id=org_id
                    ).set(row['long_running'])
            
            # Get Apex callout metrics
            callouts = await conn.fetch("""
                SELECT 
                    organization_id,
                    url,
                    method,
                    COUNT(*) as count,
                    AVG(time) as avg_time,
                    SUM(CASE WHEN success THEN 1 ELSE 0 END)::FLOAT / COUNT(*) * 100 as success_rate,
                    CASE 
                        WHEN url LIKE '%salesforce.com%' THEN 'Salesforce'
                        WHEN url LIKE '%google%' THEN 'Google'
                        WHEN url LIKE '%aws%' THEN 'AWS'
                        ELSE 'Other'
                    END as service
                FROM apex_callouts
                GROUP BY organization_id, url, method
            """)
            
            for row in callouts:
                org_id = row['organization_id'] or 'unknown'
                url = row['url'] or 'unknown'
                method = row['method'] or 'unknown'
                service = row['service']
                
                # Update counter
                for _ in range(int(row['count'])):
                    apex_callouts_total.labels(
                        organization_id=org_id,
                        url=url,
                        method=method
                    ).inc()
                
                # Update histogram
                if row['avg_time']:
                    apex_callout_time.labels(
                        organization_id=org_id,
                        url=url,
                        method=method
                    ).observe(float(row['avg_time']))
                
                # Update success rate gauge
                if row['success_rate'] is not None:
                    apex_callout_success_rate.labels(
                        organization_id=org_id,
                        service=service
                    ).set(row['success_rate'])
            
            print(f"✅ Updated Apex metrics at {datetime.now()}")
            
    finally:
        await pool.close()

async def main():
    """Main function to update and export metrics"""
    print("=" * 60)
    print("APEX METRICS EXPORTER")
    print("=" * 60)
    
    # Update metrics
    await update_apex_metrics()
    
    # Generate metrics in Prometheus format
    metrics = generate_latest(apex_registry)
    
    # Save to file
    with open('apex_metrics.txt', 'wb') as f:
        f.write(metrics)
    
    print(f"\n📊 Metrics exported to apex_metrics.txt")
    print("\nSample metrics:")
    print(metrics.decode('utf-8')[:1000])
    
    # Also show some statistics
    print("\n📈 Quick Stats:")
    print(f"  - Apex Executions tracked")
    print(f"  - Apex Callouts tracked")
    print(f"  - Metrics ready for Prometheus scraping")

if __name__ == "__main__":
    asyncio.run(main())