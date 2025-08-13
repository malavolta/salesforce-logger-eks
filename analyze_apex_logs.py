#!/usr/bin/env python3
"""
Script to download and analyze Apex-related Event Logs
"""

import os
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
    """Download Event Log content using servlet method"""
    print(f"\n📥 Downloading {event_type} log: {event_log_id}")
    
    try:
        # Method 1: Try servlet download
        servlet_url = f"https://{sf.sf_instance}/servlet/servlet.FileDownload?file={event_log_id}"
        
        headers = {
            'Authorization': f'Bearer {sf.session_id}',
            'Cookie': f'sid={sf.session_id}',
            'Accept': 'text/csv, application/octet-stream, */*'
        }
        
        response = requests.get(servlet_url, headers=headers, allow_redirects=True)
        
        if response.status_code == 200:
            # Try to decode as CSV
            try:
                content = response.content.decode('utf-8')
                return content
            except:
                # Try GZIP decompression
                try:
                    content = gzip.decompress(response.content).decode('utf-8')
                    return content
                except:
                    pass
        
        # Method 2: Try REST API with LogFile field
        query = f"SELECT LogFile FROM EventLogFile WHERE Id = '{event_log_id}'"
        result = sf.query(query)
        
        if result['records'] and result['records'][0]['LogFile']:
            # Decode base64
            log_data = base64.b64decode(result['records'][0]['LogFile'])
            
            # Try to decompress if GZIP
            try:
                log_data = gzip.decompress(log_data)
            except:
                pass
            
            # Decode to string
            content = log_data.decode('utf-8')
            return content
            
    except Exception as e:
        print(f"  ❌ Error downloading: {str(e)}")
        return None

def parse_apex_execution_log(csv_content):
    """Parse ApexExecution Event Log CSV"""
    print("\n📊 Parsing ApexExecution log...")
    
    reader = csv.DictReader(io.StringIO(csv_content))
    records = list(reader)
    
    print(f"  Found {len(records)} Apex execution records")
    
    if records:
        # Get field names
        fields = records[0].keys()
        print(f"\n  Available fields in ApexExecution logs:")
        for field in fields:
            print(f"    - {field}")
        
        # Analyze some key metrics
        print(f"\n  📈 Apex Execution Analysis:")
        
        # Group by entry point
        entry_points = {}
        for record in records:
            entry_point = record.get('ENTRY_POINT', 'Unknown')
            if entry_point not in entry_points:
                entry_points[entry_point] = []
            entry_points[entry_point].append(record)
        
        print(f"\n  Entry Points:")
        for ep, recs in entry_points.items():
            print(f"    - {ep}: {len(recs)} executions")
        
        # Analyze performance
        print(f"\n  Performance Metrics:")
        for record in records[:5]:  # Show first 5
            print(f"    - Request ID: {record.get('REQUEST_ID', 'N/A')}")
            print(f"      Entry Point: {record.get('ENTRY_POINT', 'N/A')}")
            print(f"      Run Time: {record.get('RUN_TIME', 'N/A')} ms")
            print(f"      CPU Time: {record.get('CPU_TIME', 'N/A')} ms")
            print(f"      DB Time: {record.get('DB_TOTAL_TIME', 'N/A')} ms")
            print(f"      SOQL Queries: {record.get('NUMBER_SOQL_QUERIES', 'N/A')}")
            print(f"      DML Statements: {record.get('NUMBER_DML_STATEMENTS', 'N/A')}")
            print(f"      Rows Processed: {record.get('NUMBER_DML_ROWS', 'N/A')}")
            print(f"      Status: {record.get('REQUEST_STATUS', 'N/A')}")
            print()
    
    return records

def parse_apex_callout_log(csv_content):
    """Parse ApexCallout Event Log CSV"""
    print("\n📊 Parsing ApexCallout log...")
    
    reader = csv.DictReader(io.StringIO(csv_content))
    records = list(reader)
    
    print(f"  Found {len(records)} Apex callout records")
    
    if records:
        # Get field names
        fields = records[0].keys()
        print(f"\n  Available fields in ApexCallout logs:")
        for field in fields:
            print(f"    - {field}")
        
        print(f"\n  📈 Apex Callout Analysis:")
        
        for record in records[:5]:  # Show first 5
            print(f"    - Request ID: {record.get('REQUEST_ID', 'N/A')}")
            print(f"      URL: {record.get('URL', 'N/A')}")
            print(f"      Method: {record.get('METHOD', 'N/A')}")
            print(f"      Response Status: {record.get('RESPONSE_STATUS_CODE', 'N/A')}")
            print(f"      Time: {record.get('TIME', 'N/A')} ms")
            print(f"      Request Size: {record.get('REQUEST_SIZE', 'N/A')} bytes")
            print(f"      Response Size: {record.get('RESPONSE_SIZE', 'N/A')} bytes")
            print()
    
    return records

def main():
    print("=" * 60)
    print("SALESFORCE APEX LOGS ANALYSIS")
    print("=" * 60)
    
    try:
        # Connect to Salesforce
        sf = connect_to_salesforce()
        print(f"✅ Connected to Salesforce: {sf.sf_instance}")
        
        # Query for Apex-related Event Logs
        query = """
            SELECT Id, EventType, LogDate, LogFile, LogFileLength, CreatedDate
            FROM EventLogFile 
            WHERE EventType IN ('ApexExecution', 'ApexCallout', 'ApexTrigger', 
                                'ApexUnexpectedException', 'ApexRestApi')
            AND LogDate >= LAST_N_DAYS:30
            ORDER BY EventType, LogDate DESC
        """
        
        result = sf.query(query)
        
        if not result['records']:
            print("\n⚠️  No Apex Event Logs found in the last 30 days")
            return
        
        print(f"\n✅ Found {len(result['records'])} Apex-related Event Logs:")
        
        for record in result['records']:
            print(f"  - {record['EventType']}: {record['Id']} ({record['LogDate']})")
        
        # Process each log type
        for record in result['records']:
            event_type = record['EventType']
            event_id = record['Id']
            
            # Download the log
            csv_content = download_event_log(sf, event_id, event_type)
            
            if csv_content:
                # Parse based on type
                if event_type == 'ApexExecution':
                    apex_records = parse_apex_execution_log(csv_content)
                elif event_type == 'ApexCallout':
                    callout_records = parse_apex_callout_log(csv_content)
                else:
                    print(f"\n  ℹ️  Parser not implemented for {event_type}")
                    # Show first few lines
                    lines = csv_content.split('\n')
                    print(f"  First line (headers): {lines[0]}")
                    if len(lines) > 1:
                        print(f"  Sample data: {lines[1]}")
        
        print("\n" + "=" * 60)
        print("RECOMMENDATIONS FOR APEX MONITORING:")
        print("=" * 60)
        print("""
1. **ApexExecution Logs provide:**
   - Entry points (triggers, VF pages, API calls)
   - Performance metrics (CPU, DB time)
   - Governor limit consumption
   - SOQL/DML operations count
   - Success/failure status

2. **ApexCallout Logs provide:**
   - External HTTP/SOAP calls
   - Response times and status codes
   - Request/response sizes
   - Integration monitoring

3. **To implement in your system:**
   - Add parsers for ApexExecution and ApexCallout
   - Create specific tables for Apex metrics
   - Build dashboards for:
     * Apex performance trends
     * Governor limit usage
     * External integration health
     * Error tracking

4. **Key metrics to track:**
   - Apex CPU time trends
   - Database operation counts
   - Callout success rates
   - Long-running transactions
   - Failed executions
        """)
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()