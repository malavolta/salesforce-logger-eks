#!/usr/bin/env python3
"""
Script to investigate available Apex-related Event Log types in Salesforce
"""

import os
from simple_salesforce import Salesforce
from datetime import datetime, timedelta
from dotenv import load_dotenv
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

def get_available_event_types(sf):
    """Query all available Event Log File types"""
    print("🔍 Querying available Event Log File types...")
    
    # Query for all Event Log Files from the last 30 days
    # Note: The field name is RecordCount, not Records
    query = """
        SELECT EventType, LogDate, LogFileLength, RecordCount, 
               CreatedDate, Id, LogFile
        FROM EventLogFile 
        WHERE LogDate >= LAST_N_DAYS:30
        ORDER BY EventType, LogDate DESC
    """
    
    result = sf.query(query)
    
    # Group by EventType
    event_types = {}
    for record in result['records']:
        event_type = record['EventType']
        if event_type not in event_types:
            event_types[event_type] = {
                'count': 0,
                'total_records': 0,
                'total_size': 0,
                'latest_date': record['LogDate'],
                'example_id': record['Id']
            }
        event_types[event_type]['count'] += 1
        event_types[event_type]['total_records'] += record['RecordCount'] or 0
        event_types[event_type]['total_size'] += record['LogFileLength'] or 0
    
    return event_types

def analyze_apex_logs(sf):
    """Specifically look for Apex-related Event Log types"""
    print("\n🎯 Analyzing Apex-related Event Log types...")
    
    apex_event_types = [
        'ApexExecution',      # Apex code execution
        'ApexTrigger',        # Apex trigger execution
        'ApexCallout',        # HTTP callouts from Apex
        'ApexSoap',          # SOAP calls from Apex
        'ApexUnexpectedException',  # Unhandled Apex exceptions
        'WaveChange',        # Analytics changes
        'WaveInteraction',   # Analytics interactions
        'WavePerformance',   # Analytics performance
        'ApexRestApi',       # Apex REST API calls
        'ConcurrentLongRunningApexLimit',  # Long-running Apex
        'BulkApi',           # Bulk API operations
        'AsyncApexJob',      # Async Apex jobs (batch, queueable, etc.)
    ]
    
    found_apex_logs = {}
    
    for event_type in apex_event_types:
        query = f"""
            SELECT COUNT(Id) count, MAX(LogDate) latest, MIN(LogDate) earliest,
                   SUM(RecordCount) total_records
            FROM EventLogFile 
            WHERE EventType = '{event_type}' 
            AND LogDate >= LAST_N_DAYS:30
        """
        
        try:
            result = sf.query(query)
            if result['records'][0]['count'] > 0:
                found_apex_logs[event_type] = {
                    'count': result['records'][0]['count'],
                    'latest': result['records'][0]['latest'],
                    'earliest': result['records'][0]['earliest'],
                    'total_records': result['records'][0]['total_records']
                }
                print(f"  ✅ {event_type}: {result['records'][0]['count']} files found")
        except Exception as e:
            print(f"  ⚠️  Error querying {event_type}: {str(e)}")
    
    return found_apex_logs

def get_apex_execution_sample(sf):
    """Get a sample of ApexExecution log if available"""
    print("\n📋 Looking for ApexExecution sample data...")
    
    query = """
        SELECT Id, EventType, LogDate, LogFile, RecordCount, LogFileLength
        FROM EventLogFile 
        WHERE EventType IN ('ApexExecution', 'ApexTrigger', 'ApexCallout', 'ApexUnexpectedException')
        AND LogDate >= LAST_N_DAYS:30
        ORDER BY LogDate DESC
        LIMIT 5
    """
    
    result = sf.query(query)
    return result['records']

def check_debug_logs(sf):
    """Check if Debug Logs (ApexLog) are available"""
    print("\n🐛 Checking for Debug Logs (ApexLog)...")
    
    try:
        # ApexLog is different from EventLogFile
        query = """
            SELECT Id, Application, DurationMilliseconds, Location, 
                   LogLength, Operation, Status, LogUser.Name,
                   StartTime, Request
            FROM ApexLog
            WHERE StartTime >= LAST_N_DAYS:1
            ORDER BY StartTime DESC
            LIMIT 10
        """
        
        result = sf.query(query)
        print(f"  Found {len(result['records'])} debug logs in the last 24 hours")
        
        if result['records']:
            print("\n  Sample Debug Log entries:")
            for log in result['records'][:3]:
                print(f"    - {log['Operation']} | {log['Status']} | {log['DurationMilliseconds']}ms | User: {log['LogUser']['Name']}")
        
        return result['records']
    except Exception as e:
        print(f"  ⚠️  Error accessing ApexLog: {str(e)}")
        return []

def check_async_apex_jobs(sf):
    """Check AsyncApexJob for batch, queueable, and scheduled Apex"""
    print("\n⚡ Checking Async Apex Jobs...")
    
    try:
        query = """
            SELECT Id, ApexClass.Name, Status, JobType, 
                   TotalJobItems, JobItemsProcessed, NumberOfErrors,
                   CreatedDate, CompletedDate, MethodName
            FROM AsyncApexJob
            WHERE CreatedDate >= LAST_N_DAYS:7
            ORDER BY CreatedDate DESC
            LIMIT 10
        """
        
        result = sf.query(query)
        print(f"  Found {len(result['records'])} async Apex jobs in the last 7 days")
        
        if result['records']:
            print("\n  Job Types distribution:")
            job_types = {}
            for job in result['records']:
                job_type = job['JobType']
                if job_type not in job_types:
                    job_types[job_type] = 0
                job_types[job_type] += 1
            
            for jt, count in job_types.items():
                print(f"    - {jt}: {count} jobs")
        
        return result['records']
    except Exception as e:
        print(f"  ⚠️  Error accessing AsyncApexJob: {str(e)}")
        return []

def main():
    print("=" * 60)
    print("SALESFORCE APEX LOGS INVESTIGATION")
    print("=" * 60)
    
    try:
        # Connect to Salesforce
        sf = connect_to_salesforce()
        print(f"✅ Connected to Salesforce: {sf.sf_instance}")
        
        # Get all available Event Log types
        event_types = get_available_event_types(sf)
        
        print(f"\n📊 Found {len(event_types)} different Event Log types:")
        print("-" * 40)
        
        # Sort by total records
        sorted_types = sorted(event_types.items(), key=lambda x: x[1]['total_records'], reverse=True)
        
        for event_type, stats in sorted_types:
            print(f"  {event_type}:")
            print(f"    - Files: {stats['count']}")
            print(f"    - Total Records: {stats['total_records']:,}")
            print(f"    - Total Size: {stats['total_size']:,} bytes")
            print(f"    - Latest: {stats['latest_date']}")
            print(f"    - Example ID: {stats['example_id']}")
        
        # Analyze Apex-specific logs
        apex_logs = analyze_apex_logs(sf)
        
        if apex_logs:
            print(f"\n✅ Found {len(apex_logs)} Apex-related Event Log types")
        else:
            print("\n⚠️  No Apex-specific Event Logs found in the last 30 days")
        
        # Get samples
        samples = get_apex_execution_sample(sf)
        if samples:
            print(f"\n📝 Sample Apex Event Logs available for download:")
            for sample in samples:
                print(f"  - {sample['EventType']}: {sample['Id']} ({sample['RecordCount']} records)")
        
        # Check Debug Logs
        debug_logs = check_debug_logs(sf)
        
        # Check Async Apex Jobs
        async_jobs = check_async_apex_jobs(sf)
        
        print("\n" + "=" * 60)
        print("RECOMMENDATIONS:")
        print("=" * 60)
        
        print("""
1. **For Apex Execution Monitoring:**
   - Use 'ApexExecution' Event Logs for detailed Apex execution metrics
   - Use 'ApexTrigger' for trigger-specific monitoring
   - Use 'ApexCallout' for external integration monitoring

2. **For Error Tracking:**
   - Use 'ApexUnexpectedException' for unhandled exceptions
   - Enable Debug Logs (ApexLog) for detailed troubleshooting

3. **For Performance Analysis:**
   - Use 'ConcurrentLongRunningApexLimit' for long-running processes
   - Monitor AsyncApexJob for batch/queueable job performance

4. **Data Available in Apex Event Logs:**
   - Execution time and CPU time
   - Database operations count
   - SOQL queries executed
   - Governor limit consumption
   - User and request context
   - Entry/exit points
   - Exception details (if any)
        """)
        
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()