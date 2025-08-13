#!/usr/bin/env python3
"""
Script to download Apex logs from Salesforce and insert into PostgreSQL
"""

import os
import asyncio
import asyncpg
import requests
import base64
import gzip
import csv
import io
from simple_salesforce import Salesforce
from dotenv import load_dotenv
from datetime import datetime
import json

# Load environment variables
load_dotenv()

async def create_db_pool():
    """Create PostgreSQL connection pool"""
    dsn = f"postgresql://sfadmin:sfpass123@localhost:15432/salesforce_logs"
    return await asyncpg.create_pool(dsn, min_size=2, max_size=10)

def connect_to_salesforce():
    """Connect to Salesforce using credentials from .env"""
    sf = Salesforce(
        username=os.getenv('SF_USERNAME'),
        password=os.getenv('SF_PASSWORD'),
        security_token=os.getenv('SF_TOKEN'),
        domain=os.getenv('SF_DOMAIN', 'test')
    )
    return sf

def download_event_log(sf, event_log_id, event_type):
    """Download Event Log content"""
    print(f"  📥 Downloading {event_type} log: {event_log_id}")
    
    try:
        # Try servlet download
        servlet_url = f"https://{sf.sf_instance}/servlet/servlet.FileDownload?file={event_log_id}"
        
        headers = {
            'Authorization': f'Bearer {sf.session_id}',
            'Cookie': f'sid={sf.session_id}',
            'Accept': 'text/csv, application/octet-stream, */*'
        }
        
        response = requests.get(servlet_url, headers=headers, allow_redirects=True)
        
        if response.status_code == 200:
            try:
                content = response.content.decode('utf-8')
                return content
            except:
                try:
                    content = gzip.decompress(response.content).decode('utf-8')
                    return content
                except:
                    pass
        
        # Fallback to REST API
        query = f"SELECT LogFile FROM EventLogFile WHERE Id = '{event_log_id}'"
        result = sf.query(query)
        
        if result['records'] and result['records'][0]['LogFile']:
            log_data = base64.b64decode(result['records'][0]['LogFile'])
            
            try:
                log_data = gzip.decompress(log_data)
            except:
                pass
            
            content = log_data.decode('utf-8')
            return content
            
    except Exception as e:
        print(f"    ❌ Error downloading: {str(e)}")
        return None

def parse_timestamp(timestamp_str):
    """Parse Salesforce timestamp to Python datetime"""
    if not timestamp_str:
        return None
    # Try different formats
    formats = [
        '%Y%m%d%H%M%S.%f',
        '%Y-%m-%dT%H:%M:%S.%fZ',
        '%Y-%m-%dT%H:%M:%S.%f%z'
    ]
    for fmt in formats:
        try:
            return datetime.strptime(timestamp_str[:26], fmt) if len(timestamp_str) > 26 else datetime.strptime(timestamp_str, fmt)
        except:
            continue
    return None

async def process_apex_execution(pool, csv_content, event_log_id, processing_run_id):
    """Parse and insert ApexExecution records"""
    print("  📊 Processing ApexExecution records...")
    
    reader = csv.DictReader(io.StringIO(csv_content))
    records = list(reader)
    
    if not records:
        return 0
    
    # Prepare data for bulk insert
    data = []
    for record in records:
        timestamp = parse_timestamp(record.get('TIMESTAMP', ''))
        if not timestamp:
            timestamp = parse_timestamp(record.get('TIMESTAMP_DERIVED', ''))
        
        data.append((
            record.get('REQUEST_ID', ''),
            event_log_id,
            timestamp or datetime.now(),
            record.get('ORGANIZATION_ID', ''),
            record.get('USER_ID', ''),
            int(record.get('RUN_TIME', 0) or 0),
            int(record.get('CPU_TIME', 0) or 0),
            int(record.get('EXEC_TIME', 0) or 0),
            int(record.get('DB_TOTAL_TIME', 0) or 0),
            int(record.get('CALLOUT_TIME', 0) or 0),
            record.get('ENTRY_POINT', ''),
            record.get('QUIDDITY', ''),
            record.get('URI', ''),
            int(record.get('NUMBER_SOQL_QUERIES', 0) or 0),
            0,  # number_dml_statements - not in this log
            0,  # number_dml_rows - not in this log
            record.get('IS_LONG_RUNNING_REQUEST', '').upper() == 'TRUE',
            record.get('CLIENT_IP', ''),
            record.get('SESSION_KEY', ''),
            processing_run_id
        ))
    
    # Insert into database
    async with pool.acquire() as conn:
        inserted = await conn.executemany(
            """
            INSERT INTO apex_executions (
                request_id, event_log_id, timestamp, organization_id, user_id,
                run_time, cpu_time, exec_time, db_total_time, callout_time,
                entry_point, quiddity, uri, number_soql_queries, number_dml_statements,
                number_dml_rows, is_long_running_request, client_ip, session_key,
                processing_run_id
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19, $20)
            ON CONFLICT (request_id, event_log_id) DO NOTHING
            """,
            data
        )
    
    print(f"    ✅ Inserted {len(data)} ApexExecution records")
    return len(data)

async def process_apex_callout(pool, csv_content, event_log_id, processing_run_id):
    """Parse and insert ApexCallout records"""
    print("  📊 Processing ApexCallout records...")
    
    reader = csv.DictReader(io.StringIO(csv_content))
    records = list(reader)
    
    if not records:
        return 0
    
    # Prepare data for bulk insert
    data = []
    for record in records:
        timestamp = parse_timestamp(record.get('TIMESTAMP', ''))
        if not timestamp:
            timestamp = parse_timestamp(record.get('TIMESTAMP_DERIVED', ''))
        
        data.append((
            record.get('REQUEST_ID', ''),
            event_log_id,
            timestamp or datetime.now(),
            record.get('ORGANIZATION_ID', ''),
            record.get('USER_ID', ''),
            record.get('URL', ''),
            record.get('METHOD', ''),
            record.get('TYPE', ''),
            int(record.get('TIME', 0) or 0),
            int(record.get('RUN_TIME', 0) or 0),
            int(record.get('CPU_TIME', 0) or 0),
            int(record.get('REQUEST_SIZE', -1) or -1),
            int(record.get('RESPONSE_SIZE', 0) or 0),
            int(record.get('STATUS_CODE', 0) or 0) if record.get('STATUS_CODE') else None,
            record.get('SUCCESS', '').upper() == 'TRUE' if record.get('SUCCESS') else None,
            record.get('CLIENT_IP', ''),
            record.get('SESSION_KEY', ''),
            processing_run_id
        ))
    
    # Insert into database
    async with pool.acquire() as conn:
        inserted = await conn.executemany(
            """
            INSERT INTO apex_callouts (
                request_id, event_log_id, timestamp, organization_id, user_id,
                url, method, type, time, run_time, cpu_time,
                request_size, response_size, status_code, success,
                client_ip, session_key, processing_run_id
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18)
            ON CONFLICT (request_id, event_log_id) DO NOTHING
            """,
            data
        )
    
    print(f"    ✅ Inserted {len(data)} ApexCallout records")
    return len(data)

async def main():
    print("=" * 60)
    print("PROCESSING APEX LOGS INTO POSTGRESQL")
    print("=" * 60)
    
    try:
        # Create database pool
        pool = await create_db_pool()
        print("✅ Connected to PostgreSQL")
        
        # Connect to Salesforce
        sf = connect_to_salesforce()
        print(f"✅ Connected to Salesforce: {sf.sf_instance}")
        
        # Create processing run
        import uuid
        processing_run_id = str(uuid.uuid4())
        
        # Query for Apex Event Logs
        query = """
            SELECT Id, EventType, LogDate, LogFile, LogFileLength
            FROM EventLogFile 
            WHERE EventType IN ('ApexExecution', 'ApexCallout')
            AND LogDate >= LAST_N_DAYS:30
            ORDER BY EventType, LogDate DESC
        """
        
        result = sf.query(query)
        
        if not result['records']:
            print("\n⚠️  No Apex Event Logs found")
            return
        
        print(f"\n📦 Found {len(result['records'])} Apex Event Logs to process")
        
        total_records = 0
        
        # Process each log
        for record in result['records']:
            event_type = record['EventType']
            event_id = record['Id']
            
            print(f"\n🔄 Processing {event_type} ({event_id})...")
            
            # Download the log
            csv_content = download_event_log(sf, event_id, event_type)
            
            if csv_content:
                # Process based on type
                if event_type == 'ApexExecution':
                    count = await process_apex_execution(pool, csv_content, event_id, processing_run_id)
                    total_records += count
                elif event_type == 'ApexCallout':
                    count = await process_apex_callout(pool, csv_content, event_id, processing_run_id)
                    total_records += count
        
        print("\n" + "=" * 60)
        print(f"✅ PROCESSING COMPLETE")
        print(f"   Total records inserted: {total_records}")
        
        # Show statistics
        async with pool.acquire() as conn:
            exec_count = await conn.fetchval("SELECT COUNT(*) FROM apex_executions")
            callout_count = await conn.fetchval("SELECT COUNT(*) FROM apex_callouts")
            
            print(f"\n📊 Database Statistics:")
            print(f"   - Total ApexExecution records: {exec_count}")
            print(f"   - Total ApexCallout records: {callout_count}")
            
            # Get some metrics
            apex_stats = await conn.fetchrow(
                "SELECT * FROM get_apex_stats($1, $2, NULL)",
                datetime(2025, 8, 1),
                datetime.now()
            )
            
            if apex_stats:
                print(f"\n📈 Apex Metrics:")
                print(f"   - Total Executions: {apex_stats['total_executions']}")
                print(f"   - Avg CPU Time: {apex_stats['avg_cpu_time']}ms")
                print(f"   - Avg DB Time: {apex_stats['avg_db_time']}ms")
                print(f"   - Total SOQL Queries: {apex_stats['total_soql_queries']}")
                print(f"   - Total Callouts: {apex_stats['total_callouts']}")
                if apex_stats['callout_success_rate']:
                    print(f"   - Callout Success Rate: {apex_stats['callout_success_rate']}%")
                
                if apex_stats['top_entry_points']:
                    print(f"\n   Top Entry Points:")
                    for entry in apex_stats['top_entry_points']:
                        print(f"     - {entry['entry_point']}: {entry['count']} calls (avg CPU: {entry['avg_cpu_time']}ms)")
        
        await pool.close()
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())