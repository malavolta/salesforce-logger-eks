#!/usr/bin/env python3
"""
Script to describe EventLogFile object and get available fields
"""

import os
from simple_salesforce import Salesforce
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

def main():
    print("=" * 60)
    print("SALESFORCE EVENTLOGFILE OBJECT DESCRIPTION")
    print("=" * 60)
    
    try:
        # Connect to Salesforce
        sf = connect_to_salesforce()
        print(f"✅ Connected to Salesforce: {sf.sf_instance}\n")
        
        # Describe EventLogFile object
        describe = sf.EventLogFile.describe()
        
        print("📋 EventLogFile Object Fields:")
        print("-" * 40)
        
        # Print all available fields
        for field in describe['fields']:
            print(f"  - {field['name']} ({field['type']})")
            if field['label'] != field['name']:
                print(f"    Label: {field['label']}")
        
        print("\n🔍 Let's query with correct field names:")
        
        # Now query with correct fields
        query = """
            SELECT Id, EventType, LogDate, LogFile, LogFileLength, CreatedDate
            FROM EventLogFile 
            WHERE LogDate >= LAST_N_DAYS:30
            ORDER BY EventType, LogDate DESC
        """
        
        result = sf.query(query)
        
        print(f"\n✅ Found {len(result['records'])} Event Log Files")
        
        # Group by EventType
        event_types = {}
        for record in result['records']:
            event_type = record['EventType']
            if event_type not in event_types:
                event_types[event_type] = []
            event_types[event_type].append(record)
        
        print(f"\n📊 Event Types Available:")
        print("-" * 40)
        for event_type, records in event_types.items():
            print(f"  {event_type}: {len(records)} files")
            
        # Look for Apex-related types
        apex_types = [et for et in event_types.keys() if 'Apex' in et or 'Trigger' in et or 'Callout' in et]
        
        if apex_types:
            print(f"\n🎯 APEX-RELATED EVENT TYPES FOUND:")
            for at in apex_types:
                print(f"  - {at}: {len(event_types[at])} files")
                # Show a sample
                sample = event_types[at][0]
                print(f"    Sample ID: {sample['Id']}")
                print(f"    Log Date: {sample['LogDate']}")
                print(f"    File Size: {sample['LogFileLength']} bytes")
        else:
            print("\n⚠️  No Apex-specific Event Types found")
            
    except Exception as e:
        print(f"❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main()