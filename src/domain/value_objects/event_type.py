"""
EventType value object for the SalesforceLogs domain.

This module defines the EventType enumeration following DDD patterns.
No external dependencies - pure Python domain logic.
"""

from enum import Enum
from typing import Set


class EventType(Enum):
    """
    Enumeration of Salesforce Event Log types.
    
    Each event type represents a specific category of logged activity
    in Salesforce that can be collected and processed.
    """
    
    # API Events
    API = "API"
    REST_API = "RestApi"
    BULK_API = "BulkApi"
    BULK_API_2 = "BulkApi2"
    ASYNC_REST_API = "AsyncRestApi"
    
    # Authentication & Session Events
    LOGIN = "Login"
    LOGOUT = "Logout"
    LOGIN_AS = "LoginAs"
    
    # Data Events
    REPORT = "Report"
    REPORT_EXPORT = "ReportExport"
    DASHBOARD = "Dashboard"
    LIST_VIEW = "ListView"
    
    # System Events
    APEX_EXECUTION = "ApexExecution"
    APEX_SOAP = "ApexSoap"
    APEX_TRIGGER = "ApexTrigger"
    APEX_REST = "ApexRest"
    
    # Flow & Process Events
    FLOW_EXECUTION = "FlowExecution"
    PROCESS_BUILDER = "ProcessBuilder"
    WORKFLOW = "Workflow"
    
    # UI Events
    URI = "URI"
    LIGHTNING_PAGE_VIEW = "LightningPageView"
    LIGHTNING_INTERACTION = "LightningInteraction"
    LIGHTNING_ERROR = "LightningError"
    
    # Security Events
    TRANSACTION_SECURITY = "TransactionSecurity"
    PLATFORM_ENCRYPTION = "PlatformEncryption"
    
    # Integration Events
    EXTERNAL_CROSS_ORG_CALLOUT = "ExternalCrossOrgCallout"
    EXTERNAL_CUSTOM_APEX_CALLOUT = "ExternalCustomApexCallout"
    EXTERNAL_ODATA_CALLOUT = "ExternalODataCallout"
    
    # Content Events
    CONTENT_DISTRIBUTION = "ContentDistribution"
    CONTENT_DOCUMENT_LINK = "ContentDocumentLink"
    CONTENT_TRANSFER = "ContentTransfer"
    
    # Other Events
    KNOWLEDGE_ARTICLE = "KnowledgeArticle"
    SITES = "Sites"
    TIME_BASED_WORKFLOW = "TimeBasedWorkflow"
    WAVE_DOWNLOAD = "WaveDownload"
    WAVE_INTERACTION = "WaveInteraction"
    WAVE_PERFORMANCE = "WavePerformance"
    
    @classmethod
    def from_string(cls, value: str) -> 'EventType':
        """
        Create EventType from string value.
        
        Args:
            value: String representation of the event type
            
        Returns:
            EventType enum value
            
        Raises:
            ValueError: If the value is not a valid event type
        """
        if not value:
            raise ValueError("Event type cannot be empty")
            
        # Try exact match first
        for event_type in cls:
            if event_type.value == value:
                return event_type
        
        # Try case-insensitive match
        normalized_value = value.upper().replace("_", "")
        for event_type in cls:
            if event_type.value.upper().replace("_", "") == normalized_value:
                return event_type
                
        raise ValueError(f"'{value}' is not a valid event type")
    
    @classmethod
    def get_api_types(cls) -> Set['EventType']:
        """
        Get all API-related event types.
        
        Returns:
            Set of API event types
        """
        return {
            cls.API,
            cls.REST_API,
            cls.BULK_API,
            cls.BULK_API_2,
            cls.ASYNC_REST_API,
            cls.APEX_SOAP,
            cls.APEX_REST
        }
    
    @classmethod
    def get_apex_types(cls) -> Set['EventType']:
        """
        Get all Apex-related event types.
        
        Returns:
            Set of Apex event types
        """
        return {
            cls.APEX_EXECUTION,
            cls.APEX_SOAP,
            cls.APEX_TRIGGER,
            cls.APEX_REST
        }
    
    @classmethod
    def get_security_types(cls) -> Set['EventType']:
        """
        Get all security-related event types.
        
        Returns:
            Set of security event types
        """
        return {
            cls.LOGIN,
            cls.LOGOUT,
            cls.LOGIN_AS,
            cls.TRANSACTION_SECURITY,
            cls.PLATFORM_ENCRYPTION
        }
    
    def is_api_type(self) -> bool:
        """Check if this is an API event type."""
        return self in self.get_api_types()
    
    def is_apex_type(self) -> bool:
        """Check if this is an Apex event type."""
        return self in self.get_apex_types()
    
    def is_security_type(self) -> bool:
        """Check if this is a security event type."""
        return self in self.get_security_types()
    
    def requires_parsing(self) -> bool:
        """
        Check if this event type requires CSV parsing.
        
        Most event logs are delivered as CSV files that need parsing,
        while some may be in other formats.
        
        Returns:
            True if parsing is required
        """
        # All current event types require CSV parsing
        # This method allows for future extensibility
        return True
    
    def supports_batch_processing(self) -> bool:
        """
        Check if this event type supports batch processing.
        
        Some event types may require special handling or
        should not be processed in batches.
        
        Returns:
            True if batch processing is supported
        """
        # Most event types support batch processing
        # Override for specific types if needed
        return True
    
    def get_retention_days(self) -> int:
        """
        Get the default retention period in days for this event type.
        
        Different event types may have different retention requirements
        based on compliance or business needs.
        
        Returns:
            Number of days to retain logs of this type
        """
        # Security events have longer retention
        if self.is_security_type():
            return 365  # 1 year
        
        # API and Apex events have medium retention
        if self.is_api_type() or self.is_apex_type():
            return 90  # 3 months
        
        # Default retention for other events
        return 30  # 1 month
    
    def __str__(self) -> str:
        """String representation of the event type."""
        return self.value
    
    def __repr__(self) -> str:
        """Developer-friendly representation."""
        return f"EventType.{self.name}"