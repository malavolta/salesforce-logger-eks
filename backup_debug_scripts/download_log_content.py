#!/usr/bin/env python3
import asyncio
import os
import sys
import json
import csv
import io
import gzip
from datetime import datetime
from dotenv import load_dotenv
from simple_salesforce import Salesforce
import asyncpg

# Load environment
load_dotenv('.env.local')

# Database connection
DB_URL = f"postgresql://{os.getenv('DB_USER', 'sfadmin')}:{os.getenv('DB_PASSWORD', 'sfpass123')}@{os.getenv('DB_HOST', 'localhost')}:{os.getenv('DB_PORT', 15432)}/{os.getenv('DB_NAME', 'salesforce_logs')}"

async def download_and_parse_logs():
    print("=== Downloading Salesforce Event Log Content ===\n")
    
    # Connect to Salesforce
    sf = Salesforce(
        username=os.getenv('SF_USERNAME'),
        password=os.getenv('SF_PASSWORD'),
        security_token=os.getenv('SF_TOKEN'),
        domain=os.getenv('SF_DOMAIN', 'login')
    )
    
    # Connect to database
    conn = await asyncpg.connect(DB_URL)
    
    try:
        # Get logs that need content download
        logs = await conn.fetch("""
            SELECT id, event_id, event_type, log_file, data
            FROM event_logs
            WHERE event_type IN ('RestApi', 'API', 'ApexCallout')
            LIMIT 5
        """)
        
        print(f"Found {len(logs)} API-related logs to process\n")
        
        for log in logs:
            event_id = log['event_id']
            event_type = log['event_type']
            log_file = log['log_file']
            
            print(f"Processing {event_type} log: {event_id}")
            
            try:
                # Download the log file content
                print(f"  Downloading from: {log_file}")
                
                # Get the log file content
                response = sf.restful(log_file, method='GET')
                
                # The response is the raw CSV data
                if isinstance(response, bytes):
                    # Try to decompress if it's gzipped
                    try:
                        content = gzip.decompress(response).decode('utf-8')
                    except:
                        content = response.decode('utf-8')
                else:
                    content = response
                
                # Parse CSV content
                reader = csv.DictReader(io.StringIO(content))
                rows = list(reader)
                
                print(f"  Found {len(rows)} records in log file")
                
                if rows and event_type == 'RestApi':
                    # Show sample RestApi record
                    sample = rows[0]
                    print(f"  Sample fields available:")
                    for key in list(sample.keys())[:10]:
                        print(f"    - {key}: {sample.get(key, '')[:50]}")
                    
                    # Extract key API information
                    api_calls = []
                    for row in rows[:10]:  # Process first 10 for demo
                        api_calls.append({
                            'uri': row.get('URI', ''),
                            'method': row.get('METHOD', ''),
                            'user': row.get('USER_NAME', ''),
                            'status': row.get('STATUS_CODE', ''),
                            'cpu_time': row.get('CPU_TIME', ''),
                            'run_time': row.get('RUN_TIME', ''),
                            'db_total_time': row.get('DB_TOTAL_TIME', ''),
                            'request_size': row.get('REQUEST_SIZE', ''),
                            'response_size': row.get('RESPONSE_SIZE', '')
                        })
                    
                    # Update database with parsed content
                    enhanced_data = log['data'].copy()
                    enhanced_data['parsed_records'] = api_calls
                    enhanced_data['total_records'] = len(rows)
                    
                    await conn.execute("""
                        UPDATE event_logs 
                        SET data = $1,
                            processed = true,
                            updated_at = CURRENT_TIMESTAMP
                        WHERE id = $2
                    """, json.dumps(enhanced_data), log['id'])
                    
                    print(f"  ✅ Updated database with parsed content\n")
                    
                    # Show some API calls
                    print("  Sample API calls found:")
                    for call in api_calls[:3]:
                        if call['uri']:
                            print(f"    {call['method']} {call['uri']} - Status: {call['status']} - User: {call['user']}")
                
            except Exception as e:
                print(f"  ❌ Error processing log: {str(e)}\n")
                continue
        
        # Show summary of API data
        print("\n=== Summary of API Data ===")
        
        result = await conn.fetchrow("""
            SELECT COUNT(*) as total,
                   COUNT(CASE WHEN processed = true THEN 1 END) as processed
            FROM event_logs
            WHERE event_type IN ('RestApi', 'API', 'ApexCallout')
        """)
        
        print(f"Total API logs: {result['total']}")
        print(f"Processed with content: {result['processed']}")
        
        # Query parsed API calls
        parsed_apis = await conn.fetch("""
            SELECT 
                event_type,
                data->'parsed_records'->0->>'uri' as sample_uri,
                data->'parsed_records'->0->>'method' as sample_method,
                data->>'total_records' as total_records
            FROM event_logs
            WHERE processed = true
            AND event_type IN ('RestApi', 'API')
            LIMIT 5
        """)
        
        if parsed_apis:
            print("\nSample parsed API endpoints:")
            for api in parsed_apis:
                if api['sample_uri']:
                    print(f"  {api['sample_method']} {api['sample_uri']} ({api['total_records']} total calls)")
        
    finally:
        await conn.close()
        print("\n✅ Download complete")

if __name__ == "__main__":
    asyncio.run(download_and_parse_logs())