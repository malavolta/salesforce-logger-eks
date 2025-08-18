"""
Rate limiter for Salesforce API calls.

Implements token bucket algorithm for rate limiting with support for
Salesforce API limits and burst handling.
"""

import asyncio
import time
import logging
from typing import Optional, Dict, Any
from datetime import datetime, timedelta

logger = logging.getLogger(__name__)


class SalesforceRateLimiter:
    """
    Rate limiter for Salesforce API calls.
    
    Implements a token bucket algorithm with:
    - Configurable rate limits
    - Burst capacity
    - Automatic token replenishment
    - Per-organization rate limiting
    """
    
    def __init__(
        self,
        calls_per_hour: int = 15000,
        burst_size: int = 100,
        enable_per_org_limits: bool = True
    ):
        """
        Initialize the rate limiter.
        
        Args:
            calls_per_hour: Maximum API calls per hour
            burst_size: Maximum burst capacity
            enable_per_org_limits: Enable per-organization rate limiting
        """
        self._calls_per_hour = calls_per_hour
        self._burst_size = burst_size
        self._enable_per_org_limits = enable_per_org_limits
        
        # Calculate refill rate (tokens per second)
        self._refill_rate = calls_per_hour / 3600.0
        
        # Global token bucket
        self._tokens = float(burst_size)
        self._max_tokens = float(burst_size)
        self._last_refill = time.monotonic()
        
        # Per-organization buckets
        self._org_buckets: Dict[str, TokenBucket] = {}
        
        # Lock for thread safety
        self._lock = asyncio.Lock()
        
        # Metrics
        self._total_requests = 0
        self._throttled_requests = 0
        self._last_reset = datetime.utcnow()
    
    async def acquire(
        self,
        tokens: int = 1,
        organization_id: Optional[str] = None,
        timeout: Optional[float] = None
    ) -> bool:
        """
        Acquire tokens from the rate limiter.
        
        Args:
            tokens: Number of tokens to acquire
            organization_id: Optional organization ID for per-org limits
            timeout: Maximum time to wait for tokens
            
        Returns:
            True if tokens acquired, False if timeout
        """
        start_time = time.monotonic()
        
        async with self._lock:
            # Use per-org bucket if enabled and org ID provided
            if self._enable_per_org_limits and organization_id:
                bucket = self._get_or_create_org_bucket(organization_id)
                return await self._acquire_from_bucket(
                    bucket, tokens, timeout, start_time
                )
            
            # Use global bucket
            while True:
                self._refill_tokens()
                
                if self._tokens >= tokens:
                    self._tokens -= tokens
                    self._total_requests += 1
                    return True
                
                # Check timeout
                if timeout:
                    elapsed = time.monotonic() - start_time
                    if elapsed >= timeout:
                        self._throttled_requests += 1
                        return False
                
                # Calculate wait time
                tokens_needed = tokens - self._tokens
                wait_time = tokens_needed / self._refill_rate
                
                if timeout:
                    wait_time = min(wait_time, timeout - elapsed)
                
                await asyncio.sleep(wait_time)
    
    def _refill_tokens(self):
        """Refill tokens based on elapsed time."""
        now = time.monotonic()
        elapsed = now - self._last_refill
        
        # Add tokens based on refill rate
        tokens_to_add = elapsed * self._refill_rate
        self._tokens = min(self._tokens + tokens_to_add, self._max_tokens)
        
        self._last_refill = now
    
    def _get_or_create_org_bucket(self, organization_id: str) -> 'TokenBucket':
        """Get or create a token bucket for an organization."""
        if organization_id not in self._org_buckets:
            # Create org-specific bucket with lower limits
            self._org_buckets[organization_id] = TokenBucket(
                capacity=self._burst_size // 2,
                refill_rate=self._refill_rate / 2
            )
        
        return self._org_buckets[organization_id]
    
    async def _acquire_from_bucket(
        self,
        bucket: 'TokenBucket',
        tokens: int,
        timeout: Optional[float],
        start_time: float
    ) -> bool:
        """Acquire tokens from a specific bucket."""
        while True:
            bucket.refill()
            
            if bucket.tokens >= tokens:
                bucket.tokens -= tokens
                self._total_requests += 1
                return True
            
            # Check timeout
            if timeout:
                elapsed = time.monotonic() - start_time
                if elapsed >= timeout:
                    self._throttled_requests += 1
                    return False
            
            # Calculate wait time
            tokens_needed = tokens - bucket.tokens
            wait_time = tokens_needed / bucket.refill_rate
            
            if timeout:
                elapsed = time.monotonic() - start_time
                wait_time = min(wait_time, timeout - elapsed)
            
            await asyncio.sleep(wait_time)
    
    def get_available_tokens(self, organization_id: Optional[str] = None) -> float:
        """
        Get the number of available tokens.
        
        Args:
            organization_id: Optional organization ID
            
        Returns:
            Number of available tokens
        """
        if self._enable_per_org_limits and organization_id:
            if organization_id in self._org_buckets:
                bucket = self._org_buckets[organization_id]
                bucket.refill()
                return bucket.tokens
            return self._burst_size // 2
        
        self._refill_tokens()
        return self._tokens
    
    def get_metrics(self) -> Dict[str, Any]:
        """
        Get rate limiter metrics.
        
        Returns:
            Dictionary with metrics
        """
        uptime = (datetime.utcnow() - self._last_reset).total_seconds()
        
        return {
            'total_requests': self._total_requests,
            'throttled_requests': self._throttled_requests,
            'throttle_rate': (
                self._throttled_requests / self._total_requests * 100
                if self._total_requests > 0 else 0
            ),
            'available_tokens': self._tokens,
            'max_tokens': self._max_tokens,
            'refill_rate': self._refill_rate,
            'requests_per_hour': self._total_requests / uptime * 3600 if uptime > 0 else 0,
            'active_org_buckets': len(self._org_buckets),
            'uptime_seconds': uptime
        }
    
    def reset_metrics(self):
        """Reset metrics counters."""
        self._total_requests = 0
        self._throttled_requests = 0
        self._last_reset = datetime.utcnow()
    
    async def wait_for_capacity(
        self,
        tokens: int = 1,
        organization_id: Optional[str] = None
    ) -> float:
        """
        Calculate wait time for required capacity.
        
        Args:
            tokens: Number of tokens needed
            organization_id: Optional organization ID
            
        Returns:
            Estimated wait time in seconds
        """
        available = self.get_available_tokens(organization_id)
        
        if available >= tokens:
            return 0.0
        
        tokens_needed = tokens - available
        
        if self._enable_per_org_limits and organization_id:
            refill_rate = self._refill_rate / 2
        else:
            refill_rate = self._refill_rate
        
        return tokens_needed / refill_rate


class TokenBucket:
    """Simple token bucket for rate limiting."""
    
    def __init__(self, capacity: float, refill_rate: float):
        """
        Initialize a token bucket.
        
        Args:
            capacity: Maximum bucket capacity
            refill_rate: Tokens added per second
        """
        self.capacity = capacity
        self.refill_rate = refill_rate
        self.tokens = capacity
        self.last_refill = time.monotonic()
    
    def refill(self):
        """Refill tokens based on elapsed time."""
        now = time.monotonic()
        elapsed = now - self.last_refill
        
        tokens_to_add = elapsed * self.refill_rate
        self.tokens = min(self.tokens + tokens_to_add, self.capacity)
        
        self.last_refill = now