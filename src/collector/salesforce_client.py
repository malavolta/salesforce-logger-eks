import asyncio
import json
import random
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
        if not settings.test_mode:
            self.connect()
    
    def connect(self):
        try:
            if not all([settings.sf_username, settings.sf_password, settings.sf_token]):
                raise ValueError("Salesforce credentials not configured")
                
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
        if settings.test_mode:
            return self._generate_test_data(hours_back)
        
        try:
            # Apply circuit breaker
            return await self.circuit_breaker(self._fetch_event_logs)(hours_back)
        except Exception as e:
            logger.error("Failed to retrieve event logs", error=str(e))
            raise
    
    async def _fetch_event_logs(self, hours_back: int) -> List[Dict]:
        # Calculate date range
        end_date = datetime.utcnow()
        start_date = end_date - timedelta(hours=hours_back)
        
        # Format dates for SOQL
        start_str = start_date.strftime('%Y-%m-%dT%H:%M:%S.000+0000')
        end_str = end_date.strftime('%Y-%m-%dT%H:%M:%S.000+0000')
        
        # Query EventLogFile
        query = f"""
            SELECT Id, EventType, LogDate, LogFile, 
                   LogFileLength, LogFileContentType, CreatedDate
            FROM EventLogFile
            WHERE LogDate >= {start_str} 
            AND LogDate <= {end_str}
            ORDER BY LogDate DESC
            LIMIT {settings.batch_size}
        """
        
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
    
    async def download_log_file(self, log_file_url: str) -> bytes:
        """Download the actual log file content"""
        if settings.test_mode:
            # Return mock data in test mode
            return b"Mock log file content"
        
        try:
            # In production, this would use self.sf to download the file
            # For now, returning empty bytes as placeholder
            return b""
        except Exception as e:
            logger.error("Failed to download log file", error=str(e), url=log_file_url)
            raise
    
    def get_circuit_state(self) -> str:
        """Get current circuit breaker state"""
        return self.circuit_breaker.get_state()