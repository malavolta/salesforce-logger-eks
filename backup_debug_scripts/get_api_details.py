#!/usr/bin/env python3
import os
import sys
import json
import base64
import requests
from datetime import datetime, timedelta
from dotenv import load_dotenv
from simple_salesforce import Salesforce
import pandas as pd

# Load environment
load_dotenv('.env.local')

def get_salesforce_connection():
    """Establish Salesforce connection"""
    return Salesforce(
        username=os.getenv('SF_USERNAME'),
        password=os.getenv('SF_PASSWORD'),
        security_token=os.getenv('SF_TOKEN'),
        domain=os.getenv('SF_DOMAIN', 'login')
    )

def download_log_file_content(sf, log_id):
    """Download the actual log file content"""
    try:
        # Get the log file URL
        log_record = sf.EventLogFile.get(log_id)
        log_file_url = log_record.get('LogFile')
        
        if not log_file_url:
            print(f"  ⚠️  No LogFile URL for {log_id}")
            return None
        
        # Download using the session
        full_url = f"{sf.base_url}{log_file_url}"
        headers = {
            'Authorization': f'Bearer {sf.session_id}',
            'Accept': 'text/csv'
        }
        
        response = requests.get(full_url, headers=headers)
        
        if response.status_code == 200:
            return response.text
        else:
            print(f"  ❌ Error downloading: {response.status_code}")
            return None
            
    except Exception as e:
        print(f"  ❌ Error: {str(e)}")
        return None

def parse_api_log_content(csv_content, event_type):
    """Parse CSV content and extract API details"""
    try:
        # Convert CSV string to DataFrame
        import io
        df = pd.read_csv(io.StringIO(csv_content))
        
        print(f"\n  📊 Found {len(df)} records")
        print(f"  Columns available: {', '.join(df.columns[:10])}")
        
        # Extract key fields based on event type
        if event_type == 'RestApi':
            # RestApi specific fields
            key_fields = ['EVENT_TYPE', 'TIMESTAMP', 'REQUEST_ID', 'SESSION_KEY', 
                         'USER_ID', 'USER_NAME', 'URI', 'METHOD', 'CLIENT_IP',
                         'REQUEST_SIZE', 'RESPONSE_SIZE', 'CPU_TIME', 'RUN_TIME',
                         'DB_TOTAL_TIME', 'STATUS_CODE', 'USER_TYPE']
        elif event_type == 'API':
            # SOAP API fields
            key_fields = ['EVENT_TYPE', 'TIMESTAMP', 'API_TYPE', 'API_VERSION',
                         'CLIENT_NAME', 'METHOD_NAME', 'USER_ID', 'USER_NAME',
                         'REQUEST_SIZE', 'RESPONSE_SIZE', 'CPU_TIME', 'RUN_TIME',
                         'DB_TOTAL_TIME', 'STATUS']
        elif event_type == 'ApexCallout':
            # Apex Callout fields
            key_fields = ['EVENT_TYPE', 'TIMESTAMP', 'URL', 'METHOD', 'REQUEST_SIZE',
                         'RESPONSE_SIZE', 'TIME', 'SUCCESS', 'USER_ID', 'USER_NAME']
        else:
            # Generic fields
            key_fields = df.columns[:15].tolist()
        
        # Filter to available fields
        available_fields = [f for f in key_fields if f in df.columns]
        
        if available_fields:
            # Show sample records with details
            sample_df = df[available_fields].head(10)
            return sample_df
        else:
            print(f"  ⚠️  Expected fields not found. Available: {df.columns.tolist()}")
            return df.head(5)
            
    except Exception as e:
        print(f"  ❌ Error parsing CSV: {str(e)}")
        return None

def main():
    print("=== Salesforce API Details Extractor ===\n")
    
    # Connect to Salesforce
    print("Connecting to Salesforce...")
    sf = get_salesforce_connection()
    print(f"✅ Connected to: {sf.base_url}\n")
    
    # Query for API-related Event Log Files
    print("Fetching API Event Logs...")
    
    # Last 7 days to ensure we get data
    end_date = datetime.utcnow()
    start_date = end_date - timedelta(days=7)
    
    query = f"""
        SELECT Id, EventType, LogDate, LogFileLength, Interval, Sequence
        FROM EventLogFile
        WHERE EventType IN ('RestApi', 'API', 'ApexCallout')
        AND LogDate >= {start_date.strftime('%Y-%m-%dT%H:%M:%S.000+0000')}
        ORDER BY LogDate DESC
        LIMIT 5
    """
    
    result = sf.query(query)
    logs = result.get('records', [])
    
    print(f"Found {len(logs)} API log files\n")
    
    if not logs:
        print("❌ No API logs found in the last 7 days")
        print("\nTrying to find ANY Event Log Files...")
        
        query_any = "SELECT Id, EventType, LogDate FROM EventLogFile ORDER BY LogDate DESC LIMIT 5"
        result_any = sf.query(query_any)
        
        if result_any.get('records'):
            print("\nAvailable Event Types:")
            for log in result_any['records']:
                print(f"  - {log['EventType']}: {log['LogDate']}")
        return
    
    # Process each log file
    for log in logs:
        log_id = log['Id']
        event_type = log['EventType']
        log_date = log['LogDate']
        
        print(f"\n{'='*60}")
        print(f"Processing {event_type} log from {log_date}")
        print(f"Log ID: {log_id}")
        print(f"Size: {log.get('LogFileLength', 0)} bytes")
        
        # Download log content
        print("\n  Downloading log file content...")
        content = download_log_file_content(sf, log_id)
        
        if content:
            # Parse and display details
            df = parse_api_log_content(content, event_type)
            
            if df is not None and not df.empty:
                print("\n  📋 Sample API Calls with Details:")
                print("-" * 50)
                
                # Display based on event type
                if event_type == 'RestApi':
                    for idx, row in df.head(5).iterrows():
                        print(f"\n  Call #{idx + 1}:")
                        print(f"    🔗 Endpoint: {row.get('URI', 'N/A')}")
                        print(f"    📝 Method: {row.get('METHOD', 'N/A')}")
                        print(f"    👤 User: {row.get('USER_NAME', 'N/A')}")
                        print(f"    📊 Status: {row.get('STATUS_CODE', 'N/A')}")
                        print(f"    ⏱️  Runtime: {row.get('RUN_TIME', 'N/A')} ms")
                        print(f"    📦 Request Size: {row.get('REQUEST_SIZE', 'N/A')} bytes")
                        print(f"    📤 Response Size: {row.get('RESPONSE_SIZE', 'N/A')} bytes")
                        
                elif event_type == 'API':
                    for idx, row in df.head(5).iterrows():
                        print(f"\n  Call #{idx + 1}:")
                        print(f"    🔗 Method: {row.get('METHOD_NAME', 'N/A')}")
                        print(f"    📝 API Type: {row.get('API_TYPE', 'N/A')}")
                        print(f"    👤 User: {row.get('USER_NAME', 'N/A')}")
                        print(f"    📊 Status: {row.get('STATUS', 'N/A')}")
                        print(f"    ⏱️  Runtime: {row.get('RUN_TIME', 'N/A')} ms")
                        
                elif event_type == 'ApexCallout':
                    for idx, row in df.head(5).iterrows():
                        print(f"\n  Call #{idx + 1}:")
                        print(f"    🔗 URL: {row.get('URL', 'N/A')}")
                        print(f"    📝 Method: {row.get('METHOD', 'N/A')}")
                        print(f"    ✅ Success: {row.get('SUCCESS', 'N/A')}")
                        print(f"    ⏱️  Time: {row.get('TIME', 'N/A')} ms")
                
                # Save to CSV for detailed analysis
                output_file = f"{event_type}_{log_date.replace(':', '-')}.csv"
                df.to_csv(output_file, index=False)
                print(f"\n  💾 Full data saved to: {output_file}")
                
    print("\n" + "="*60)
    print("✅ Analysis complete!")
    print("\nTo see more details, open the CSV files created or query the database:")
    print("  SELECT data FROM event_logs WHERE event_type = 'RestApi';")

if __name__ == "__main__":
    main()