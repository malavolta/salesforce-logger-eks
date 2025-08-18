"""
Salesforce adapter implementation for SalesforceLogs.

This module provides the concrete implementation of the Salesforce port
interface with circuit breaker, retry logic, and rate limiting.
"""

from .salesforce_adapter import SalesforceApiAdapter
from .auth_manager import SalesforceAuthManager
from .rate_limiter import SalesforceRateLimiter

__all__ = [
    'SalesforceApiAdapter',
    'SalesforceAuthManager',
    'SalesforceRateLimiter'
]