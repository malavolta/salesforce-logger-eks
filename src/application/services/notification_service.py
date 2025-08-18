"""
Notification Service for the Application Layer.

This module implements a service for managing notifications and alerts,
providing template-based messaging and intelligent alert aggregation.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import List, Optional, Dict, Any, Set
from enum import Enum
import logging
import asyncio
from collections import defaultdict
import hashlib

from ..interfaces.notification_port import (
    INotificationPort,
    NotificationMessage,
    NotificationResult,
    NotificationPriority,
    NotificationChannel,
    NotificationRecipient,
    NotificationTemplate
)
from ..interfaces.metrics_port import IMetricsPort


logger = logging.getLogger(__name__)


class AlertSeverity(Enum):
    """Severity levels for alerts."""
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AlertCategory(Enum):
    """Categories for alert classification."""
    PROCESSING = "processing"
    PERFORMANCE = "performance"
    AVAILABILITY = "availability"
    SECURITY = "security"
    DATA_QUALITY = "data_quality"
    SYSTEM = "system"


@dataclass
class Alert:
    """Internal representation of an alert."""
    
    id: str
    title: str
    message: str
    severity: AlertSeverity
    category: AlertCategory
    priority: NotificationPriority
    
    # Context
    organization_id: Optional[str] = None
    processing_run_id: Optional[str] = None
    event_log_id: Optional[str] = None
    
    # Metadata
    created_at: datetime = field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    # Deduplication
    fingerprint: Optional[str] = None
    occurrence_count: int = 1
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None
    
    def generate_fingerprint(self) -> str:
        """Generate fingerprint for deduplication."""
        content = f"{self.title}:{self.category.value}:{self.organization_id}"
        return hashlib.md5(content.encode()).hexdigest()


@dataclass
class AlertRule:
    """Rule for alert processing."""
    
    name: str
    condition: str  # Expression to evaluate
    severity: AlertSeverity
    category: AlertCategory
    priority: NotificationPriority
    
    # Actions
    channels: List[NotificationChannel]
    recipients: List[str]  # Recipient IDs
    template_id: Optional[str] = None
    
    # Rate limiting
    max_alerts_per_hour: Optional[int] = None
    aggregation_window_minutes: Optional[int] = None
    
    # Conditions
    enabled: bool = True
    organization_ids: Optional[List[str]] = None


@dataclass
class NotificationGroup:
    """Group of related notifications for batch sending."""
    
    group_id: str
    category: AlertCategory
    severity: AlertSeverity
    
    notifications: List[NotificationMessage] = field(default_factory=list)
    created_at: datetime = field(default_factory=datetime.utcnow)
    
    def add_notification(self, notification: NotificationMessage):
        """Add notification to group."""
        self.notifications.append(notification)
    
    def should_send(self, max_group_size: int = 10, max_wait_seconds: int = 60) -> bool:
        """Check if group should be sent."""
        if len(self.notifications) >= max_group_size:
            return True
        
        wait_time = (datetime.utcnow() - self.created_at).total_seconds()
        return wait_time >= max_wait_seconds


class NotificationService:
    """
    Service for managing notifications and alerts.
    
    Provides intelligent alert processing, deduplication, aggregation,
    and template-based messaging.
    """
    
    def __init__(
        self,
        notification_port: INotificationPort,
        metrics_port: IMetricsPort
    ):
        """
        Initialize the notification service.
        
        Args:
            notification_port: Port for sending notifications
            metrics_port: Port for metrics collection
        """
        self.notification_port = notification_port
        self.metrics_port = metrics_port
        
        # Alert management
        self._alerts: Dict[str, Alert] = {}
        self._alert_rules: List[AlertRule] = []
        self._alert_history: List[Alert] = []
        
        # Deduplication
        self._alert_fingerprints: Dict[str, Alert] = {}
        self._rate_limits: Dict[str, List[datetime]] = defaultdict(list)
        
        # Notification groups for batching
        self._notification_groups: Dict[str, NotificationGroup] = {}
        
        # Templates
        self._templates: Dict[str, NotificationTemplate] = {}
        self._initialize_default_templates()
        
        # Background task for processing groups
        self._processing_task = None
    
    def _initialize_default_templates(self):
        """Initialize default notification templates."""
        templates = [
            NotificationTemplate(
                id="processing_complete",
                name="Processing Complete",
                subject_template="Event Log Processing Complete - {organization_id}",
                body_template=(
                    "Processing completed for organization {organization_id}\n\n"
                    "Logs Processed: {logs_processed}\n"
                    "API Calls Extracted: {api_calls}\n"
                    "Duration: {duration} seconds\n"
                    "Success Rate: {success_rate}%"
                ),
                channel=NotificationChannel.EMAIL,
                variables=["organization_id", "logs_processed", "api_calls", "duration", "success_rate"]
            ),
            NotificationTemplate(
                id="processing_failed",
                name="Processing Failed",
                subject_template="ALERT: Processing Failed - {organization_id}",
                body_template=(
                    "Processing failed for organization {organization_id}\n\n"
                    "Error: {error_message}\n"
                    "Failed Logs: {failed_logs}\n"
                    "Time: {timestamp}"
                ),
                channel=NotificationChannel.EMAIL,
                variables=["organization_id", "error_message", "failed_logs", "timestamp"]
            ),
            NotificationTemplate(
                id="performance_degradation",
                name="Performance Degradation",
                subject_template="Performance Alert - {metric_name}",
                body_template=(
                    "Performance degradation detected\n\n"
                    "Metric: {metric_name}\n"
                    "Current Value: {current_value}\n"
                    "Threshold: {threshold}\n"
                    "Duration: {duration} minutes"
                ),
                channel=NotificationChannel.SLACK,
                variables=["metric_name", "current_value", "threshold", "duration"]
            )
        ]
        
        for template in templates:
            self._templates[template.id] = template
            self.notification_port.register_template(template)
    
    async def send_alert(
        self,
        title: str,
        message: str,
        severity: AlertSeverity,
        category: AlertCategory,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        organization_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ) -> List[NotificationResult]:
        """
        Send an alert with intelligent processing.
        
        Args:
            title: Alert title
            message: Alert message
            severity: Alert severity
            category: Alert category
            priority: Notification priority
            organization_id: Optional organization context
            metadata: Additional metadata
            
        Returns:
            List of notification results
        """
        # Create alert
        alert = Alert(
            id=f"alert_{datetime.utcnow().timestamp()}",
            title=title,
            message=message,
            severity=severity,
            category=category,
            priority=priority,
            organization_id=organization_id,
            metadata=metadata or {}
        )
        
        # Generate fingerprint for deduplication
        alert.fingerprint = alert.generate_fingerprint()
        
        # Check for duplicates
        if self._should_deduplicate(alert):
            logger.info(f"Alert deduplicated: {alert.fingerprint}")
            self._update_duplicate_alert(alert)
            return []
        
        # Check rate limits
        if not self._check_rate_limit(alert):
            logger.warning(f"Alert rate limited: {title}")
            return []
        
        # Store alert
        self._alerts[alert.id] = alert
        self._alert_history.append(alert)
        self._alert_fingerprints[alert.fingerprint] = alert
        
        # Apply alert rules
        matching_rules = self._get_matching_rules(alert)
        
        # Send notifications based on rules
        results = []
        for rule in matching_rules:
            if rule.template_id:
                # Use template
                result = await self._send_templated_alert(alert, rule)
            else:
                # Direct send
                result = await self._send_direct_alert(alert, rule)
            results.extend(result)
        
        # Record metrics
        self.metrics_port.increment_counter('alerts_sent', labels={
            'severity': severity.value,
            'category': category.value,
            'organization_id': organization_id or 'unknown'
        })
        
        return results
    
    async def send_batch_alerts(
        self,
        alerts: List[Dict[str, Any]]
    ) -> List[NotificationResult]:
        """
        Send multiple alerts as a batch.
        
        Args:
            alerts: List of alert dictionaries
            
        Returns:
            List of notification results
        """
        results = []
        
        # Group alerts by category and severity
        grouped = self._group_alerts(alerts)
        
        for group_key, group_alerts in grouped.items():
            # Create aggregated notification
            notification = self._create_aggregated_notification(group_alerts)
            
            # Send notification
            result = await self.notification_port.send_notification(notification)
            results.extend(result)
        
        return results
    
    def add_alert_rule(self, rule: AlertRule):
        """
        Add an alert rule.
        
        Args:
            rule: Alert rule to add
        """
        self._alert_rules.append(rule)
        logger.info(f"Added alert rule: {rule.name}")
    
    def remove_alert_rule(self, rule_name: str) -> bool:
        """
        Remove an alert rule.
        
        Args:
            rule_name: Name of the rule to remove
            
        Returns:
            True if removed, False if not found
        """
        for i, rule in enumerate(self._alert_rules):
            if rule.name == rule_name:
                self._alert_rules.pop(i)
                logger.info(f"Removed alert rule: {rule_name}")
                return True
        return False
    
    async def process_event_log_alerts(
        self,
        event_log_id: str,
        status: str,
        error_message: Optional[str] = None
    ):
        """
        Process alerts for event log status changes.
        
        Args:
            event_log_id: Event log ID
            status: Current status
            error_message: Optional error message
        """
        if status == "FAILED":
            await self.send_alert(
                title=f"Event Log Processing Failed",
                message=f"Event log {event_log_id} failed: {error_message}",
                severity=AlertSeverity.ERROR,
                category=AlertCategory.PROCESSING,
                priority=NotificationPriority.HIGH,
                metadata={'event_log_id': event_log_id}
            )
        elif status == "COMPLETED":
            # Only send completion alerts for important logs
            pass
    
    async def process_performance_alerts(
        self,
        metrics: Dict[str, Any]
    ):
        """
        Process performance-related alerts.
        
        Args:
            metrics: Performance metrics dictionary
        """
        # Check response time
        avg_response_time = metrics.get('avg_response_time_ms', 0)
        if avg_response_time > 5000:
            await self.send_alert(
                title="High Response Time Detected",
                message=f"Average response time is {avg_response_time}ms",
                severity=AlertSeverity.WARNING,
                category=AlertCategory.PERFORMANCE,
                priority=NotificationPriority.MEDIUM,
                metadata=metrics
            )
        
        # Check error rate
        error_rate = metrics.get('error_rate', 0)
        if error_rate > 0.05:  # 5% threshold
            await self.send_alert(
                title="High Error Rate Detected",
                message=f"Error rate is {error_rate * 100:.2f}%",
                severity=AlertSeverity.ERROR,
                category=AlertCategory.DATA_QUALITY,
                priority=NotificationPriority.HIGH,
                metadata=metrics
            )
    
    async def process_health_alerts(
        self,
        health_metrics: Dict[str, Any]
    ):
        """
        Process health check alerts.
        
        Args:
            health_metrics: Health metrics dictionary
        """
        if not health_metrics.get('is_healthy', True):
            components_down = []
            
            if not health_metrics.get('database_healthy', True):
                components_down.append('Database')
            if not health_metrics.get('salesforce_connection_healthy', True):
                components_down.append('Salesforce')
            if not health_metrics.get('metrics_system_healthy', True):
                components_down.append('Metrics')
            
            if components_down:
                await self.send_alert(
                    title="System Health Check Failed",
                    message=f"Components down: {', '.join(components_down)}",
                    severity=AlertSeverity.CRITICAL,
                    category=AlertCategory.AVAILABILITY,
                    priority=NotificationPriority.CRITICAL,
                    metadata=health_metrics
                )
    
    def get_alert_statistics(
        self,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Get alert statistics.
        
        Args:
            start_time: Start of time range
            end_time: End of time range
            
        Returns:
            Dictionary of alert statistics
        """
        if not start_time:
            start_time = datetime.utcnow() - timedelta(hours=24)
        if not end_time:
            end_time = datetime.utcnow()
        
        # Filter alerts by time range
        filtered_alerts = [
            alert for alert in self._alert_history
            if start_time <= alert.created_at <= end_time
        ]
        
        # Calculate statistics
        stats = {
            'total_alerts': len(filtered_alerts),
            'by_severity': {},
            'by_category': {},
            'by_organization': {},
            'unique_alerts': len(set(a.fingerprint for a in filtered_alerts if a.fingerprint)),
            'deduplicated_count': sum(a.occurrence_count - 1 for a in filtered_alerts)
        }
        
        # Count by severity
        for alert in filtered_alerts:
            severity = alert.severity.value
            stats['by_severity'][severity] = stats['by_severity'].get(severity, 0) + 1
            
            category = alert.category.value
            stats['by_category'][category] = stats['by_category'].get(category, 0) + 1
            
            org_id = alert.organization_id or 'unknown'
            stats['by_organization'][org_id] = stats['by_organization'].get(org_id, 0) + 1
        
        return stats
    
    def _should_deduplicate(self, alert: Alert) -> bool:
        """Check if alert should be deduplicated."""
        if alert.fingerprint in self._alert_fingerprints:
            existing = self._alert_fingerprints[alert.fingerprint]
            
            # Check if within deduplication window (1 hour)
            time_diff = (alert.created_at - existing.last_seen).total_seconds()
            return time_diff < 3600
        
        return False
    
    def _update_duplicate_alert(self, alert: Alert):
        """Update duplicate alert occurrence."""
        existing = self._alert_fingerprints[alert.fingerprint]
        existing.occurrence_count += 1
        existing.last_seen = alert.created_at
    
    def _check_rate_limit(self, alert: Alert) -> bool:
        """Check if alert passes rate limiting."""
        key = f"{alert.category.value}:{alert.organization_id}"
        
        # Clean old entries
        cutoff = datetime.utcnow() - timedelta(hours=1)
        self._rate_limits[key] = [
            ts for ts in self._rate_limits[key]
            if ts > cutoff
        ]
        
        # Check limit (default: 10 per hour per category/org)
        if len(self._rate_limits[key]) >= 10:
            return False
        
        # Add current timestamp
        self._rate_limits[key].append(datetime.utcnow())
        return True
    
    def _get_matching_rules(self, alert: Alert) -> List[AlertRule]:
        """Get alert rules matching the alert."""
        matching = []
        
        for rule in self._alert_rules:
            if not rule.enabled:
                continue
            
            # Check organization filter
            if rule.organization_ids and alert.organization_id not in rule.organization_ids:
                continue
            
            # Check category
            if rule.category != alert.category:
                continue
            
            # Check severity (rule severity is minimum)
            if alert.severity.value < rule.severity.value:
                continue
            
            matching.append(rule)
        
        # If no rules match, use defaults
        if not matching:
            default_rule = AlertRule(
                name="default",
                condition="*",
                severity=alert.severity,
                category=alert.category,
                priority=alert.priority,
                channels=[NotificationChannel.EMAIL],
                recipients=[]
            )
            matching.append(default_rule)
        
        return matching
    
    async def _send_templated_alert(
        self,
        alert: Alert,
        rule: AlertRule
    ) -> List[NotificationResult]:
        """Send alert using template."""
        template = self._templates.get(rule.template_id)
        if not template:
            return await self._send_direct_alert(alert, rule)
        
        # Prepare variables
        variables = {
            'title': alert.title,
            'message': alert.message,
            'severity': alert.severity.value,
            'category': alert.category.value,
            'organization_id': alert.organization_id or 'N/A',
            'timestamp': alert.created_at.isoformat(),
            **alert.metadata
        }
        
        # Get recipients
        recipients = self._get_recipients_for_rule(rule)
        
        # Send using template
        return await self.notification_port.send_templated_notification(
            template_id=rule.template_id,
            recipients=recipients,
            variables=variables,
            priority=alert.priority
        )
    
    async def _send_direct_alert(
        self,
        alert: Alert,
        rule: AlertRule
    ) -> List[NotificationResult]:
        """Send alert directly."""
        # Get recipients
        recipients = self._get_recipients_for_rule(rule)
        
        # Create notification message
        message = NotificationMessage(
            id=alert.id,
            priority=alert.priority,
            subject=alert.title,
            body=alert.message,
            recipients=recipients,
            channels=rule.channels,
            metadata=alert.metadata
        )
        
        # Send notification
        return await self.notification_port.send_notification(message)
    
    def _get_recipients_for_rule(self, rule: AlertRule) -> List[NotificationRecipient]:
        """Get recipients for an alert rule."""
        recipients = []
        
        # Get configured recipients
        all_recipients = self.notification_port.get_recipients()
        
        for recipient in all_recipients:
            if rule.recipients and recipient.id not in rule.recipients:
                continue
            
            if recipient.channel in rule.channels:
                recipients.append(recipient)
        
        return recipients
    
    def _group_alerts(
        self,
        alerts: List[Dict[str, Any]]
    ) -> Dict[str, List[Dict[str, Any]]]:
        """Group alerts by category and severity."""
        grouped = defaultdict(list)
        
        for alert in alerts:
            key = f"{alert.get('category', 'unknown')}:{alert.get('severity', 'info')}"
            grouped[key].append(alert)
        
        return grouped
    
    def _create_aggregated_notification(
        self,
        alerts: List[Dict[str, Any]]
    ) -> NotificationMessage:
        """Create aggregated notification from multiple alerts."""
        # Determine priority based on highest severity
        priority = NotificationPriority.LOW
        for alert in alerts:
            if alert.get('severity') == 'critical':
                priority = NotificationPriority.CRITICAL
                break
            elif alert.get('severity') == 'error':
                priority = NotificationPriority.HIGH
            elif alert.get('severity') == 'warning' and priority == NotificationPriority.LOW:
                priority = NotificationPriority.MEDIUM
        
        # Create summary
        subject = f"Alert Summary: {len(alerts)} alerts"
        body_lines = [f"Alert summary containing {len(alerts)} alerts:\n"]
        
        for alert in alerts[:10]:  # Limit to first 10
            body_lines.append(
                f"- [{alert.get('severity', 'info').upper()}] "
                f"{alert.get('title', 'Untitled')}: {alert.get('message', '')}"
            )
        
        if len(alerts) > 10:
            body_lines.append(f"\n... and {len(alerts) - 10} more alerts")
        
        return NotificationMessage(
            id=f"batch_{datetime.utcnow().timestamp()}",
            priority=priority,
            subject=subject,
            body="\n".join(body_lines),
            recipients=[],  # Will be set by caller
            channels=[NotificationChannel.EMAIL],
            metadata={'alert_count': len(alerts)}
        )
    
    async def start_background_processing(self):
        """Start background processing of notification groups."""
        if not self._processing_task:
            self._processing_task = asyncio.create_task(self._process_notification_groups())
    
    async def stop_background_processing(self):
        """Stop background processing."""
        if self._processing_task:
            self._processing_task.cancel()
            self._processing_task = None
    
    async def _process_notification_groups(self):
        """Background task to process notification groups."""
        while True:
            try:
                # Check groups every 10 seconds
                await asyncio.sleep(10)
                
                # Process groups that should be sent
                for group_id, group in list(self._notification_groups.items()):
                    if group.should_send():
                        await self._send_notification_group(group)
                        del self._notification_groups[group_id]
                        
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error processing notification groups: {str(e)}")
    
    async def _send_notification_group(self, group: NotificationGroup):
        """Send a notification group."""
        for notification in group.notifications:
            await self.notification_port.send_notification(notification)