"""
Retry policy implementation with various backoff strategies.

Provides configurable retry logic for handling transient failures.
"""

import asyncio
import random
import logging
from typing import Any, Callable, Optional, Union, Type, List
from datetime import datetime, timedelta
from dataclasses import dataclass
from functools import wraps

logger = logging.getLogger(__name__)


@dataclass
class RetryStats:
    """Retry statistics."""
    total_attempts: int = 0
    successful_attempts: int = 0
    failed_attempts: int = 0
    total_retry_time: float = 0.0
    last_attempt_time: Optional[datetime] = None
    last_error: Optional[Exception] = None


class RetryPolicy:
    """
    Configurable retry policy for handling transient failures.
    
    Supports various backoff strategies and retry conditions.
    """
    
    def __init__(
        self,
        max_attempts: int = 3,
        backoff_strategy: Optional[Callable] = None,
        retry_on: Optional[Union[Type[Exception], List[Type[Exception]]]] = None,
        retry_condition: Optional[Callable[[Exception], bool]] = None,
        on_retry: Optional[Callable[[int, Exception], None]] = None,
        timeout: Optional[float] = None
    ):
        """
        Initialize retry policy.
        
        Args:
            max_attempts: Maximum number of retry attempts
            backoff_strategy: Function to calculate delay between retries
            retry_on: Exception types to retry on
            retry_condition: Custom condition to determine if retry should occur
            on_retry: Callback executed on each retry
            timeout: Maximum total time for all retries
        """
        self._max_attempts = max_attempts
        self._backoff_strategy = backoff_strategy or exponential_backoff()
        self._retry_on = retry_on or Exception
        self._retry_condition = retry_condition
        self._on_retry = on_retry
        self._timeout = timeout
        
        self._stats = RetryStats()
        
        # Normalize retry_on to a tuple
        if not isinstance(self._retry_on, (tuple, list)):
            self._retry_on = (self._retry_on,)
    
    async def execute(
        self,
        func: Union[Callable, Coroutine],
        *args,
        **kwargs
    ) -> Any:
        """
        Execute a function with retry logic.
        
        Args:
            func: Function or coroutine to execute
            *args: Function arguments
            **kwargs: Function keyword arguments
            
        Returns:
            Function result
            
        Raises:
            Last exception if all retries fail
        """
        start_time = asyncio.get_event_loop().time()
        last_exception = None
        
        for attempt in range(1, self._max_attempts + 1):
            self._stats.total_attempts += 1
            self._stats.last_attempt_time = datetime.utcnow()
            
            try:
                # Check timeout
                if self._timeout:
                    elapsed = asyncio.get_event_loop().time() - start_time
                    if elapsed >= self._timeout:
                        raise TimeoutError(f"Retry timeout after {elapsed:.2f}s")
                
                # Execute function
                if asyncio.iscoroutinefunction(func):
                    result = await func(*args, **kwargs)
                elif asyncio.iscoroutine(func):
                    result = await func
                else:
                    result = func(*args, **kwargs)
                
                self._stats.successful_attempts += 1
                return result
                
            except Exception as e:
                last_exception = e
                self._stats.last_error = e
                
                # Check if we should retry
                if not self._should_retry(e, attempt):
                    self._stats.failed_attempts += 1
                    raise
                
                # Calculate delay
                delay = self._backoff_strategy(attempt)
                
                # Check timeout with delay
                if self._timeout:
                    elapsed = asyncio.get_event_loop().time() - start_time
                    if elapsed + delay >= self._timeout:
                        self._stats.failed_attempts += 1
                        raise TimeoutError(f"Retry timeout would exceed {self._timeout}s")
                
                # Execute callback
                if self._on_retry:
                    try:
                        self._on_retry(attempt, e)
                    except Exception as callback_error:
                        logger.error(f"Retry callback error: {callback_error}")
                
                # Log retry
                logger.warning(
                    f"Retry attempt {attempt}/{self._max_attempts} after {delay:.2f}s. "
                    f"Error: {e}"
                )
                
                # Wait before retry
                await asyncio.sleep(delay)
                self._stats.total_retry_time += delay
        
        # All retries exhausted
        self._stats.failed_attempts += 1
        raise last_exception
    
    def _should_retry(self, exception: Exception, attempt: int) -> bool:
        """Determine if retry should occur."""
        # Check if we have attempts left
        if attempt >= self._max_attempts:
            return False
        
        # Check exception type
        if not isinstance(exception, self._retry_on):
            return False
        
        # Check custom condition
        if self._retry_condition:
            return self._retry_condition(exception)
        
        return True
    
    def get_stats(self) -> RetryStats:
        """Get retry statistics."""
        return self._stats
    
    def reset_stats(self) -> None:
        """Reset retry statistics."""
        self._stats = RetryStats()


def exponential_backoff(
    base: float = 2.0,
    multiplier: float = 1.0,
    max_delay: float = 60.0,
    jitter: bool = True
) -> Callable[[int], float]:
    """
    Create exponential backoff strategy.
    
    Args:
        base: Base for exponential calculation
        multiplier: Multiplier for delay
        max_delay: Maximum delay between retries
        jitter: Add random jitter to prevent thundering herd
        
    Returns:
        Backoff function
    """
    def backoff(attempt: int) -> float:
        delay = min(multiplier * (base ** (attempt - 1)), max_delay)
        
        if jitter:
            # Add random jitter (0-25% of delay)
            delay *= (1 + random.random() * 0.25)
        
        return delay
    
    return backoff


def linear_backoff(
    delay: float = 1.0,
    max_delay: float = 60.0
) -> Callable[[int], float]:
    """
    Create linear backoff strategy.
    
    Args:
        delay: Fixed delay between retries
        max_delay: Maximum delay
        
    Returns:
        Backoff function
    """
    def backoff(attempt: int) -> float:
        return min(delay * attempt, max_delay)
    
    return backoff


def fibonacci_backoff(
    multiplier: float = 1.0,
    max_delay: float = 60.0
) -> Callable[[int], float]:
    """
    Create Fibonacci backoff strategy.
    
    Args:
        multiplier: Multiplier for delay
        max_delay: Maximum delay
        
    Returns:
        Backoff function
    """
    def backoff(attempt: int) -> float:
        fib = [1, 1]
        for _ in range(attempt - 1):
            fib.append(fib[-1] + fib[-2])
        
        delay = min(multiplier * fib[attempt - 1], max_delay)
        return delay
    
    return backoff


def no_backoff() -> Callable[[int], float]:
    """No delay between retries."""
    return lambda attempt: 0.0


class RetryDecorator:
    """Decorator for applying retry logic to functions."""
    
    def __init__(
        self,
        max_attempts: int = 3,
        backoff_strategy: Optional[Callable] = None,
        retry_on: Optional[Union[Type[Exception], List[Type[Exception]]]] = None
    ):
        """
        Initialize retry decorator.
        
        Args:
            max_attempts: Maximum retry attempts
            backoff_strategy: Backoff strategy function
            retry_on: Exception types to retry on
        """
        self._policy = RetryPolicy(
            max_attempts=max_attempts,
            backoff_strategy=backoff_strategy,
            retry_on=retry_on
        )
    
    def __call__(self, func: Callable) -> Callable:
        """Apply retry logic to function."""
        if asyncio.iscoroutinefunction(func):
            @wraps(func)
            async def async_wrapper(*args, **kwargs):
                return await self._policy.execute(func, *args, **kwargs)
            return async_wrapper
        else:
            @wraps(func)
            def sync_wrapper(*args, **kwargs):
                # Run async retry in sync context
                loop = asyncio.get_event_loop()
                return loop.run_until_complete(
                    self._policy.execute(func, *args, **kwargs)
                )
            return sync_wrapper


# Convenience decorators
def retry(
    max_attempts: int = 3,
    backoff: Optional[Callable] = None,
    exceptions: Optional[Union[Type[Exception], List[Type[Exception]]]] = None
) -> Callable:
    """
    Convenience decorator for retry logic.
    
    Args:
        max_attempts: Maximum retry attempts
        backoff: Backoff strategy
        exceptions: Exceptions to retry on
        
    Returns:
        Decorator function
    """
    return RetryDecorator(
        max_attempts=max_attempts,
        backoff_strategy=backoff,
        retry_on=exceptions
    )


class RetryManager:
    """Manages multiple retry policies."""
    
    def __init__(self):
        """Initialize retry manager."""
        self._policies: Dict[str, RetryPolicy] = {}
    
    def register(self, name: str, policy: RetryPolicy) -> None:
        """Register a retry policy."""
        self._policies[name] = policy
    
    def get(self, name: str) -> Optional[RetryPolicy]:
        """Get a retry policy by name."""
        return self._policies.get(name)
    
    def create_default_policies(self) -> None:
        """Create default retry policies."""
        # Fast retry for quick operations
        self.register('fast', RetryPolicy(
            max_attempts=3,
            backoff_strategy=exponential_backoff(base=1.5, max_delay=5),
            timeout=10
        ))
        
        # Standard retry for normal operations
        self.register('standard', RetryPolicy(
            max_attempts=5,
            backoff_strategy=exponential_backoff(base=2, max_delay=30),
            timeout=60
        ))
        
        # Aggressive retry for critical operations
        self.register('aggressive', RetryPolicy(
            max_attempts=10,
            backoff_strategy=exponential_backoff(base=2, max_delay=60),
            timeout=300
        ))
        
        # No retry
        self.register('none', RetryPolicy(max_attempts=1))