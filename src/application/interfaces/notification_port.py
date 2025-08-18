"""
Notification Port Interface for the Application Layer.

This module defines the port interface for sending notifications and alerts.
It abstracts the notification system implementation from the application layer.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from enum import Enum


class NotificationPriority(Enum):
    """Priority levels for notifications."""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationChannel(Enum):
    """Available notification channels."""
    EMAIL = "email"
    SLACK = "slack"
    WEBHOOK = "webhook"
    SMS = "sms"
    PAGERDUTY = "pagerduty"


@dataclass
class NotificationRecipient:
    """Recipient of a notification."""
    id: str
    name: str
    channel: NotificationChannel
    address: str  # email, phone, webhook URL, etc.
    metadata: Optional[Dict[str, Any]] = None


@dataclass
class NotificationTemplate:
    """Template for formatting notifications."""
    id: str
    name: str
    subject_template: str
    body_template: str
    channel: NotificationChannel
    variables: Optional[List[str]] = None


@dataclass
class NotificationMessage:
    """A notification message to be sent."""
    id: str
    priority: NotificationPriority
    subject: str
    body: str
    recipients: List[NotificationRecipient]
    channels: List[NotificationChannel]
    metadata: Optional[Dict[str, Any]] = None
    scheduled_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None


@dataclass
class NotificationResult:
    """Result of sending a notification."""
    notification_id: str
    success: bool
    sent_at: datetime
    channel: NotificationChannel
    recipient: NotificationRecipient
    error_message: Optional[str] = None
    delivery_id: Optional[str] = None


class INotificationPort(ABC):
    """
    Port interface for notification operations.
    
    This interface abstracts notification and alerting operations,
    allowing the application layer to send notifications without
    depending on specific notification system implementations.
    """
    
    @abstractmethod
    async def send_notification(
        self,
        message: NotificationMessage
    ) -> List[NotificationResult]:
        """
        Send a notification message.
        
        Args:
            message: The notification message to send
            
        Returns:
            List of results for each recipient/channel combination
            
        Raises:
            NotificationError: If sending fails completely
            InvalidRecipientError: If any recipient is invalid
        """
        pass
    
    @abstractmethod
    async def send_alert(
        self,
        title: str,
        message: str,
        priority: NotificationPriority,
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[NotificationResult]:
        """
        Send an alert to configured alert channels.
        
        Args:
            title: Alert title
            message: Alert message body
            priority: Alert priority level
            metadata: Optional additional data
            
        Returns:
            List of notification results
            
        Raises:
            NotificationError: If sending fails
        """
        pass
    
    @abstractmethod
    async def send_templated_notification(
        self,
        template_id: str,
        recipients: List[NotificationRecipient],
        variables: Dict[str, Any],
        priority: NotificationPriority = NotificationPriority.MEDIUM
    ) -> List[NotificationResult]:
        """
        Send a notification using a template.
        
        Args:
            template_id: ID of the template to use
            recipients: List of recipients
            variables: Variables to substitute in the template
            priority: Notification priority
            
        Returns:
            List of notification results
            
        Raises:
            TemplateNotFoundError: If template doesn't exist
            InvalidVariablesError: If required variables are missing
            NotificationError: If sending fails
        """
        pass
    
    @abstractmethod
    def register_template(self, template: NotificationTemplate) -> None:
        """
        Register a notification template.
        
        Args:
            template: The template to register
            
        Raises:
            TemplateAlreadyExistsError: If template ID already exists
            InvalidTemplateError: If template is invalid
        """
        pass
    
    @abstractmethod
    def get_template(self, template_id: str) -> Optional[NotificationTemplate]:
        """
        Get a notification template by ID.
        
        Args:
            template_id: ID of the template
            
        Returns:
            The template if found, None otherwise
        """
        pass
    
    @abstractmethod
    async def schedule_notification(
        self,
        message: NotificationMessage,
        send_at: datetime
    ) -> str:
        """
        Schedule a notification for future delivery.
        
        Args:
            message: The notification message
            send_at: When to send the notification
            
        Returns:
            ID of the scheduled notification
            
        Raises:
            InvalidScheduleError: If send_at is in the past
            NotificationError: If scheduling fails
        """
        pass
    
    @abstractmethod
    async def cancel_scheduled_notification(self, notification_id: str) -> bool:
        """
        Cancel a scheduled notification.
        
        Args:
            notification_id: ID of the scheduled notification
            
        Returns:
            True if cancelled, False if not found or already sent
        """
        pass
    
    @abstractmethod
    async def get_notification_status(
        self,
        notification_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Get the status of a notification.
        
        Args:
            notification_id: ID of the notification
            
        Returns:
            Status information or None if not found
        """
        pass
    
    @abstractmethod
    def add_recipient(self, recipient: NotificationRecipient) -> None:
        """
        Add a recipient to the notification system.
        
        Args:
            recipient: The recipient to add
            
        Raises:
            RecipientAlreadyExistsError: If recipient ID already exists
            InvalidRecipientError: If recipient data is invalid
        """
        pass
    
    @abstractmethod
    def remove_recipient(self, recipient_id: str) -> bool:
        """
        Remove a recipient from the notification system.
        
        Args:
            recipient_id: ID of the recipient to remove
            
        Returns:
            True if removed, False if not found
        """
        pass
    
    @abstractmethod
    def get_recipients(
        self,
        channel: Optional[NotificationChannel] = None
    ) -> List[NotificationRecipient]:
        """
        Get all recipients, optionally filtered by channel.
        
        Args:
            channel: Optional channel to filter by
            
        Returns:
            List of recipients
        """
        pass
    
    @abstractmethod
    async def test_channel(
        self,
        channel: NotificationChannel,
        recipient: NotificationRecipient
    ) -> bool:
        """
        Test if a notification channel is working for a recipient.
        
        Args:
            channel: The channel to test
            recipient: The recipient to test with
            
        Returns:
            True if the test succeeds, False otherwise
        """
        pass