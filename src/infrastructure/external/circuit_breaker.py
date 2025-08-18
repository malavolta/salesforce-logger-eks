"""
Circuit breaker pattern implementation.

Provides fault tolerance by preventing cascading failures in distributed systems.
"""

import asyncio
import logging
import time
from enum import Enum
from typing import Any, Callable, Optional, Type, Union
from datetime import datetime, timedelta
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Failing, reject requests
    HALF_OPEN = "half_open"  # Testing if service recovered


@dataclass
class CircuitBreakerStats:
    """Circuit breaker statistics."""
    total_calls: int = 0
    successful_calls: int = 0
    failed_calls: int = 0
    rejected_calls: int = 0
    last_failure_time: Optional[datetime] = None
    last_success_time: Optional[datetime] = None
    state_changes: list = field(default_factory=list)
    current_state: CircuitState = CircuitState.CLOSED


class CircuitBreaker:
    """
    Circuit breaker for fault tolerance.
    
    Prevents cascading failures by:
    - Monitoring failure rates
    - Opening circuit when threshold exceeded
    - Providing fallback behavior
    - Automatically testing recovery
    """
    
    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout: int = 60,
        expected_exception: Type[Exception] = Exception,
        name: Optional[str] = None,
        half_open_max_calls: int = 1,
        on_open: Optional[Callable] = None,
        on_close: Optional[Callable] = None
    ):
        """
        Initialize the circuit breaker.
        
        Args:
            failure_threshold: Number of failures before opening
            recovery_timeout: Seconds before attempting recovery
            expected_exception: Exception type to catch
            name: Circuit breaker name for logging
            half_open_max_calls: Max calls in half-open state
            on_open: Callback when circuit opens
            on_close: Callback when circuit closes
        """
        self._failure_threshold = failure_threshold
        self._recovery_timeout = recovery_timeout
        self._expected_exception = expected_exception
        self._name = name or "CircuitBreaker"
        self._half_open_max_calls = half_open_max_calls
        self._on_open = on_open
        self._on_close = on_close
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: Optional[float] = None
        self._half_open_calls = 0
        
        self._stats = CircuitBreakerStats()
        self._lock = asyncio.Lock()
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state."""
        return self._state
    
    @property
    def is_open(self) -> bool:
        """Check if circuit is open."""
        return self._state == CircuitState.OPEN
    
    @property
    def is_closed(self) -> bool:
        """Check if circuit is closed."""
        return self._state == CircuitState.CLOSED
    
    @property
    def is_half_open(self) -> bool:
        """Check if circuit is half-open."""
        return self._state == CircuitState.HALF_OPEN
    
    async def call(
        self,
        func: Union[Callable, Coroutine],
        *args,
        fallback: Optional[Callable] = None,
        **kwargs
    ) -> Any:
        """
        Execute a function through the circuit breaker.
        
        Args:
            func: Function or coroutine to execute
            *args: Function arguments
            fallback: Optional fallback function
            **kwargs: Function keyword arguments
            
        Returns:
            Function result or fallback result
            
        Raises:
            CircuitBreakerOpenError: If circuit is open and no fallback
        """
        async with self._lock:
            # Check if we should transition from OPEN to HALF_OPEN
            if self._state == CircuitState.OPEN:
                if self._should_attempt_reset():
                    self._transition_to_half_open()
                else:
                    self._stats.rejected_calls += 1
                    if fallback:
                        return await self._execute_fallback(fallback, *args, **kwargs)
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker {self._name} is OPEN"
                    )
            
            # Check half-open call limit
            if self._state == CircuitState.HALF_OPEN:
                if self._half_open_calls >= self._half_open_max_calls:
                    self._stats.rejected_calls += 1
                    if fallback:
                        return await self._execute_fallback(fallback, *args, **kwargs)
                    raise CircuitBreakerOpenError(
                        f"Circuit breaker {self._name} is HALF_OPEN and at call limit"
                    )
                self._half_open_calls += 1
        
        # Execute the function
        try:
            self._stats.total_calls += 1
            
            # Handle both sync and async functions
            if asyncio.iscoroutinefunction(func):
                result = await func(*args, **kwargs)
            elif asyncio.iscoroutine(func):
                result = await func
            else:
                result = func(*args, **kwargs)
            
            await self._on_success()
            return result
            
        except self._expected_exception as e:
            await self._on_failure()
            
            if fallback:
                return await self._execute_fallback(fallback, *args, **kwargs)
            raise
    
    async def _on_success(self):
        """Handle successful call."""
        async with self._lock:
            self._stats.successful_calls += 1
            self._stats.last_success_time = datetime.utcnow()
            
            if self._state == CircuitState.HALF_OPEN:
                # Success in half-open state, close the circuit
                self._transition_to_closed()
            else:
                # Reset failure count on success
                self._failure_count = 0
    
    async def _on_failure(self):
        """Handle failed call."""
        async with self._lock:
            self._stats.failed_calls += 1
            self._stats.last_failure_time = datetime.utcnow()
            self._failure_count += 1
            self._last_failure_time = time.time()
            
            if self._state == CircuitState.HALF_OPEN:
                # Failure in half-open state, reopen the circuit
                self._transition_to_open()
            elif self._state == CircuitState.CLOSED:
                # Check if we should open the circuit
                if self._failure_count >= self._failure_threshold:
                    self._transition_to_open()
    
    def _should_attempt_reset(self) -> bool:
        """Check if enough time has passed to attempt reset."""
        if self._last_failure_time is None:
            return True
        
        elapsed = time.time() - self._last_failure_time
        return elapsed >= self._recovery_timeout
    
    def _transition_to_open(self):
        """Transition to OPEN state."""
        logger.warning(f"Circuit breaker {self._name} transitioning to OPEN")
        
        self._state = CircuitState.OPEN
        self._stats.state_changes.append({
            'from': self._state,
            'to': CircuitState.OPEN,
            'timestamp': datetime.utcnow()
        })
        
        if self._on_open:
            try:
                self._on_open()
            except Exception as e:
                logger.error(f"Error in on_open callback: {e}")
    
    def _transition_to_closed(self):
        """Transition to CLOSED state."""
        logger.info(f"Circuit breaker {self._name} transitioning to CLOSED")
        
        previous_state = self._state
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._half_open_calls = 0
        
        self._stats.state_changes.append({
            'from': previous_state,
            'to': CircuitState.CLOSED,
            'timestamp': datetime.utcnow()
        })
        
        if self._on_close:
            try:
                self._on_close()
            except Exception as e:
                logger.error(f"Error in on_close callback: {e}")
    
    def _transition_to_half_open(self):
        """Transition to HALF_OPEN state."""
        logger.info(f"Circuit breaker {self._name} transitioning to HALF_OPEN")
        
        self._state = CircuitState.HALF_OPEN
        self._half_open_calls = 0
        
        self._stats.state_changes.append({
            'from': CircuitState.OPEN,
            'to': CircuitState.HALF_OPEN,
            'timestamp': datetime.utcnow()
        })
    
    async def _execute_fallback(
        self,
        fallback: Callable,
        *args,
        **kwargs
    ) -> Any:
        """Execute fallback function."""
        try:
            if asyncio.iscoroutinefunction(fallback):
                return await fallback(*args, **kwargs)
            else:
                return fallback(*args, **kwargs)
        except Exception as e:
            logger.error(f"Fallback function failed: {e}")
            raise
    
    def reset(self):
        """Manually reset the circuit breaker."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._half_open_calls = 0
        self._last_failure_time = None
        
        logger.info(f"Circuit breaker {self._name} manually reset")
    
    def get_stats(self) -> CircuitBreakerStats:
        """Get circuit breaker statistics."""
        self._stats.current_state = self._state
        return self._stats
    
    def get_metrics(self) -> Dict[str, Any]:
        """Get circuit breaker metrics for monitoring."""
        success_rate = 0.0
        if self._stats.total_calls > 0:
            success_rate = (
                self._stats.successful_calls / self._stats.total_calls * 100
            )
        
        return {
            'name': self._name,
            'state': self._state.value,
            'state_numeric': self._state_to_numeric(),
            'failure_count': self._failure_count,
            'total_calls': self._stats.total_calls,
            'successful_calls': self._stats.successful_calls,
            'failed_calls': self._stats.failed_calls,
            'rejected_calls': self._stats.rejected_calls,
            'success_rate': success_rate,
            'last_failure_time': self._stats.last_failure_time,
            'last_success_time': self._stats.last_success_time
        }
    
    def _state_to_numeric(self) -> int:
        """Convert state to numeric value for metrics."""
        return {
            CircuitState.CLOSED: 0,
            CircuitState.OPEN: 1,
            CircuitState.HALF_OPEN: 2
        }[self._state]


class CircuitBreakerOpenError(Exception):
    """Raised when circuit breaker is open."""
    pass


class CircuitBreakerGroup:
    """Manages a group of circuit breakers."""
    
    def __init__(self):
        """Initialize the circuit breaker group."""
        self._breakers: Dict[str, CircuitBreaker] = {}
    
    def add(self, name: str, breaker: CircuitBreaker) -> None:
        """Add a circuit breaker to the group."""
        self._breakers[name] = breaker
    
    def get(self, name: str) -> Optional[CircuitBreaker]:
        """Get a circuit breaker by name."""
        return self._breakers.get(name)
    
    def reset_all(self) -> None:
        """Reset all circuit breakers."""
        for breaker in self._breakers.values():
            breaker.reset()
    
    def get_all_metrics(self) -> Dict[str, Any]:
        """Get metrics for all circuit breakers."""
        return {
            name: breaker.get_metrics()
            for name, breaker in self._breakers.items()
        }