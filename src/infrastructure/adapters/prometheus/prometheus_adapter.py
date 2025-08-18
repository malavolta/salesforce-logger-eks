"""
Prometheus metrics adapter implementation.

This module provides the concrete implementation of IMetricsPort for
Prometheus-compatible metrics collection and export.
"""

import logging
import time
from datetime import datetime
from typing import Dict, Any, Optional, List
from contextlib import contextmanager

from prometheus_client import (
    Counter, Gauge, Histogram, Summary,
    CollectorRegistry, generate_latest,
    CONTENT_TYPE_LATEST
)

from src.application.interfaces.metrics_port import (
    IMetricsPort,
    MetricType,
    MetricValue,
    MetricDefinition
)

logger = logging.getLogger(__name__)


class PrometheusMetricsAdapter(IMetricsPort):
    """
    Prometheus metrics adapter implementation.
    
    Provides Prometheus-compatible metrics collection with:
    - Standard Prometheus metric types
    - Label support
    - Custom registry management
    - Export in Prometheus text format
    """
    
    def __init__(
        self,
        namespace: str = 'salesforce_logs',
        registry: Optional[CollectorRegistry] = None
    ):
        """
        Initialize the Prometheus metrics adapter.
        
        Args:
            namespace: Metric namespace prefix
            registry: Custom collector registry
        """
        self._namespace = namespace
        self._registry = registry or CollectorRegistry()
        self._metrics: Dict[str, Any] = {}
        self._metric_definitions: Dict[str, MetricDefinition] = {}
        
        # Register default metrics
        self._register_default_metrics()
    
    def _register_default_metrics(self):
        """Register default application metrics."""
        # Processing metrics
        self.register_metric(MetricDefinition(
            name='events_processed_total',
            metric_type=MetricType.COUNTER,
            description='Total number of events processed',
            labels=['organization_id', 'event_type', 'status']
        ))
        
        self.register_metric(MetricDefinition(
            name='api_calls_processed_total',
            metric_type=MetricType.COUNTER,
            description='Total number of API calls processed',
            labels=['organization_id', 'endpoint', 'method', 'status_code']
        ))
        
        self.register_metric(MetricDefinition(
            name='processing_duration_seconds',
            metric_type=MetricType.HISTOGRAM,
            description='Event processing duration in seconds',
            labels=['organization_id', 'event_type']
        ))
        
        # System metrics
        self.register_metric(MetricDefinition(
            name='active_processing_runs',
            metric_type=MetricType.GAUGE,
            description='Number of active processing runs',
            labels=['organization_id']
        ))
        
        self.register_metric(MetricDefinition(
            name='database_connections_active',
            metric_type=MetricType.GAUGE,
            description='Number of active database connections'
        ))
        
        self.register_metric(MetricDefinition(
            name='salesforce_api_calls_total',
            metric_type=MetricType.COUNTER,
            description='Total Salesforce API calls made',
            labels=['organization_id', 'operation', 'status']
        ))
        
        self.register_metric(MetricDefinition(
            name='salesforce_api_response_time_seconds',
            metric_type=MetricType.HISTOGRAM,
            description='Salesforce API response time in seconds',
            labels=['organization_id', 'operation']
        ))
        
        # Error metrics
        self.register_metric(MetricDefinition(
            name='errors_total',
            metric_type=MetricType.COUNTER,
            description='Total number of errors',
            labels=['component', 'error_type']
        ))
        
        self.register_metric(MetricDefinition(
            name='circuit_breaker_state',
            metric_type=MetricType.GAUGE,
            description='Circuit breaker state (0=closed, 1=open, 2=half-open)',
            labels=['service']
        ))
    
    def register_metric(self, definition: MetricDefinition) -> None:
        """Register a new metric definition."""
        if definition.name in self._metrics:
            raise ValueError(f"Metric {definition.name} already registered")
        
        metric_name = f"{self._namespace}_{definition.name}"
        labels = definition.labels or []
        
        if definition.metric_type == MetricType.COUNTER:
            metric = Counter(
                metric_name,
                definition.description,
                labels,
                registry=self._registry
            )
        elif definition.metric_type == MetricType.GAUGE:
            metric = Gauge(
                metric_name,
                definition.description,
                labels,
                registry=self._registry
            )
        elif definition.metric_type == MetricType.HISTOGRAM:
            metric = Histogram(
                metric_name,
                definition.description,
                labels,
                registry=self._registry,
                buckets=(.005, .01, .025, .05, .075, .1, .25, .5, .75, 1.0, 2.5, 5.0, 7.5, 10.0, float('inf'))
            )
        elif definition.metric_type == MetricType.SUMMARY:
            metric = Summary(
                metric_name,
                definition.description,
                labels,
                registry=self._registry
            )
        else:
            raise ValueError(f"Unsupported metric type: {definition.metric_type}")
        
        self._metrics[definition.name] = metric
        self._metric_definitions[definition.name] = definition
        
        logger.debug(f"Registered metric: {metric_name}")
    
    def increment_counter(
        self,
        name: str,
        value: float = 1.0,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """Increment a counter metric."""
        if name not in self._metrics:
            raise ValueError(f"Metric {name} not registered")
        
        metric = self._metrics[name]
        if not isinstance(metric, Counter):
            raise TypeError(f"Metric {name} is not a counter")
        
        if labels:
            metric = metric.labels(**labels)
        
        metric.inc(value)
    
    def set_gauge(
        self,
        name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """Set the value of a gauge metric."""
        if name not in self._metrics:
            raise ValueError(f"Metric {name} not registered")
        
        metric = self._metrics[name]
        if not isinstance(metric, Gauge):
            raise TypeError(f"Metric {name} is not a gauge")
        
        if labels:
            metric = metric.labels(**labels)
        
        metric.set(value)
    
    def observe_histogram(
        self,
        name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """Observe a value in a histogram metric."""
        if name not in self._metrics:
            raise ValueError(f"Metric {name} not registered")
        
        metric = self._metrics[name]
        if not isinstance(metric, Histogram):
            raise TypeError(f"Metric {name} is not a histogram")
        
        if labels:
            metric = metric.labels(**labels)
        
        metric.observe(value)
    
    def observe_summary(
        self,
        name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """Observe a value in a summary metric."""
        if name not in self._metrics:
            raise ValueError(f"Metric {name} not registered")
        
        metric = self._metrics[name]
        if not isinstance(metric, Summary):
            raise TypeError(f"Metric {name} is not a summary")
        
        if labels:
            metric = metric.labels(**labels)
        
        metric.observe(value)
    
    def get_metric_value(
        self,
        name: str,
        labels: Optional[Dict[str, str]] = None
    ) -> Optional[MetricValue]:
        """Get the current value of a metric."""
        if name not in self._metrics:
            return None
        
        metric = self._metrics[name]
        definition = self._metric_definitions[name]
        
        # Note: Prometheus client doesn't provide easy access to current values
        # This is a simplified implementation
        return MetricValue(
            name=name,
            value=0.0,  # Would need custom tracking for actual values
            timestamp=datetime.utcnow(),
            labels=labels or {},
            metric_type=definition.metric_type
        )
    
    def get_all_metrics(self) -> List[MetricValue]:
        """Get all current metric values."""
        metrics = []
        
        for name, definition in self._metric_definitions.items():
            # Simplified - would need custom tracking for actual values
            metrics.append(MetricValue(
                name=name,
                value=0.0,
                timestamp=datetime.utcnow(),
                labels={},
                metric_type=definition.metric_type
            ))
        
        return metrics
    
    def export_metrics(self, format: str = "prometheus") -> str:
        """Export metrics in the specified format."""
        if format == "prometheus":
            return generate_latest(self._registry).decode('utf-8')
        elif format == "json":
            # Convert to JSON format
            import json
            metrics_data = []
            
            for name, definition in self._metric_definitions.items():
                metrics_data.append({
                    'name': f"{self._namespace}_{name}",
                    'type': definition.metric_type.value,
                    'description': definition.description,
                    'labels': definition.labels or []
                })
            
            return json.dumps(metrics_data, indent=2)
        else:
            raise ValueError(f"Unsupported export format: {format}")
    
    def reset_metric(
        self,
        name: str,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """Reset a metric to its initial value."""
        if name not in self._metrics:
            raise ValueError(f"Metric {name} not registered")
        
        metric = self._metrics[name]
        
        # Prometheus doesn't support resetting most metrics
        # Only gauges can be reset
        if isinstance(metric, Gauge):
            if labels:
                metric = metric.labels(**labels)
            metric.set(0)
        else:
            logger.warning(f"Cannot reset metric {name} of type {type(metric).__name__}")
    
    def batch_record(self, metrics: List[MetricValue]) -> None:
        """Record multiple metric values in a batch."""
        for metric_value in metrics:
            if metric_value.metric_type == MetricType.COUNTER:
                self.increment_counter(
                    metric_value.name,
                    metric_value.value,
                    metric_value.labels
                )
            elif metric_value.metric_type == MetricType.GAUGE:
                self.set_gauge(
                    metric_value.name,
                    metric_value.value,
                    metric_value.labels
                )
            elif metric_value.metric_type == MetricType.HISTOGRAM:
                self.observe_histogram(
                    metric_value.name,
                    metric_value.value,
                    metric_value.labels
                )
            elif metric_value.metric_type == MetricType.SUMMARY:
                self.observe_summary(
                    metric_value.name,
                    metric_value.value,
                    metric_value.labels
                )
    
    @contextmanager
    def start_timer(self, name: str, labels: Optional[Dict[str, str]] = None):
        """Start a timer for measuring duration."""
        if name not in self._metrics:
            raise ValueError(f"Metric {name} not registered")
        
        metric = self._metrics[name]
        
        if isinstance(metric, (Histogram, Summary)):
            if labels:
                metric = metric.labels(**labels)
            
            # Use the built-in timer context manager
            with metric.time():
                yield
        else:
            # Fallback for non-timing metrics
            start_time = time.time()
            yield
            elapsed = time.time() - start_time
            
            if isinstance(metric, Gauge):
                if labels:
                    metric = metric.labels(**labels)
                metric.set(elapsed)
    
    def get_statistics(
        self,
        name: str,
        labels: Optional[Dict[str, str]] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """Get statistics for a metric over a time period."""
        # Note: Prometheus doesn't store historical data locally
        # This would typically query a Prometheus server
        
        if name not in self._metrics:
            raise ValueError(f"Metric {name} not registered")
        
        # Return placeholder statistics
        return {
            'metric': name,
            'labels': labels or {},
            'start_time': start_time,
            'end_time': end_time,
            'min': 0.0,
            'max': 0.0,
            'avg': 0.0,
            'count': 0,
            'sum': 0.0
        }
    
    def get_content_type(self) -> str:
        """Get the content type for Prometheus metrics export."""
        return CONTENT_TYPE_LATEST