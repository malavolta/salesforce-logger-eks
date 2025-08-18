"""
Salesforce Port Interface for the Application Layer.

This module defines the port interface for interacting with Salesforce services.
It's an abstraction that allows the application layer to remain independent of
the specific implementation details of Salesforce API integration.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import List, Dict, Any, Optional, BinaryIO
from dataclasses import dataclass


@dataclass
class SalesforceEventLogInfo:
    """Information about a Salesforce Event Log file."""
    id: str
    event_type: str
    log_date: datetime
    log_file: str
    log_file_length: int
    created_date: datetime
    interval: str
    sequence: Optional[int] = None
    elapsed_time: Optional[int] = None


@dataclass
class SalesforceCredentials:
    """Credentials for Salesforce authentication."""
    username: str
    password: str
    security_token: str
    domain: str
    client_id: Optional[str] = None
    client_secret: Optional[str] = None


@dataclass
class SalesforceSession:
    """Active Salesforce session information."""
    session_id: str
    instance_url: str
    organization_id: str
    user_id: str
    expires_at: datetime


class ISalesforcePort(ABC):
    """
    Port interface for Salesforce operations.
    
    This interface abstracts all Salesforce-specific operations,
    allowing the application layer to work with Salesforce data
    without depending on specific API implementations.
    """
    
    @abstractmethod
    async def authenticate(self, credentials: SalesforceCredentials) -> SalesforceSession:
        """
        Authenticate with Salesforce and establish a session.
        
        Args:
            credentials: Salesforce authentication credentials
            
        Returns:
            Active session information
            
        Raises:
            AuthenticationError: If authentication fails
            ConnectionError: If unable to connect to Salesforce
        """
        pass
    
    @abstractmethod
    async def list_event_logs(
        self,
        session: SalesforceSession,
        event_types: Optional[List[str]] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        limit: Optional[int] = None
    ) -> List[SalesforceEventLogInfo]:
        """
        List available event logs from Salesforce.
        
        Args:
            session: Active Salesforce session
            event_types: Filter by specific event types
            date_from: Filter logs from this date
            date_to: Filter logs until this date
            limit: Maximum number of logs to return
            
        Returns:
            List of event log information
            
        Raises:
            SessionExpiredError: If the session has expired
            APIError: If the API request fails
        """
        pass
    
    @abstractmethod
    async def download_event_log(
        self,
        session: SalesforceSession,
        log_info: SalesforceEventLogInfo
    ) -> BinaryIO:
        """
        Download an event log file from Salesforce.
        
        Args:
            session: Active Salesforce session
            log_info: Information about the log to download
            
        Returns:
            Binary stream of the log file content
            
        Raises:
            SessionExpiredError: If the session has expired
            NotFoundError: If the log file is not found
            APIError: If the download fails
        """
        pass
    
    @abstractmethod
    async def get_organization_info(
        self,
        session: SalesforceSession
    ) -> Dict[str, Any]:
        """
        Get organization information from Salesforce.
        
        Args:
            session: Active Salesforce session
            
        Returns:
            Dictionary containing organization details
            
        Raises:
            SessionExpiredError: If the session has expired
            APIError: If the request fails
        """
        pass
    
    @abstractmethod
    async def get_api_limits(
        self,
        session: SalesforceSession
    ) -> Dict[str, Any]:
        """
        Get current API usage and limits.
        
        Args:
            session: Active Salesforce session
            
        Returns:
            Dictionary containing API limits and current usage
            
        Raises:
            SessionExpiredError: If the session has expired
            APIError: If the request fails
        """
        pass
    
    @abstractmethod
    async def refresh_session(
        self,
        session: SalesforceSession,
        credentials: Optional[SalesforceCredentials] = None
    ) -> SalesforceSession:
        """
        Refresh an existing session or create a new one.
        
        Args:
            session: Current session to refresh
            credentials: Optional credentials for re-authentication
            
        Returns:
            Refreshed or new session
            
        Raises:
            AuthenticationError: If refresh fails
            ConnectionError: If unable to connect
        """
        pass
    
    @abstractmethod
    async def validate_session(self, session: SalesforceSession) -> bool:
        """
        Check if a session is still valid.
        
        Args:
            session: Session to validate
            
        Returns:
            True if session is valid, False otherwise
        """
        pass
    
    @abstractmethod
    async def get_event_log_fields(
        self,
        session: SalesforceSession,
        event_type: str
    ) -> List[Dict[str, Any]]:
        """
        Get field definitions for a specific event log type.
        
        Args:
            session: Active Salesforce session
            event_type: The event type to get fields for
            
        Returns:
            List of field definitions
            
        Raises:
            SessionExpiredError: If the session has expired
            NotFoundError: If the event type is not found
            APIError: If the request fails
        """
        pass
    
    @abstractmethod
    async def execute_soql_query(
        self,
        session: SalesforceSession,
        query: str,
        batch_size: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        Execute a SOQL query against Salesforce.
        
        Args:
            session: Active Salesforce session
            query: SOQL query string
            batch_size: Optional batch size for results
            
        Returns:
            List of query results
            
        Raises:
            SessionExpiredError: If the session has expired
            InvalidQueryError: If the SOQL query is invalid
            APIError: If the query execution fails
        """
        pass