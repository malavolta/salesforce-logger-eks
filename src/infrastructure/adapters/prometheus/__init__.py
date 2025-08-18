"""
Prometheus metrics adapter for SalesforceLogs.

This module provides Prometheus-compatible metrics export and collection.
"""

from .prometheus_adapter import PrometheusMetricsAdapter

__all__ = ['PrometheusMetricsAdapter']