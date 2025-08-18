"""
Salesforce API adapter implementation.

This module provides the concrete implementation of ISalesforcePort with
production-ready features including circuit breaker, retry logic, and rate limiting.
"""

import logging
import asyncio
import gzip
from io import BytesIO
from datetime import datetime, timedelta
from typing import List, Dict, Any, Optional, BinaryIO
from urllib.parse import urljoin

import aiohttp
from aiohttp import ClientSession, ClientTimeout

from src.application.interfaces.salesforce_port import (
    ISalesforcePort,
    SalesforceEventLogInfo,
    SalesforceCredentials,
    SalesforceSession
)
from src.infrastructure.external.circuit_breaker import CircuitBreaker
from src.infrastructure.external.retry_policy import RetryPolicy, exponential_backoff
from .auth_manager import SalesforceAuthManager
from .rate_limiter import SalesforceRateLimiter

logger = logging.getLogger(__name__)


class SalesforceApiAdapter(ISalesforcePort):
    """
    Salesforce API adapter with production-ready features.
    
    Implements resilient communication with Salesforce API including:
    - OAuth 2.0 authentication
    - Circuit breaker for fault tolerance
    - Retry logic with exponential backoff
    - Rate limiting
    - Connection pooling
    """
    
    def __init__(
        self,
        auth_manager: Optional[SalesforceAuthManager] = None,
        rate_limiter: Optional[SalesforceRateLimiter] = None,
        circuit_breaker: Optional[CircuitBreaker] = None,
        retry_policy: Optional[RetryPolicy] = None,
        timeout: int = 30,
        max_connections: int = 100
    ):
        """
        Initialize the Salesforce adapter.
        
        Args:
            auth_manager: Authentication manager
            rate_limiter: Rate limiter for API calls
            circuit_breaker: Circuit breaker for fault tolerance
            retry_policy: Retry policy for failed requests
            timeout: Request timeout in seconds
            max_connections: Maximum number of concurrent connections
        """
        self._auth_manager = auth_manager or SalesforceAuthManager()
        self._rate_limiter = rate_limiter or SalesforceRateLimiter()
        self._circuit_breaker = circuit_breaker or CircuitBreaker(
            failure_threshold=5,
            recovery_timeout=60,
            expected_exception=aiohttp.ClientError
        )
        self._retry_policy = retry_policy or RetryPolicy(
            max_attempts=3,
            backoff_strategy=exponential_backoff(base=2, max_delay=30)
        )
        
        self._timeout = ClientTimeout(total=timeout)
        self._connector = aiohttp.TCPConnector(
            limit=max_connections,
            limit_per_host=30,
            ttl_dns_cache=300
        )
        self._session: Optional[ClientSession] = None
    
    async def __aenter__(self):
        """Async context manager entry."""
        await self._ensure_session()
        return self
    
    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.close()
    
    async def _ensure_session(self):
        """Ensure HTTP session is initialized."""
        if self._session is None or self._session.closed:
            self._session = ClientSession(
                connector=self._connector,
                timeout=self._timeout,
                headers={
                    'User-Agent': 'SalesforceLogs-Kubernetes/1.0',
                    'Accept': 'application/json'
                }
            )
    
    async def close(self):
        """Close the HTTP session and cleanup resources."""
        if self._session and not self._session.closed:
            await self._session.close()
        await self._connector.close()
    
    async def authenticate(self, credentials: SalesforceCredentials) -> SalesforceSession:
        """Authenticate with Salesforce and establish a session."""
        await self._ensure_session()
        
        async def _auth_request():
            return await self._auth_manager.authenticate(
                credentials,
                self._session
            )
        
        # Apply circuit breaker and retry policy
        session = await self._circuit_breaker.call(
            self._retry_policy.execute(_auth_request)
        )
        
        logger.info(f"Successfully authenticated with Salesforce org: {session.organization_id}")
        return session
    
    async def list_event_logs(
        self,
        session: SalesforceSession,
        event_types: Optional[List[str]] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: Optional[int] = None
    ) -> List[SalesforceEventLogInfo]:
        """List available event logs from Salesforce."""
        await self._ensure_session()
        await self._rate_limiter.acquire()
        
        # Build SOQL query
        query_parts = ["SELECT Id, EventType, LogDate, LogFile, LogFileLength, CreatedDate, Interval, Sequence, ElapsedTime FROM EventLogFile"]
        conditions = []
        
        if event_types:
            event_types_str = "', '".join(event_types)
            conditions.append(f"EventType IN ('{event_types_str}')")
        
        if date_from:
            conditions.append(f"LogDate >= {date_from.isoformat()}Z")
        
        if date_to:
            conditions.append(f"LogDate <= {date_to.isoformat()}Z")
        
        if conditions:
            query_parts.append("WHERE " + " AND ".join(conditions))
        
        query_parts.append("ORDER BY LogDate DESC")
        
        if limit:
            query_parts.append(f"LIMIT {limit}")
        
        query = " ".join(query_parts)
        
        async def _query_request():
            url = urljoin(session.instance_url, f"/services/data/v58.0/query")
            headers = {
                'Authorization': f'Bearer {session.session_id}',
                'Content-Type': 'application/json'
            }
            
            async with self._session.get(
                url,
                headers=headers,
                params={'q': query}
            ) as response:
                response.raise_for_status()
                data = await response.json()
                
                logs = []
                for record in data.get('records', []):
                    logs.append(SalesforceEventLogInfo(
                        id=record['Id'],
                        event_type=record['EventType'],
                        log_date=datetime.fromisoformat(record['LogDate'].replace('Z', '+00:00')),
                        log_file=record['LogFile'],
                        log_file_length=record['LogFileLength'],
                        created_date=datetime.fromisoformat(record['CreatedDate'].replace('Z', '+00:00')),
                        interval=record['Interval'],
                        sequence=record.get('Sequence'),
                        elapsed_time=record.get('ElapsedTime')
                    ))
                
                return logs
        
        return await self._circuit_breaker.call(
            self._retry_policy.execute(_query_request)
        )
    
    async def download_event_log(
        self,
        session: SalesforceSession,
        log_info: SalesforceEventLogInfo
    ) -> BinaryIO:
        """Download an event log file from Salesforce."""
        await self._ensure_session()
        await self._rate_limiter.acquire()
        
        async def _download_request():
            # The LogFile field contains the relative URL to download the file
            url = urljoin(session.instance_url, log_info.log_file)
            headers = {
                'Authorization': f'Bearer {session.session_id}',
                'Accept-Encoding': 'gzip'
            }
            
            async with self._session.get(url, headers=headers) as response:
                response.raise_for_status()
                
                # Read the content
                content = await response.read()
                
                # Check if content is gzipped
                if response.headers.get('Content-Encoding') == 'gzip':
                    content = gzip.decompress(content)
                
                # Return as BytesIO for compatibility
                return BytesIO(content)
        
        return await self._circuit_breaker.call(
            self._retry_policy.execute(_download_request)
        )
    
    async def get_organization_info(
        self,
        session: SalesforceSession
    ) -> Dict[str, Any]:
        """Get organization information from Salesforce."""
        await self._ensure_session()
        await self._rate_limiter.acquire()
        
        async def _org_info_request():
            url = urljoin(session.instance_url, f"/services/data/v58.0/sobjects/Organization/{session.organization_id}")
            headers = {
                'Authorization': f'Bearer {session.session_id}'
            }
            
            async with self._session.get(url, headers=headers) as response:
                response.raise_for_status()
                return await response.json()
        
        return await self._circuit_breaker.call(
            self._retry_policy.execute(_org_info_request)
        )
    
    async def get_api_limits(
        self,
        session: SalesforceSession
    ) -> Dict[str, Any]:
        """Get current API usage and limits."""
        await self._ensure_session()
        await self._rate_limiter.acquire()
        
        async def _limits_request():
            url = urljoin(session.instance_url, "/services/data/v58.0/limits")
            headers = {
                'Authorization': f'Bearer {session.session_id}'
            }
            
            async with self._session.get(url, headers=headers) as response:
                response.raise_for_status()
                return await response.json()
        
        return await self._circuit_breaker.call(
            self._retry_policy.execute(_limits_request)
        )
    
    async def refresh_session(
        self,
        session: SalesforceSession,
        credentials: Optional[SalesforceCredentials] = None
    ) -> SalesforceSession:
        """Refresh an existing session or create a new one."""
        await self._ensure_session()
        
        # Check if session is still valid
        if await self.validate_session(session):
            return session
        
        # If we have refresh token support (OAuth 2.0), use it
        if hasattr(session, 'refresh_token') and session.refresh_token:
            async def _refresh_request():
                return await self._auth_manager.refresh_token(
                    session,
                    self._session
                )
            
            try:
                return await self._circuit_breaker.call(
                    self._retry_policy.execute(_refresh_request)
                )
            except Exception as e:
                logger.warning(f"Failed to refresh session: {e}")
                # Fall through to re-authenticate
        
        # Re-authenticate if refresh fails or not available
        if credentials:
            return await self.authenticate(credentials)
        else:
            raise ValueError("Session expired and no credentials provided for re-authentication")
    
    async def validate_session(self, session: SalesforceSession) -> bool:
        """Check if a session is still valid."""
        # Check expiration time
        if session.expires_at and datetime.utcnow() >= session.expires_at:
            return False
        
        await self._ensure_session()
        
        try:
            # Make a simple API call to validate the session
            url = urljoin(session.instance_url, "/services/data/v58.0/")
            headers = {
                'Authorization': f'Bearer {session.session_id}'
            }
            
            async with self._session.get(url, headers=headers) as response:
                return response.status == 200
        except Exception as e:
            logger.debug(f"Session validation failed: {e}")
            return False
    
    async def get_event_log_fields(
        self,
        session: SalesforceSession,
        event_type: str
    ) -> List[Dict[str, Any]]:
        """Get field definitions for a specific event log type."""
        await self._ensure_session()
        await self._rate_limiter.acquire()
        
        async def _fields_request():
            url = urljoin(
                session.instance_url,
                f"/services/data/v58.0/sobjects/EventLogFile/describe"
            )
            headers = {
                'Authorization': f'Bearer {session.session_id}'
            }
            
            async with self._session.get(url, headers=headers) as response:
                response.raise_for_status()
                data = await response.json()
                
                # Filter fields relevant to the event type
                fields = []
                for field in data.get('fields', []):
                    if field.get('name', '').startswith(event_type):
                        fields.append({
                            'name': field['name'],
                            'type': field['type'],
                            'label': field['label'],
                            'length': field.get('length'),
                            'scale': field.get('scale'),
                            'precision': field.get('precision')
                        })
                
                return fields
        
        return await self._circuit_breaker.call(
            self._retry_policy.execute(_fields_request)
        )
    
    async def execute_soql_query(
        self,
        session: SalesforceSession,
        query: str,
        batch_size: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """Execute a SOQL query against Salesforce."""
        await self._ensure_session()
        await self._rate_limiter.acquire()
        
        async def _soql_request():
            url = urljoin(session.instance_url, "/services/data/v58.0/query")
            headers = {
                'Authorization': f'Bearer {session.session_id}',
                'Sforce-Query-Options': f'batchSize={batch_size or 2000}'
            }
            
            all_records = []
            next_url = None
            
            while True:
                if next_url:
                    query_url = urljoin(session.instance_url, next_url)
                    params = {}
                else:
                    query_url = url
                    params = {'q': query}
                
                async with self._session.get(
                    query_url,
                    headers=headers,
                    params=params
                ) as response:
                    response.raise_for_status()
                    data = await response.json()
                    
                    all_records.extend(data.get('records', []))
                    
                    # Check for more records
                    if data.get('done', True):
                        break
                    
                    next_url = data.get('nextRecordsUrl')
                    
                    # Rate limit between batches
                    await self._rate_limiter.acquire()
            
            return all_records
        
        return await self._circuit_breaker.call(
            self._retry_policy.execute(_soql_request)
        )