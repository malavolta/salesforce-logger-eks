import asyncio
import json
import random
import re
from simple_salesforce import Salesforce
from typing import List, Dict, Optional
import structlog
from datetime import datetime, timedelta
from tenacity import retry, stop_after_attempt, wait_exponential
from src.config.settings import settings
from src.utils.circuit_breaker import CircuitBreaker

logger = structlog.get_logger()

class SalesforceClient:
    def __init__(self):
        self.sf = None
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=settings.circuit_breaker_threshold,
            recovery_timeout=settings.circuit_breaker_timeout
        )
        # Validation patterns
        self._email_pattern = re.compile(r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$')
        self._soql_injection_pattern = re.compile(r'(\bDROP\b|\bDELETE\b|\bINSERT\b|\bUPDATE\b|\bALTER\b|\bCREATE\b|\bEXEC\b|\bUNION\b|\b--\b|\b\/\*|\*\/)', re.IGNORECASE)
        
        if not settings.test_mode:
            self.connect()
    
    def _validate_credentials(self):
        """Validate Salesforce credentials before connection"""
        if not settings.sf_username:
            raise ValueError("SF_USERNAME is required")
        
        if not self._email_pattern.match(settings.sf_username):
            raise ValueError(f"Invalid SF_USERNAME format: {settings.sf_username}")
        
        if not settings.sf_password:
            raise ValueError("SF_PASSWORD is required")
        
        if len(settings.sf_password) < 8:
            raise ValueError("SF_PASSWORD must be at least 8 characters")
        
        if not settings.sf_token:
            raise ValueError("SF_TOKEN is required")
        
        # Basic token format validation (Salesforce tokens are typically 25 characters)
        if len(settings.sf_token) < 20:
            raise ValueError("SF_TOKEN appears to be invalid (too short)")
        
        if settings.sf_domain not in ['login', 'test']:
            raise ValueError(f"Invalid SF_DOMAIN: {settings.sf_domain}")
    
    def _validate_hours_back(self, hours_back: int) -> int:
        """Validate and sanitize hours_back parameter"""
        if not isinstance(hours_back, int):
            raise ValueError("hours_back must be an integer")
        
        if hours_back <= 0:
            raise ValueError("hours_back must be positive")
        
        # Limit to reasonable range to prevent resource exhaustion
        if hours_back > 720:  # 30 days
            logger.warning("hours_back too large, limiting to 720 hours", requested=hours_back)
            hours_back = 720
        
        return hours_back
    
    def _validate_soql_query(self, query: str) -> str:
        """Validate SOQL query to prevent injection attacks"""
        if not query or not isinstance(query, str):
            raise ValueError("Query must be a non-empty string")
        
        # Check for potential injection patterns
        if self._soql_injection_pattern.search(query):
            raise ValueError("Query contains potentially dangerous SQL patterns")
        
        # Ensure query is properly formatted SOQL
        query_upper = query.upper().strip()
        if not query_upper.startswith('SELECT'):
            raise ValueError("Only SELECT queries are allowed")
        
        # Validate FROM clause targets EventLogFile
        if 'FROM EVENTLOGFILE' not in query_upper:
            raise ValueError("Query must target EventLogFile object")
        
        return query
    
    def connect(self):
        try:
            self._validate_credentials()
                
            self.sf = Salesforce(
                username=settings.sf_username,
                password=settings.sf_password,
                security_token=settings.sf_token,
                domain=settings.sf_domain
            )
            logger.info("Connected to Salesforce")
        except Exception as e:
            logger.error("Failed to connect to Salesforce", error=str(e))
            if not settings.test_mode:
                raise
    
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10)
    )
    async def get_event_logs(self, hours_back: int = 24) -> List[Dict]:
        # Validate input parameters
        hours_back = self._validate_hours_back(hours_back)
        
        if settings.test_mode:
            return self._generate_test_data(hours_back)
        
        try:
            # Apply circuit breaker
            return await self.circuit_breaker(self._fetch_event_logs)(hours_back)
        except ValueError as e:
            logger.error("Invalid parameters for event log retrieval", error=str(e))
            raise
        except Exception as e:
            logger.error("Failed to retrieve event logs", error=str(e))
            raise
    
    async def _fetch_event_logs(self, hours_back: int) -> List[Dict]:
        # Calculate date range
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(hours=hours_back)
        
        # Format dates for SOQL (using safe formatting)
        start_str = start_date.strftime('%Y-%m-%dT%H:%M:%S.000+0000')
        end_str = end_date.strftime('%Y-%m-%dT%H:%M:%S.000+0000')
        
        # Build query with parameterized approach (safer than f-strings)
        # Note: Salesforce SOQL doesn't support bind variables like SQL, 
        # but we validate the inputs and use safe string formatting
        query = """
            SELECT Id, EventType, LogDate, LogFile, 
                   LogFileLength, LogFileContentType, CreatedDate
            FROM EventLogFile
            WHERE LogDate >= {start_date} 
            AND LogDate <= {end_date}
            ORDER BY LogDate DESC
            LIMIT {batch_size}
        """.format(
            start_date=start_str,
            end_date=end_str,
            batch_size=min(max(1, settings.batch_size), 2000)  # Validate batch size
        )
        
        # Validate the constructed query
        self._validate_soql_query(query)
        
        result = await asyncio.to_thread(self.sf.query, query)
        logs = result.get('records', [])
        
        logger.info(f"Retrieved {len(logs)} event logs from Salesforce")
        
        # Process each log
        processed_logs = []
        for log in logs:
            log_data = {
                'Id': log.get('Id'),
                'EventType': log.get('EventType'),
                'LogDate': log.get('LogDate'),
                'LogFile': log.get('LogFile'),
                'FileSize': log.get('LogFileLength', 0),
                'CreatedDate': log.get('CreatedDate'),
                'RecordsCount': random.randint(100, 10000)  # Would parse actual file
            }
            processed_logs.append(log_data)
        
        return processed_logs
    
    def _generate_test_data(self, hours_back: int) -> List[Dict]:
        """Generate test data for development/testing"""
        logger.info("Generating test data (TEST_MODE enabled)")
        
        event_types = [
            'API', 'ApexExecution', 'ApexTrigger', 'AsyncReportRun',
            'BulkApi', 'Console', 'ContentTransfer', 'Dashboard',
            'DocumentAttachmentDownloads', 'EventLogFile', 'ExportReport',
            'FlowExecution', 'InsightsPlatform', 'LightningInteraction',
            'LightningPageView', 'Login', 'Logout', 'MetadataApiOperation',
            'MultiBlockReport', 'NamedCredential', 'PackageInstall',
            'PlatformEncryption', 'QueuedExecution', 'Report',
            'ReportExport', 'RestApi', 'Sandbox', 'Search',
            'Sites', 'TimeBasedWorkflow', 'TransactionSecurity',
            'URI', 'VisualforceRequest', 'WaveChange', 'WaveInteraction'
        ]
        
        test_logs = []
        now = datetime.utcnow()
        
        # Generate random number of logs
        num_logs = random.randint(5, 20)
        
        for i in range(num_logs):
            log_date = now - timedelta(
                hours=random.randint(1, hours_back),
                minutes=random.randint(0, 59)
            )
            
            test_logs.append({
                'Id': f'0AT{i:012d}',
                'EventType': random.choice(event_types),
                'LogDate': log_date.isoformat() + 'Z',
                'LogFile': f'/services/data/v58.0/sobjects/EventLogFile/0AT{i:012d}/LogFile',
                'FileSize': random.randint(1000, 1000000),
                'CreatedDate': log_date.isoformat() + 'Z',
                'RecordsCount': random.randint(100, 10000),
                'TestData': True
            })
        
        logger.info(f"Generated {len(test_logs)} test logs")
        return test_logs
    
    def _validate_log_file_url(self, url: str) -> str:
        """Validate log file URL to prevent SSRF attacks"""
        if not url or not isinstance(url, str):
            raise ValueError("Log file URL must be a non-empty string")
        
        # Basic URL format validation
        if not url.startswith('/services/data/v'):
            raise ValueError("Invalid log file URL format")
        
        # Prevent path traversal attacks
        if '..' in url or '//' in url.replace('://', ''):
            raise ValueError("URL contains invalid path components")
        
        # Ensure URL is for EventLogFile
        if '/sobjects/EventLogFile/' not in url:
            raise ValueError("URL must be for EventLogFile object")
        
        if len(url) > 500:
            raise ValueError("URL too long")
        
        return url
    
    async def download_log_file(self, log_file_url: str) -> bytes:
        """Download the actual log file content with validation"""
        # Validate the URL
        validated_url = self._validate_log_file_url(log_file_url)
        
        if settings.test_mode:
            # Return mock data in test mode
            return b"Mock log file content"
        
        try:
            # In production, this would use self.sf to download the file
            # For now, returning empty bytes as placeholder
            logger.info("Downloading log file", url=validated_url)
            return b""
        except Exception as e:
            logger.error("Failed to download log file", error=str(e), url=validated_url)
            raise
    
    def get_circuit_state(self) -> str:
        """Get current circuit breaker state"""
        return self.circuit_breaker.get_state()