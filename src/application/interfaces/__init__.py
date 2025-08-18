"""
Application Layer Port Interfaces.

This module contains the port interfaces that define contracts
for external service integration without implementation details.
"""

from .salesforce_port import ISalesforcePort, SalesforceCredentials, SalesforceSession, SalesforceEventLogInfo
from .metrics_port import IMetricsPort, MetricType, MetricValue, MetricDefinition
from .notification_port import (
    INotificationPort,
    NotificationPriority,
    NotificationChannel,
    NotificationRecipient,
    NotificationTemplate,
    NotificationMessage,
    NotificationResult
)

__all__ = [
    # Salesforce Port
    'ISalesforcePort',
    'SalesforceCredentials',
    'SalesforceSession',
    'SalesforceEventLogInfo',
    
    # Metrics Port
    'IMetricsPort',
    'MetricType',
    'MetricValue',
    'MetricDefinition',
    
    # Notification Port
    'INotificationPort',
    'NotificationPriority',
    'NotificationChannel',
    'NotificationRecipient',
    'NotificationTemplate',
    'NotificationMessage',
    'NotificationResult',
]