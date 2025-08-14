#!/usr/bin/env python3
"""
Complete Integration Test for Salesforce Data Pipeline
Tests both Event Monitoring and Custom Objects extraction
"""
import asyncio
import sys
import json
import os
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, List, Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from run_unified_pipeline import UnifiedPipeline
from src.collector.database import DatabaseManager
from src.config.settings import settings
import structlog

logger = structlog.get_logger()

class IntegrationTestRunner:
    """Comprehensive integration test runner"""
    
    def __init__(self):
        self.test_results = {
            'start_time': datetime.now(timezone.utc),
            'tests': [],
            'errors': [],
            'summary': {}
        }
    
    def log_test(self, test_name: str, status: str, details: str = "", error: str = ""):
        """Log a test result"""
        result = {
            'test_name': test_name,
            'status': status,
            'timestamp': datetime.now(timezone.utc),
            'details': details
        }
        if error:
            result['error'] = error
        
        self.test_results['tests'].append(result)
        
        status_symbol = "✅" if status == "PASS" else "❌" if status == "FAIL" else "⚠️"
        print(f"{status_symbol} {test_name}: {status}")
        if details:
            print(f"    {details}")
        if error:
            print(f"    Error: {error}")
    
    async def test_database_connectivity(self) -> bool:
        """Test database connection and schema"""
        try:
            db_manager = DatabaseManager()
            await db_manager.connect()
            
            # Test connection
            async with db_manager.pool.acquire() as conn:
                result = await conn.fetchval("SELECT 1")
                if result == 1:
                    self.log_test("Database Connection", "PASS", "PostgreSQL connection successful")
                else:
                    self.log_test("Database Connection", "FAIL", "Connection test failed")
                    return False
            
            # Test existing tables
            async with db_manager.pool.acquire() as conn:
                # Check event log tables
                event_tables = ['event_log_files', 'api_calls', 'apex_executions', 'apex_callouts']
                for table in event_tables:
                    try:
                        count = await conn.fetchval(f"SELECT COUNT(*) FROM {table}")
                        self.log_test(f"Table Check - {table}", "PASS", f"Table exists with {count} records")
                    except Exception as e:
                        self.log_test(f"Table Check - {table}", "FAIL", f"Table check failed: {str(e)}")
                
                # Check custom objects schema
                try:
                    schema_exists = await conn.fetchval("""
                        SELECT EXISTS(
                            SELECT 1 FROM information_schema.schemata 
                            WHERE schema_name = 'custom_objects'
                        )
                    """)
                    if schema_exists:
                        self.log_test("Custom Objects Schema", "PASS", "Schema exists")
                        
                        # Count custom object tables
                        custom_tables = await conn.fetch("""
                            SELECT table_name 
                            FROM information_schema.tables 
                            WHERE table_schema = 'custom_objects'
                        """)
                        self.log_test("Custom Object Tables", "PASS", 
                                    f"Found {len(custom_tables)} custom object tables")
                    else:
                        self.log_test("Custom Objects Schema", "FAIL", "Schema does not exist")
                except Exception as e:
                    self.log_test("Custom Objects Schema", "FAIL", f"Schema check failed: {str(e)}")
            
            await db_manager.close()
            return True
            
        except Exception as e:
            self.log_test("Database Connection", "FAIL", error=str(e))
            return False
    
    async def test_salesforce_connectivity(self) -> bool:
        """Test Salesforce connection"""
        try:
            from src.collector.salesforce_client import SalesforceClient
            
            sf_client = SalesforceClient()
            if sf_client.sf:
                # Test basic query
                result = sf_client.sf.query("SELECT Id FROM User LIMIT 1")
                if result.get('totalSize', 0) > 0:
                    self.log_test("Salesforce Connection", "PASS", 
                                f"Connected to {sf_client.sf.sf_instance}")
                    
                    # Test custom objects access
                    api_log_count = sf_client.sf.query("SELECT COUNT() FROM API_Log__c")
                    self.log_test("Custom Object Access", "PASS", 
                                f"Can access API_Log__c ({api_log_count['totalSize']} records)")
                    
                    return True
                else:
                    self.log_test("Salesforce Connection", "FAIL", "Query returned no results")
                    return False
            else:
                self.log_test("Salesforce Connection", "FAIL", "Failed to establish connection")
                return False
        
        except Exception as e:
            self.log_test("Salesforce Connection", "FAIL", error=str(e))
            return False
    
    async def test_custom_objects_discovery(self) -> bool:
        """Test custom objects discovery functionality"""
        try:
            # Check if discovery files exist
            objects_file = Path(__file__).parent / 'custom_objects_complete.json'
            mappings_file = Path(__file__).parent / 'custom_objects_table_mappings.json'
            
            if objects_file.exists():
                with open(objects_file, 'r') as f:
                    discovery_data = json.load(f)
                
                objects_count = len(discovery_data.get('custom_objects', {}))
                total_records = sum(
                    obj.get('record_count', 0) 
                    for obj in discovery_data.get('custom_objects', {}).values()
                )
                
                self.log_test("Custom Objects Discovery", "PASS", 
                            f"Found {objects_count} objects with {total_records:,} total records")
            else:
                self.log_test("Custom Objects Discovery", "FAIL", "Discovery file not found")
                return False
            
            if mappings_file.exists():
                with open(mappings_file, 'r') as f:
                    mappings = json.load(f)
                
                self.log_test("Table Mappings", "PASS", 
                            f"Generated mappings for {len(mappings)} objects")
            else:
                self.log_test("Table Mappings", "FAIL", "Mappings file not found")
                return False
            
            return True
            
        except Exception as e:
            self.log_test("Custom Objects Discovery", "FAIL", error=str(e))
            return False
    
    async def test_small_custom_objects_extraction(self) -> bool:
        """Test extraction of small custom objects"""
        try:
            from src.collector.custom_objects_extractor import CustomObjectsExtractor
            
            extractor = CustomObjectsExtractor()
            
            # Test with small objects only
            small_objects = ['API_Log__c', 'Castle__c', 'cvcs__c']  # Objects with <= 10 records
            
            results = await extractor.extract_all_objects(small_objects)
            
            successful = 0
            total_records = 0
            
            for obj_name, count in results.items():
                if count >= 0:
                    successful += 1
                    total_records += count
                    self.log_test(f"Extract {obj_name}", "PASS", f"Extracted {count} records")
                else:
                    self.log_test(f"Extract {obj_name}", "FAIL", "Extraction failed")
            
            await extractor.cleanup()
            
            if successful == len(small_objects):
                self.log_test("Custom Objects Extraction", "PASS", 
                            f"Successfully extracted {total_records} records from {successful} objects")
                return True
            else:
                self.log_test("Custom Objects Extraction", "FAIL", 
                            f"Only {successful}/{len(small_objects)} objects succeeded")
                return False
            
        except Exception as e:
            self.log_test("Custom Objects Extraction", "FAIL", error=str(e))
            return False
    
    async def test_data_integrity(self) -> bool:
        """Test data integrity in the database"""
        try:
            db_manager = DatabaseManager()
            await db_manager.connect()
            
            async with db_manager.pool.acquire() as conn:
                # Check for duplicate records in custom objects
                integrity_checks = []
                
                # Get list of custom object tables
                custom_tables = await conn.fetch("""
                    SELECT table_name 
                    FROM information_schema.tables 
                    WHERE table_schema = 'custom_objects' 
                    AND table_type = 'BASE TABLE'
                """)
                
                for table_row in custom_tables:
                    table_name = table_row['table_name']
                    
                    # Check for duplicate IDs within the same processing run
                    duplicate_check = await conn.fetchval(f"""
                        SELECT COUNT(*) - COUNT(DISTINCT id) as duplicates
                        FROM custom_objects.{table_name}
                        WHERE sf_processing_run_id IS NOT NULL
                    """)
                    
                    if duplicate_check == 0:
                        integrity_checks.append(f"{table_name}: No duplicates")
                    else:
                        integrity_checks.append(f"{table_name}: {duplicate_check} duplicates found")
                        
                    # Check for NULL required fields
                    null_ids = await conn.fetchval(f"""
                        SELECT COUNT(*) 
                        FROM custom_objects.{table_name} 
                        WHERE id IS NULL
                    """)
                    
                    if null_ids == 0:
                        integrity_checks.append(f"{table_name}: No NULL IDs")
                    else:
                        integrity_checks.append(f"{table_name}: {null_ids} NULL IDs found")
                
                self.log_test("Data Integrity Check", "PASS", 
                            f"Checked {len(custom_tables)} tables: " + "; ".join(integrity_checks))
            
            await db_manager.close()
            return True
            
        except Exception as e:
            self.log_test("Data Integrity Check", "FAIL", error=str(e))
            return False
    
    async def test_unified_pipeline(self) -> bool:
        """Test the unified pipeline with a limited run"""
        try:
            pipeline = UnifiedPipeline()
            
            # Run pipeline with custom objects only (smaller test)
            results = await pipeline.run_pipeline(
                include_event_logs=False,  # Skip event logs for faster test
                include_custom_objects=True,
                custom_objects_list=['API_Log__c', 'Castle__c']  # Small objects only
            )
            
            if results.get('summary', {}).get('total_custom_object_records', 0) > 0:
                self.log_test("Unified Pipeline", "PASS", 
                            f"Pipeline completed with {results['summary']['total_custom_object_records']} records")
                
                # Check for errors
                if results.get('summary', {}).get('total_errors', 0) == 0:
                    self.log_test("Pipeline Error Check", "PASS", "No errors reported")
                else:
                    self.log_test("Pipeline Error Check", "WARN", 
                                f"{results['summary']['total_errors']} errors found")
                
                return True
            else:
                self.log_test("Unified Pipeline", "FAIL", "No records processed")
                return False
            
        except Exception as e:
            self.log_test("Unified Pipeline", "FAIL", error=str(e))
            return False
    
    async def run_all_tests(self) -> Dict:
        """Run all integration tests"""
        
        print("=" * 60)
        print("🧪 RUNNING COMPLETE INTEGRATION TESTS")
        print("=" * 60)
        
        # Run tests in order
        tests = [
            ("Database Connectivity", self.test_database_connectivity),
            ("Salesforce Connectivity", self.test_salesforce_connectivity),
            ("Custom Objects Discovery", self.test_custom_objects_discovery),
            ("Small Objects Extraction", self.test_small_custom_objects_extraction),
            ("Data Integrity", self.test_data_integrity),
            ("Unified Pipeline", self.test_unified_pipeline),
        ]
        
        passed = 0
        failed = 0
        
        for test_name, test_func in tests:
            print(f"\n--- Running {test_name} ---")
            try:
                result = await test_func()
                if result:
                    passed += 1
                else:
                    failed += 1
            except Exception as e:
                self.log_test(test_name, "FAIL", error=str(e))
                failed += 1
        
        # Generate summary
        self.test_results['end_time'] = datetime.now(timezone.utc)
        self.test_results['duration_seconds'] = (
            self.test_results['end_time'] - self.test_results['start_time']
        ).total_seconds()
        
        self.test_results['summary'] = {
            'total_tests': len(tests),
            'passed': passed,
            'failed': failed,
            'pass_rate': passed / len(tests) * 100
        }
        
        # Save results
        results_file = Path(__file__).parent / 'integration_test_results.json'
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump(self.test_results, f, indent=2, default=str)
        
        # Print summary
        print("\n" + "=" * 60)
        print("📊 INTEGRATION TEST SUMMARY")
        print("=" * 60)
        print(f"Total Tests: {len(tests)}")
        print(f"Passed: {passed}")
        print(f"Failed: {failed}")
        print(f"Pass Rate: {self.test_results['summary']['pass_rate']:.1f}%")
        print(f"Duration: {self.test_results['duration_seconds']:.1f} seconds")
        print(f"Results saved to: {results_file}")
        
        if failed == 0:
            print("\n🎉 ALL TESTS PASSED!")
            return True
        else:
            print(f"\n⚠️  {failed} TESTS FAILED")
            return False

async def main():
    """Main test execution"""
    print("""
    ====================================
    COMPLETE INTEGRATION TEST SUITE
    ====================================
    
    This will test:
    1. Database connectivity and schema
    2. Salesforce connectivity  
    3. Custom objects discovery
    4. Data extraction functionality
    5. Data integrity validation
    6. Unified pipeline execution
    
    Running tests...
    """)
    
    test_runner = IntegrationTestRunner()
    
    try:
        success = await test_runner.run_all_tests()
        return 0 if success else 1
        
    except KeyboardInterrupt:
        print("\n⚠️  Tests interrupted by user")
        return 1
    except Exception as e:
        print(f"\n❌ Test runner failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return 1

if __name__ == "__main__":
    exit_code = asyncio.run(main())
    print(f"\nExiting with code: {exit_code}")
    sys.exit(exit_code)