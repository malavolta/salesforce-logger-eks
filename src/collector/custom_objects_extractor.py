#!/usr/bin/env python3
"""
Custom Objects Data Extractor for Salesforce
Extracts data from all custom objects and loads into PostgreSQL
"""
import asyncio
import json
import uuid
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Any, Optional
import asyncpg
import structlog
import os
from tenacity import retry, stop_after_attempt, wait_exponential

from src.collector.salesforce_client import SalesforceClient
from src.collector.database import DatabaseManager
from src.config.settings import settings

logger = structlog.get_logger()

class CustomObjectsExtractor:
    """Extracts data from Salesforce custom objects"""
    
    def __init__(self):
        self.sf_client = SalesforceClient()
        self.db_manager = DatabaseManager()
        self.processing_run_id = uuid.uuid4()
        self.table_mappings = self._load_table_mappings()
        # Validation patterns
        self._api_name_pattern = re.compile(r'^[a-zA-Z][a-zA-Z0-9_]*__c$')
        self._soql_injection_pattern = re.compile(r'(\bDROP\b|\bDELETE\b|\bINSERT\b|\bUPDATE\b|\bALTER\b|\bCREATE\b|\bEXEC\b|\bUNION\b|\b--\b|\b\/\*|\*\/)', re.IGNORECASE)
        
    def _validate_file_path(self, file_path: Path) -> bool:
        """Validate file path for security"""
        try:
            # Convert to absolute path and resolve any symlinks
            resolved_path = file_path.resolve()
            
            # Check if path is within the project directory
            project_root = Path(__file__).parent.parent.parent.resolve()
            if not str(resolved_path).startswith(str(project_root)):
                logger.error("File path outside project directory", path=str(resolved_path))
                return False
            
            # Check for path traversal attempts in the original path
            if '..' in str(file_path):
                logger.error("Invalid file path", path=str(file_path))
                return False
            
            return True
        except Exception as e:
            logger.error("Error validating file path", path=str(file_path), error=str(e))
            return False
    
    def _load_table_mappings(self) -> Dict[str, Dict]:
        """Load table mappings from the generated JSON file with validation"""
        mappings_file = Path(__file__).parent.parent.parent / 'custom_objects_table_mappings.json'
        
        # Validate file path
        if not self._validate_file_path(mappings_file):
            logger.error("Invalid mappings file path")
            return {}
        
        if not mappings_file.exists():
            logger.warning(f"Table mappings file not found: {mappings_file}")
            return {}
        
        try:
            with open(mappings_file, 'r') as f:
                mappings = json.load(f)
            
            # Validate the loaded data structure
            if not isinstance(mappings, dict):
                logger.error("Invalid mappings file format")
                return {}
            
            return mappings
        except (json.JSONDecodeError, IOError) as e:
            logger.error("Error loading table mappings", error=str(e))
            return {}
    
    def _validate_api_name(self, api_name: str) -> bool:
        """Validate custom object API name"""
        if not api_name or not isinstance(api_name, str):
            return False
        
        # Check format (must end with __c for custom objects)
        if not self._api_name_pattern.match(api_name):
            return False
        
        # Length validation
        if len(api_name) > 40:  # Salesforce limit
            return False
        
        return True
    
    def _validate_soql_fields(self, fields: List[str]) -> List[str]:
        """Validate and sanitize SOQL field names"""
        safe_fields = []
        
        for field in fields:
            if not field or not isinstance(field, str):
                continue
            
            # Basic field name validation
            if not re.match(r'^[a-zA-Z][a-zA-Z0-9_]*(__c|__r)?$', field):
                logger.warning("Invalid field name skipped", field=field)
                continue
            
            # Length check
            if len(field) > 40:
                logger.warning("Field name too long, skipped", field=field)
                continue
            
            safe_fields.append(field)
        
        return safe_fields
    
    def _validate_soql_query(self, query: str) -> str:
        """Validate SOQL query to prevent injection"""
        if not query or not isinstance(query, str):
            raise ValueError("Query must be a non-empty string")
        
        # Check for dangerous patterns
        if self._soql_injection_pattern.search(query):
            raise ValueError("Query contains potentially dangerous patterns")
        
        # Ensure it's a SELECT query
        if not query.strip().upper().startswith('SELECT'):
            raise ValueError("Only SELECT queries are allowed")
        
        # Basic length check
        if len(query) > 10000:  # Reasonable limit
            raise ValueError("Query too long")
        
        return query
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def extract_object_data(self, api_name: str, batch_size: int = 2000) -> List[Dict]:
        """Extract all data from a specific custom object with validation"""
        try:
            # Validate API name
            if not self._validate_api_name(api_name):
                raise ValueError(f"Invalid API name: {api_name}")
            
            # Validate batch size
            if not isinstance(batch_size, int) or batch_size <= 0 or batch_size > 10000:
                raise ValueError(f"Invalid batch size: {batch_size}")
            
            logger.info(f"Extracting data from {api_name}")
            
            # Get object metadata from discovery
            objects_file = Path(__file__).parent.parent.parent / 'custom_objects_complete.json'
            
            # Validate file path
            if not self._validate_file_path(objects_file):
                logger.error("Invalid objects file path")
                return []
            
            if not objects_file.exists():
                logger.error(f"Objects file not found: {objects_file}")
                return []
            
            try:
                with open(objects_file, 'r') as f:
                    discovery_data = json.load(f)
            except (json.JSONDecodeError, IOError) as e:
                logger.error("Error loading objects file", error=str(e))
                return []
            
            obj_info = discovery_data['custom_objects'].get(api_name)
            if not obj_info:
                logger.error(f"Object {api_name} not found in discovery data")
                return []
            
            # Build SOQL query with validated fields
            raw_fields = [field['name'] for field in obj_info['fields']]
            validated_fields = self._validate_soql_fields(raw_fields)
            
            if not validated_fields:
                logger.error(f"No valid fields found for {api_name}")
                return []
            
            fields_str = ', '.join(validated_fields)
            query = f"SELECT {fields_str} FROM {api_name} ORDER BY Id"
            
            # Validate the constructed query
            self._validate_soql_query(query)
            
            logger.info(f"Querying {api_name} with {len(fields)} fields")
            
            # Execute query and get all records
            all_records = []
            result = await asyncio.to_thread(self.sf_client.sf.query_all, query)
            all_records.extend(result.get('records', []))
            
            # Clean up Salesforce metadata from records
            cleaned_records = []
            for record in all_records:
                # Remove attributes field that Salesforce adds
                if 'attributes' in record:
                    del record['attributes']
                cleaned_records.append(record)
            
            logger.info(f"Extracted {len(cleaned_records)} records from {api_name}")
            return cleaned_records
            
        except Exception as e:
            logger.error(f"Error extracting data from {api_name}: {str(e)}")
            raise
    
    def _convert_field_value(self, value: Any, field_type: str) -> Any:
        """Convert Salesforce field value to PostgreSQL compatible format"""
        if value is None:
            return None
        
        if field_type in ['datetime']:
            if isinstance(value, str):
                try:
                    # Parse Salesforce datetime format
                    if value.endswith('Z'):
                        value = value[:-1] + '+00:00'
                    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)
                except ValueError:
                    return None
        
        elif field_type == 'date':
            if isinstance(value, str):
                try:
                    return datetime.fromisoformat(value).date()
                except ValueError:
                    return None
        
        elif field_type == 'boolean':
            return bool(value) if value is not None else None
        
        elif field_type in ['int', 'long']:
            try:
                return int(value) if value is not None else None
            except (ValueError, TypeError):
                return None
        
        elif field_type in ['double', 'currency', 'percent', 'number']:
            try:
                return float(value) if value is not None else None
            except (ValueError, TypeError):
                return None
        
        # Default: return as string
        return str(value) if value is not None else None
    
    async def save_to_database(self, api_name: str, records: List[Dict]) -> int:
        """Save extracted records to PostgreSQL"""
        if not records:
            return 0
        
        table_mapping = self.table_mappings.get(api_name)
        if not table_mapping:
            logger.error(f"No table mapping found for {api_name}")
            return 0
        
        table_name = table_mapping['full_name']
        
        try:
            # Get field information for proper type conversion
            objects_file = Path(__file__).parent.parent.parent / 'custom_objects_complete.json'
            with open(objects_file, 'r') as f:
                discovery_data = json.load(f)
            
            obj_info = discovery_data['custom_objects'][api_name]
            field_types = {field['name']: field['type'] for field in obj_info['fields']}
            
            # Connect to database
            await self.db_manager.connect()
            
            conn = self.db_manager.pool
            
            # Prepare data for insertion
            insert_count = 0
            
            async with conn.acquire() as db_conn:
                # Get table schema to determine available columns
                table_cols_query = """
                SELECT column_name, data_type 
                FROM information_schema.columns 
                WHERE table_schema = 'custom_objects' 
                AND table_name = $1
                ORDER BY ordinal_position
                """
                
                schema_table = table_mapping['table_name']
                columns_result = await db_conn.fetch(table_cols_query, schema_table)
                available_columns = {col['column_name'] for col in columns_result}
                
                # Filter fields to only include those that exist in the database
                db_fields = []
                for field_name in records[0].keys():
                    db_field_name = field_name.lower()
                    if db_field_name in available_columns:
                        db_fields.append((field_name, db_field_name))
                
                # Add metadata fields
                db_fields.extend([
                    ('sf_processing_run_id', 'sf_processing_run_id'),
                    ('sf_extracted_at', 'sf_extracted_at')
                ])
                
                if not db_fields:
                    logger.error(f"No matching fields found for {api_name}")
                    return 0
                
                # Build INSERT statement
                field_names = [db_field for _, db_field in db_fields]
                placeholders = [f'${i+1}' for i in range(len(field_names))]
                
                insert_sql = f"""
                INSERT INTO {table_name} ({', '.join(field_names)})
                VALUES ({', '.join(placeholders)})
                ON CONFLICT (id, sf_processing_run_id) DO UPDATE SET
                    sf_last_modified = NOW()
                """
                
                # Insert records in batches
                batch_size = 1000
                for i in range(0, len(records), batch_size):
                    batch = records[i:i + batch_size]
                    
                    # Prepare batch data
                    batch_data = []
                    for record in batch:
                        row_data = []
                        for sf_field, db_field in db_fields[:-2]:  # Exclude metadata fields
                            raw_value = record.get(sf_field)
                            field_type = field_types.get(sf_field, 'string')
                            converted_value = self._convert_field_value(raw_value, field_type)
                            row_data.append(converted_value)
                        
                        # Add metadata
                        row_data.append(self.processing_run_id)  # sf_processing_run_id
                        row_data.append(datetime.now(timezone.utc))  # sf_extracted_at
                        
                        batch_data.append(row_data)
                    
                    # Execute batch insert
                    await db_conn.executemany(insert_sql, batch_data)
                    insert_count += len(batch)
                    
                    logger.info(f"Inserted batch of {len(batch)} records into {table_name}")
            
            logger.info(f"Successfully inserted {insert_count} records into {table_name}")
            return insert_count
            
        except Exception as e:
            logger.error(f"Error saving {api_name} data to database: {str(e)}")
            raise
    
    async def extract_all_objects(self, objects_list: Optional[List[str]] = None) -> Dict[str, int]:
        """Extract data from all custom objects (or specified list)"""
        
        logger.info(f"Starting custom objects extraction (Run ID: {self.processing_run_id})")
        
        if not self.table_mappings:
            logger.error("No table mappings available")
            return {}
        
        # Determine which objects to process
        if objects_list:
            objects_to_process = {
                obj: mapping for obj, mapping in self.table_mappings.items() 
                if obj in objects_list
            }
        else:
            objects_to_process = self.table_mappings
        
        logger.info(f"Processing {len(objects_to_process)} custom objects")
        
        results = {}
        total_records = 0
        
        for api_name, mapping in objects_to_process.items():
            try:
                logger.info(f"Processing {api_name} -> {mapping['table_name']}")
                
                # Extract data from Salesforce
                records = await self.extract_object_data(api_name)
                
                if records:
                    # Save to database
                    saved_count = await self.save_to_database(api_name, records)
                    results[api_name] = saved_count
                    total_records += saved_count
                else:
                    logger.warning(f"No records found for {api_name}")
                    results[api_name] = 0
                    
            except Exception as e:
                logger.error(f"Failed to process {api_name}: {str(e)}")
                results[api_name] = -1  # Indicate failure
                
        logger.info(f"Custom objects extraction completed. Total records: {total_records}")
        return results
    
    async def get_extraction_summary(self) -> Dict:
        """Get summary of extraction results"""
        try:
            await self.db_manager.connect()
            
            async with self.db_manager.pool.acquire() as conn:
                # Query all custom object tables for record counts
                tables_query = """
                SELECT table_name 
                FROM information_schema.tables 
                WHERE table_schema = 'custom_objects'
                AND table_type = 'BASE TABLE'
                """
                
                tables = await conn.fetch(tables_query)
                
                summary = {
                    'processing_run_id': str(self.processing_run_id),
                    'timestamp': datetime.now(timezone.utc).isoformat(),
                    'tables': {}
                }
                
                for table_row in tables:
                    table_name = table_row['table_name']
                    
                    # Get record count for this run
                    count_query = f"""
                    SELECT COUNT(*) as count
                    FROM custom_objects.{table_name}
                    WHERE sf_processing_run_id = $1
                    """
                    
                    count_result = await conn.fetchval(count_query, self.processing_run_id)
                    
                    # Get total record count
                    total_query = f"SELECT COUNT(*) FROM custom_objects.{table_name}"
                    total_count = await conn.fetchval(total_query)
                    
                    summary['tables'][table_name] = {
                        'records_this_run': count_result,
                        'total_records': total_count
                    }
                
                return summary
                
        except Exception as e:
            logger.error(f"Error getting extraction summary: {str(e)}")
            return {'error': str(e)}
    
    async def cleanup(self):
        """Clean up resources"""
        if self.db_manager.pool:
            await self.db_manager.close()

# Standalone execution script
async def main():
    """Main execution function"""
    print("=" * 60)
    print("📊 CUSTOM OBJECTS DATA EXTRACTION")
    print("=" * 60)
    
    extractor = CustomObjectsExtractor()
    
    try:
        # Run extraction
        results = await extractor.extract_all_objects()
        
        # Print results
        print(f"\n📊 EXTRACTION RESULTS:")
        print(f"Run ID: {extractor.processing_run_id}")
        
        successful = 0
        failed = 0
        total_records = 0
        
        for api_name, count in results.items():
            status = "✅" if count >= 0 else "❌"
            if count >= 0:
                successful += 1
                total_records += count
                print(f"  {status} {api_name}: {count} records")
            else:
                failed += 1
                print(f"  {status} {api_name}: FAILED")
        
        print(f"\nSummary:")
        print(f"  Successful: {successful}")
        print(f"  Failed: {failed}")
        print(f"  Total records extracted: {total_records}")
        
        # Get database summary
        summary = await extractor.get_extraction_summary()
        
        if 'error' not in summary:
            print(f"\n📊 DATABASE SUMMARY:")
            for table_name, stats in summary['tables'].items():
                print(f"  {table_name}: {stats['records_this_run']} new, {stats['total_records']} total")
        
    except Exception as e:
        logger.error(f"Extraction failed: {str(e)}")
        import traceback
        traceback.print_exc()
    
    finally:
        await extractor.cleanup()

if __name__ == "__main__":
    asyncio.run(main())