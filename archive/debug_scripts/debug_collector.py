#!/usr/bin/env python3
import asyncio
import os
import sys
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Add src to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load environment
load_dotenv('.env.local')

# Import components
from src.collector.salesforce_client import SalesforceClient
from src.collector.database import DatabaseManager
from src.config.settings import settings

async def test_collection():
    print("=== Testing Salesforce Collector ===")
    print(f"Test Mode: {settings.test_mode}")
    
    # Initialize components
    db_manager = DatabaseManager()
    sf_client = SalesforceClient()
    
    try:
        # Connect to database
        print("\n1. Connecting to database...")
        await db_manager.connect()
        print("   ✅ Database connected")
        
        # Get logs from Salesforce
        print("\n2. Fetching logs from Salesforce...")
        logs = await sf_client.get_event_logs(hours_back=48)
        print(f"   ✅ Retrieved {len(logs)} logs")
        
        if logs:
            # Show sample log
            print(f"\n   Sample log:")
            sample = logs[0]
            for key, value in sample.items():
                print(f"     {key}: {value}")
            
            # Insert logs
            print(f"\n3. Inserting logs into database...")
            inserted = await db_manager.insert_logs_batch(logs)
            print(f"   ✅ Inserted {inserted} logs")
            
            # Verify in database
            print("\n4. Verifying in database...")
            stats = await db_manager.get_stats()
            print(f"   Total logs: {stats['total_logs']}")
            print(f"   Event types: {stats['event_types']}")
            
            # Query inserted data
            query = """
                SELECT event_type, COUNT(*) 
                FROM event_logs 
                GROUP BY event_type 
                ORDER BY COUNT(*) DESC
                LIMIT 5
            """
            async with db_manager.pool.connection() as conn:
                result = await conn.fetch(query)
                print("\n   Top event types:")
                for row in result:
                    print(f"     - {row['event_type']}: {row['count']}")
        else:
            print("   ⚠️  No logs available")
            
    except Exception as e:
        print(f"\n❌ Error: {str(e)}")
        import traceback
        traceback.print_exc()
    finally:
        await db_manager.close()
        print("\n✅ Test completed")

if __name__ == "__main__":
    asyncio.run(test_collection())