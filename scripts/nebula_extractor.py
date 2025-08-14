#!/usr/bin/env python3
"""
Nebula Logger Data Extractor
Extracts data from Nebula Logger objects when available
"""
import asyncio
import sys
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any, Optional
import asyncpg

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

from src.collector.salesforce_client import SalesforceClient
from src.collector.database import DatabaseManager
from src.config.settings import settings
import structlog

logger = structlog.get_logger()

class NebulaExtractor:
    """Extracts data from Nebula Logger objects"""
    
    def __init__(self):
        self.sf_client = SalesforceClient()
        self.db_manager = DatabaseManager()
        self.processing_run_id = uuid.uuid4()
        self.namespace = None
        self.detected_objects = {}
        
    def detect_namespace(self) -> Optional[str]:
        """Detect Nebula Logger namespace"""
        # Test with no namespace first (most common)
        possible_namespaces = ['', 'nebula', 'Nebula', 'NEBULA']
        
        for namespace in possible_namespaces:
            test_object = f"{namespace}__Log__c" if namespace else "Log__c"
            try:
                # Try a simple query instead of describe
                result = self.sf_client.sf.query(f"SELECT Id FROM {test_object} LIMIT 1")
                logger.info(f"Detected Nebula namespace: {namespace or 'none'}")
                return namespace
            except:
                continue
        
        return None
    
    def get_object_name(self, base_name: str) -> str:
        """Get full object name with namespace"""
        if self.namespace:
            return f"{self.namespace}__{base_name}"
        return base_name
    
    async def extract_logs(self) -> int:
        """Extract Log__c records"""
        object_name = self.get_object_name("Log__c")
        
        try:
            # Query all Log records
            query = f"""
            SELECT Id, Name, 
                   LoggedBy__c, LoggedByUsername__c, UserType__c,
                   SessionId__c, SessionType__c,
                   LoginApplication__c, LoginBrowser__c, LoginPlatform__c,
                   OrganizationId__c, OrganizationName__c,
                   StartTime__c, EndTime__c, LogRetentionDate__c,
                   TransactionId__c, ParentLog__c,
                   Status__c, Priority__c,
                   TotalLogEntries__c, TotalErrorLogEntries__c,
                   MaxLoggingLevel__c, SystemMode__c,
                   Comments__c, CreatedDate, LastModifiedDate
            FROM {object_name}
            ORDER BY CreatedDate DESC
            """
            
            result = self.sf_client.sf.query_all(query)
            records = result.get('records', [])
            
            if not records:
                logger.info(f"No records found in {object_name}")
                return 0
            
            # Save to PostgreSQL
            await self.db_manager.connect()
            
            async with self.db_manager.pool.acquire() as conn:
                saved = 0
                for record in records:
                    # Remove Salesforce metadata
                    if 'attributes' in record:
                        del record['attributes']
                    
                    # Insert into nebula_log table
                    await conn.execute("""
                        INSERT INTO nebula_log (
                            salesforce_id, name,
                            logged_by__c, logged_by_username__c, user_type__c,
                            session_id__c, session_type__c,
                            login_application__c, login_browser__c, login_platform__c,
                            organization_id__c, organization_name__c,
                            start_time__c, end_time__c, log_retention_date__c,
                            transaction_id__c, parent_log__c,
                            status__c, priority__c,
                            total_log_entries__c, total_error_log_entries__c,
                            max_logging_level__c, system_mode__c,
                            comments__c, created_date, last_modified_date
                        ) VALUES (
                            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                            $11, $12, $13, $14, $15, $16, $17, $18, $19,
                            $20, $21, $22, $23, $24, $25, $26
                        )
                        ON CONFLICT (salesforce_id) DO UPDATE SET
                            last_modified_date = EXCLUDED.last_modified_date
                    """,
                        record.get('Id'),
                        record.get('Name'),
                        record.get('LoggedBy__c'),
                        record.get('LoggedByUsername__c'),
                        record.get('UserType__c'),
                        record.get('SessionId__c'),
                        record.get('SessionType__c'),
                        record.get('LoginApplication__c'),
                        record.get('LoginBrowser__c'),
                        record.get('LoginPlatform__c'),
                        record.get('OrganizationId__c'),
                        record.get('OrganizationName__c'),
                        self._parse_datetime(record.get('StartTime__c')),
                        self._parse_datetime(record.get('EndTime__c')),
                        self._parse_date(record.get('LogRetentionDate__c')),
                        record.get('TransactionId__c'),
                        record.get('ParentLog__c'),
                        record.get('Status__c'),
                        record.get('Priority__c'),
                        record.get('TotalLogEntries__c'),
                        record.get('TotalErrorLogEntries__c'),
                        record.get('MaxLoggingLevel__c'),
                        record.get('SystemMode__c'),
                        record.get('Comments__c'),
                        self._parse_datetime(record.get('CreatedDate')),
                        self._parse_datetime(record.get('LastModifiedDate'))
                    )
                    saved += 1
                
                logger.info(f"Saved {saved} Log__c records")
                return saved
                
        except Exception as e:
            logger.error(f"Error extracting Log__c: {str(e)}")
            return 0
    
    async def extract_log_entries(self) -> int:
        """Extract LogEntry__c records"""
        object_name = self.get_object_name("LogEntry__c")
        
        try:
            # Query all LogEntry records
            query = f"""
            SELECT Id, Name, Log__c,
                   Message__c, MessageTruncated__c,
                   LoggingLevel__c, LoggingLevelOrdinal__c,
                   OriginType__c, OriginLocation__c, ComponentName__c,
                   StackTrace__c, ExceptionType__c, ExceptionMessage__c,
                   RecordId__c, RecordName__c, RecordSObjectType__c,
                   RecordJson__c, RecordCollectionSize__c,
                   DatabaseResultJson__c, DatabaseResultType__c,
                   HttpRequestBody__c, HttpRequestEndpoint__c, HttpRequestMethod__c,
                   HttpResponseBody__c, HttpResponseStatus__c, HttpResponseStatusCode__c,
                   EntryScenario__c, Tags__c, Topics__c,
                   Timestamp__c, TimestampString__c, ElapsedTimeMilliseconds__c,
                   CreatedDate, LastModifiedDate
            FROM {object_name}
            ORDER BY Timestamp__c DESC
            """
            
            result = self.sf_client.sf.query_all(query)
            records = result.get('records', [])
            
            if not records:
                logger.info(f"No records found in {object_name}")
                return 0
            
            # Save to PostgreSQL
            await self.db_manager.connect()
            
            async with self.db_manager.pool.acquire() as conn:
                saved = 0
                for record in records:
                    # Remove Salesforce metadata
                    if 'attributes' in record:
                        del record['attributes']
                    
                    # Insert into nebula_log_entry table
                    await conn.execute("""
                        INSERT INTO nebula_log_entry (
                            salesforce_id, name, log__c,
                            message__c, message_truncated__c,
                            logging_level__c, logging_level_ordinal__c,
                            origin_type__c, origin_location__c, component_name__c,
                            stack_trace__c, exception_type__c, exception_message__c,
                            record_id__c, record_name__c, record_sobject_type__c,
                            record_json__c, record_collection_size__c,
                            database_result_json__c, database_result_type__c,
                            http_request_body__c, http_request_endpoint__c, http_request_method__c,
                            http_response_body__c, http_response_status__c, http_response_status_code__c,
                            entry_scenario__c, tags__c, topics__c,
                            timestamp__c, timestamp_string__c, elapsed_time_milliseconds__c,
                            created_date, last_modified_date
                        ) VALUES (
                            $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                            $11, $12, $13, $14, $15, $16, $17, $18, $19, $20,
                            $21, $22, $23, $24, $25, $26, $27, $28, $29, $30,
                            $31, $32, $33, $34
                        )
                        ON CONFLICT (salesforce_id) DO UPDATE SET
                            last_modified_date = EXCLUDED.last_modified_date
                    """,
                        record.get('Id'),
                        record.get('Name'),
                        record.get('Log__c'),
                        record.get('Message__c'),
                        record.get('MessageTruncated__c'),
                        record.get('LoggingLevel__c'),
                        record.get('LoggingLevelOrdinal__c'),
                        record.get('OriginType__c'),
                        record.get('OriginLocation__c'),
                        record.get('ComponentName__c'),
                        record.get('StackTrace__c'),
                        record.get('ExceptionType__c'),
                        record.get('ExceptionMessage__c'),
                        record.get('RecordId__c'),
                        record.get('RecordName__c'),
                        record.get('RecordSObjectType__c'),
                        record.get('RecordJson__c'),
                        record.get('RecordCollectionSize__c'),
                        record.get('DatabaseResultJson__c'),
                        record.get('DatabaseResultType__c'),
                        record.get('HttpRequestBody__c'),
                        record.get('HttpRequestEndpoint__c'),
                        record.get('HttpRequestMethod__c'),
                        record.get('HttpResponseBody__c'),
                        record.get('HttpResponseStatus__c'),
                        record.get('HttpResponseStatusCode__c'),
                        record.get('EntryScenario__c'),
                        record.get('Tags__c'),
                        record.get('Topics__c'),
                        self._parse_datetime(record.get('Timestamp__c')),
                        record.get('TimestampString__c'),
                        record.get('ElapsedTimeMilliseconds__c'),
                        self._parse_datetime(record.get('CreatedDate')),
                        self._parse_datetime(record.get('LastModifiedDate'))
                    )
                    saved += 1
                
                logger.info(f"Saved {saved} LogEntry__c records")
                return saved
                
        except Exception as e:
            logger.error(f"Error extracting LogEntry__c: {str(e)}")
            return 0
    
    async def extract_tags(self) -> int:
        """Extract LoggerTag__c records"""
        object_name = self.get_object_name("LoggerTag__c")
        
        try:
            query = f"""
            SELECT Id, Name, Description__c, IsActive__c,
                   CreatedDate, LastModifiedDate
            FROM {object_name}
            """
            
            result = self.sf_client.sf.query_all(query)
            records = result.get('records', [])
            
            if not records:
                return 0
            
            await self.db_manager.connect()
            
            async with self.db_manager.pool.acquire() as conn:
                saved = 0
                for record in records:
                    if 'attributes' in record:
                        del record['attributes']
                    
                    await conn.execute("""
                        INSERT INTO nebula_logger_tag (
                            salesforce_id, name, description__c, is_active__c,
                            created_date, last_modified_date
                        ) VALUES ($1, $2, $3, $4, $5, $6)
                        ON CONFLICT (salesforce_id) DO UPDATE SET
                            last_modified_date = EXCLUDED.last_modified_date
                    """,
                        record.get('Id'),
                        record.get('Name'),
                        record.get('Description__c'),
                        record.get('IsActive__c', True),
                        self._parse_datetime(record.get('CreatedDate')),
                        self._parse_datetime(record.get('LastModifiedDate'))
                    )
                    saved += 1
                
                logger.info(f"Saved {saved} LoggerTag__c records")
                return saved
                
        except Exception as e:
            logger.error(f"Error extracting LoggerTag__c: {str(e)}")
            return 0
    
    def _parse_datetime(self, value: str) -> Optional[datetime]:
        """Parse Salesforce datetime string"""
        if not value:
            return None
        try:
            if value.endswith('Z'):
                value = value[:-1] + '+00:00'
            return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
        except:
            return None
    
    def _parse_date(self, value: str) -> Optional[str]:
        """Parse Salesforce date string"""
        if not value:
            return None
        try:
            return datetime.fromisoformat(value).date().isoformat()
        except:
            return None
    
    async def extract_all(self) -> Dict[str, int]:
        """Extract all Nebula Logger data"""
        results = {
            'run_id': str(self.processing_run_id),
            'timestamp': datetime.now(timezone.utc).isoformat(),
            'objects': {}
        }
        
        # Detect namespace
        self.namespace = self.detect_namespace()
        
        if self.namespace is None:
            logger.warning("Nebula Logger not detected in this org")
            results['error'] = "Nebula Logger not installed"
            return results
        
        logger.info(f"Starting Nebula extraction (namespace: {self.namespace or 'none'})")
        
        # Extract each object type
        try:
            # Extract Logs
            log_count = await self.extract_logs()
            results['objects']['Log__c'] = log_count
            
            # Extract Log Entries
            entry_count = await self.extract_log_entries()
            results['objects']['LogEntry__c'] = entry_count
            
            # Extract Tags
            tag_count = await self.extract_tags()
            results['objects']['LoggerTag__c'] = tag_count
            
            results['total_records'] = sum(results['objects'].values())
            
            logger.info(f"Nebula extraction complete: {results['total_records']} records")
            
        except Exception as e:
            logger.error(f"Extraction failed: {str(e)}")
            results['error'] = str(e)
        
        finally:
            if self.db_manager.pool:
                await self.db_manager.close()
        
        return results

async def main():
    """Main execution"""
    print("""
    ====================================
    NEBULA LOGGER DATA EXTRACTION
    ====================================
    
    Extracting Nebula Logger data...
    """)
    
    extractor = NebulaExtractor()
    
    try:
        results = await extractor.extract_all()
        
        print("\n" + "=" * 60)
        print("📊 EXTRACTION RESULTS")
        print("=" * 60)
        
        if 'error' in results:
            print(f"❌ {results['error']}")
        else:
            print(f"Run ID: {results['run_id']}")
            print(f"\nExtracted Objects:")
            for obj_name, count in results['objects'].items():
                print(f"  {obj_name}: {count} records")
            print(f"\nTotal: {results.get('total_records', 0)} records")
        
        # Save results
        output_file = Path(__file__).parent / 'nebula_extraction_results.json'
        with open(output_file, 'w') as f:
            json.dump(results, f, indent=2)
        
        print(f"\n💾 Results saved to: {output_file}")
        
    except Exception as e:
        print(f"\n❌ Extraction failed: {str(e)}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0

if __name__ == "__main__":
    exit(asyncio.run(main()))