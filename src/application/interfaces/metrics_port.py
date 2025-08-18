"""
Metrics Port Interface for the Application Layer.

This module defines the port interface for metrics collection and export.
It abstracts the metrics system implementation details from the application layer.
"""

from abc import ABC, abstractmethod
from datetime import datetime
from typing import Dict, Any, Optional, List
from dataclasses import dataclass
from enum import Enum


class MetricType(Enum):
    """Types of metrics that can be collected."""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"
    SUMMARY = "summary"


@dataclass
class MetricValue:
    """Value of a metric at a point in time."""
    name: str
    value: float
    timestamp: datetime
    labels: Dict[str, str]
    metric_type: MetricType


@dataclass
class MetricDefinition:
    """Definition of a metric."""
    name: str
    metric_type: MetricType
    description: str
    unit: Optional[str] = None
    labels: Optional[List[str]] = None


class IMetricsPort(ABC):
    """
    Port interface for metrics operations.
    
    This interface abstracts metrics collection and export operations,
    allowing the application layer to record metrics without depending
    on specific monitoring system implementations.
    """
    
    @abstractmethod
    def register_metric(self, definition: MetricDefinition) -> None:
        """
        Register a new metric definition.
        
        Args:
            definition: The metric definition to register
            
        Raises:
            MetricAlreadyExistsError: If metric is already registered
            InvalidMetricError: If the metric definition is invalid
        """
        pass
    
    @abstractmethod
    def increment_counter(
        self,
        name: str,
        value: float = 1.0,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """
        Increment a counter metric.
        
        Args:
            name: Name of the counter metric
            value: Amount to increment by (default: 1.0)
            labels: Optional labels for the metric
            
        Raises:
            MetricNotFoundError: If the metric is not registered
            InvalidMetricTypeError: If the metric is not a counter
        """
        pass
    
    @abstractmethod
    def set_gauge(
        self,
        name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """
        Set the value of a gauge metric.
        
        Args:
            name: Name of the gauge metric
            value: Value to set
            labels: Optional labels for the metric
            
        Raises:
            MetricNotFoundError: If the metric is not registered
            InvalidMetricTypeError: If the metric is not a gauge
        """
        pass
    
    @abstractmethod
    def observe_histogram(
        self,
        name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """
        Observe a value in a histogram metric.
        
        Args:
            name: Name of the histogram metric
            value: Value to observe
            labels: Optional labels for the metric
            
        Raises:
            MetricNotFoundError: If the metric is not registered
            InvalidMetricTypeError: If the metric is not a histogram
        """
        pass
    
    @abstractmethod
    def observe_summary(
        self,
        name: str,
        value: float,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """
        Observe a value in a summary metric.
        
        Args:
            name: Name of the summary metric
            value: Value to observe
            labels: Optional labels for the metric
            
        Raises:
            MetricNotFoundError: If the metric is not registered
            InvalidMetricTypeError: If the metric is not a summary
        """
        pass
    
    @abstractmethod
    def get_metric_value(
        self,
        name: str,
        labels: Optional[Dict[str, str]] = None
    ) -> Optional[MetricValue]:
        """
        Get the current value of a metric.
        
        Args:
            name: Name of the metric
            labels: Optional labels to filter by
            
        Returns:
            Current metric value or None if not found
        """
        pass
    
    @abstractmethod
    def get_all_metrics(self) -> List[MetricValue]:
        """
        Get all current metric values.
        
        Returns:
            List of all current metric values
        """
        pass
    
    @abstractmethod
    def export_metrics(self, format: str = "prometheus") -> str:
        """
        Export metrics in the specified format.
        
        Args:
            format: Export format (e.g., "prometheus", "json")
            
        Returns:
            Metrics exported as a string in the requested format
            
        Raises:
            UnsupportedFormatError: If the format is not supported
        """
        pass
    
    @abstractmethod
    def reset_metric(
        self,
        name: str,
        labels: Optional[Dict[str, str]] = None
    ) -> None:
        """
        Reset a metric to its initial value.
        
        Args:
            name: Name of the metric to reset
            labels: Optional labels to filter by
            
        Raises:
            MetricNotFoundError: If the metric is not registered
        """
        pass
    
    @abstractmethod
    def batch_record(self, metrics: List[MetricValue]) -> None:
        """
        Record multiple metric values in a batch.
        
        Args:
            metrics: List of metric values to record
            
        Raises:
            MetricNotFoundError: If any metric is not registered
            InvalidMetricError: If any metric value is invalid
        """
        pass
    
    @abstractmethod
    def start_timer(self, name: str, labels: Optional[Dict[str, str]] = None) -> Any:
        """
        Start a timer for measuring duration.
        
        Args:
            name: Name of the timing metric
            labels: Optional labels for the metric
            
        Returns:
            Timer context object
            
        Raises:
            MetricNotFoundError: If the metric is not registered
        """
        pass
    
    @abstractmethod
    def get_statistics(
        self,
        name: str,
        labels: Optional[Dict[str, str]] = None,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Get statistics for a metric over a time period.
        
        Args:
            name: Name of the metric
            labels: Optional labels to filter by
            start_time: Start of the time period
            end_time: End of the time period
            
        Returns:
            Dictionary containing statistics (min, max, avg, count, etc.)
            
        Raises:
            MetricNotFoundError: If the metric is not registered
        """
        pass