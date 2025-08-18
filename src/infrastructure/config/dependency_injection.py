"""
Dependency injection container configuration.

Configures all dependencies for the SalesforceLogs application using
the dependency-injector library.
"""

import os
import logging
from typing import Optional

from dependency_injector import containers, providers
from dependency_injector.wiring import Provide, inject

from src.infrastructure.persistence.postgres import (
    PostgresConnectionManager,
    PostgresEventLogRepository,
    PostgresApiCallRepository,
    PostgresProcessingRunRepository
)
from src.infrastructure.adapters.salesforce import (
    SalesforceApiAdapter,
    SalesforceAuthManager,
    SalesforceRateLimiter
)
from src.infrastructure.adapters.prometheus import PrometheusMetricsAdapter
from src.infrastructure.external.circuit_breaker import CircuitBreaker
from src.infrastructure.external.retry_policy import RetryPolicy, exponential_backoff

from src.application.services import (
    EventOrchestrator,
    NotificationService
)
from src.application.use_cases.commands import (
    CollectEventLogsCommand,
    ProcessApiCallsCommand
)
from src.application.use_cases.queries import (
    GetEventLogsQuery,
    GetMetricsQuery
)

from src.domain.services import (
    LogProcessor,
    MetricsCalculator,
    Validator
)

logger = logging.getLogger(__name__)


class DatabaseContainer(containers.DeclarativeContainer):
    """Database dependencies container."""
    
    config = providers.Configuration()
    
    connection_manager = providers.Singleton(
        PostgresConnectionManager,
        dsn=config.database.dsn,
        host=config.database.host,
        port=config.database.port,
        database=config.database.name,
        user=config.database.user,
        password=config.database.password,
        min_pool_size=config.database.min_pool_size,
        max_pool_size=config.database.max_pool_size,
        ssl=config.database.ssl
    )
    
    event_log_repository = providers.Factory(
        PostgresEventLogRepository,
        connection_manager=connection_manager
    )
    
    api_call_repository = providers.Factory(
        PostgresApiCallRepository,
        connection_manager=connection_manager
    )
    
    processing_run_repository = providers.Factory(
        PostgresProcessingRunRepository,
        connection_manager=connection_manager
    )


class SalesforceContainer(containers.DeclarativeContainer):
    """Salesforce dependencies container."""
    
    config = providers.Configuration()
    
    auth_manager = providers.Singleton(
        SalesforceAuthManager,
        login_url=config.salesforce.login_url,
        api_version=config.salesforce.api_version
    )
    
    rate_limiter = providers.Singleton(
        SalesforceRateLimiter,
        calls_per_hour=config.salesforce.rate_limit,
        burst_size=config.salesforce.burst_size
    )
    
    circuit_breaker = providers.Singleton(
        CircuitBreaker,
        failure_threshold=config.circuit_breaker.failure_threshold,
        recovery_timeout=config.circuit_breaker.recovery_timeout,
        name="salesforce_api"
    )
    
    retry_policy = providers.Singleton(
        RetryPolicy,
        max_attempts=config.retry.max_attempts,
        backoff_strategy=providers.Factory(
            exponential_backoff,
            base=config.retry.backoff_base,
            max_delay=config.retry.max_delay
        )
    )
    
    api_adapter = providers.Singleton(
        SalesforceApiAdapter,
        auth_manager=auth_manager,
        rate_limiter=rate_limiter,
        circuit_breaker=circuit_breaker,
        retry_policy=retry_policy,
        timeout=config.salesforce.timeout,
        max_connections=config.salesforce.max_connections
    )


class MetricsContainer(containers.DeclarativeContainer):
    """Metrics dependencies container."""
    
    config = providers.Configuration()
    
    prometheus_adapter = providers.Singleton(
        PrometheusMetricsAdapter,
        namespace=config.metrics.namespace
    )


class DomainContainer(containers.DeclarativeContainer):
    """Domain services container."""
    
    config = providers.Configuration()
    database = providers.DependenciesContainer()
    
    log_processor = providers.Factory(
        LogProcessor,
        api_call_repository=database.api_call_repository
    )
    
    metrics_calculator = providers.Factory(
        MetricsCalculator,
        api_call_repository=database.api_call_repository,
        event_log_repository=database.event_log_repository
    )
    
    validator = providers.Factory(
        Validator
    )


class ApplicationContainer(containers.DeclarativeContainer):
    """Application services container."""
    
    config = providers.Configuration()
    database = providers.DependenciesContainer()
    salesforce = providers.DependenciesContainer()
    metrics = providers.DependenciesContainer()
    domain = providers.DependenciesContainer()
    
    event_orchestrator = providers.Singleton(
        EventOrchestrator,
        event_log_repository=database.event_log_repository,
        processing_run_repository=database.processing_run_repository,
        salesforce_port=salesforce.api_adapter,
        metrics_port=metrics.prometheus_adapter,
        log_processor=domain.log_processor
    )
    
    notification_service = providers.Singleton(
        NotificationService,
        metrics_port=metrics.prometheus_adapter
    )
    
    collect_event_logs_command = providers.Factory(
        CollectEventLogsCommand,
        event_log_repository=database.event_log_repository,
        salesforce_port=salesforce.api_adapter,
        event_orchestrator=event_orchestrator
    )
    
    process_api_calls_command = providers.Factory(
        ProcessApiCallsCommand,
        event_log_repository=database.event_log_repository,
        api_call_repository=database.api_call_repository,
        log_processor=domain.log_processor,
        metrics_port=metrics.prometheus_adapter
    )
    
    get_event_logs_query = providers.Factory(
        GetEventLogsQuery,
        event_log_repository=database.event_log_repository
    )
    
    get_metrics_query = providers.Factory(
        GetMetricsQuery,
        metrics_calculator=domain.metrics_calculator,
        metrics_port=metrics.prometheus_adapter
    )


class Container(containers.DeclarativeContainer):
    """Main dependency injection container."""
    
    config = providers.Configuration()
    
    # Load configuration from environment or file
    config.database.dsn.from_env("DATABASE_DSN", required=False)
    config.database.host.from_env("DATABASE_HOST", default="localhost")
    config.database.port.from_env("DATABASE_PORT", as_=int, default=5432)
    config.database.name.from_env("DATABASE_NAME", default="salesforce_logs")
    config.database.user.from_env("DATABASE_USER", default="postgres")
    config.database.password.from_env("DATABASE_PASSWORD", required=True)
    config.database.min_pool_size.from_env("DATABASE_MIN_POOL", as_=int, default=10)
    config.database.max_pool_size.from_env("DATABASE_MAX_POOL", as_=int, default=20)
    config.database.ssl.from_env("DATABASE_SSL", default="prefer")
    
    config.salesforce.login_url.from_env("SALESFORCE_LOGIN_URL", default="https://login.salesforce.com")
    config.salesforce.api_version.from_env("SALESFORCE_API_VERSION", default="v58.0")
    config.salesforce.rate_limit.from_env("SALESFORCE_RATE_LIMIT", as_=int, default=15000)
    config.salesforce.burst_size.from_env("SALESFORCE_BURST_SIZE", as_=int, default=100)
    config.salesforce.timeout.from_env("SALESFORCE_TIMEOUT", as_=int, default=30)
    config.salesforce.max_connections.from_env("SALESFORCE_MAX_CONNECTIONS", as_=int, default=100)
    
    config.circuit_breaker.failure_threshold.from_env("CIRCUIT_FAILURE_THRESHOLD", as_=int, default=5)
    config.circuit_breaker.recovery_timeout.from_env("CIRCUIT_RECOVERY_TIMEOUT", as_=int, default=60)
    
    config.retry.max_attempts.from_env("RETRY_MAX_ATTEMPTS", as_=int, default=3)
    config.retry.backoff_base.from_env("RETRY_BACKOFF_BASE", as_=float, default=2.0)
    config.retry.max_delay.from_env("RETRY_MAX_DELAY", as_=float, default=30.0)
    
    config.metrics.namespace.from_env("METRICS_NAMESPACE", default="salesforce_logs")
    
    # Sub-containers
    database = providers.Container(
        DatabaseContainer,
        config=config
    )
    
    salesforce = providers.Container(
        SalesforceContainer,
        config=config
    )
    
    metrics = providers.Container(
        MetricsContainer,
        config=config
    )
    
    domain = providers.Container(
        DomainContainer,
        config=config,
        database=database
    )
    
    application = providers.Container(
        ApplicationContainer,
        config=config,
        database=database,
        salesforce=salesforce,
        metrics=metrics,
        domain=domain
    )


# Global container instance
container = Container()


async def initialize_container(
    config_path: Optional[str] = None,
    environment: str = "production"
) -> Container:
    """
    Initialize the dependency injection container.
    
    Args:
        config_path: Optional path to configuration file
        environment: Environment name (production, staging, development)
        
    Returns:
        Initialized container
    """
    # Load configuration from file if provided
    if config_path and os.path.exists(config_path):
        container.config.from_yaml(config_path)
    
    # Override with environment-specific settings
    env_config_path = f"config/{environment}.yaml"
    if os.path.exists(env_config_path):
        container.config.from_yaml(env_config_path)
    
    # Initialize database connection
    db_manager = container.database.connection_manager()
    await db_manager.initialize()
    
    # Create database tables
    await db_manager.create_tables()
    
    logger.info(f"Dependency injection container initialized for {environment}")
    
    return container


async def shutdown_container() -> None:
    """Shutdown and cleanup container resources."""
    # Close database connections
    db_manager = container.database.connection_manager()
    await db_manager.close()
    
    # Close Salesforce adapter
    sf_adapter = container.salesforce.api_adapter()
    await sf_adapter.close()
    
    logger.info("Dependency injection container shut down")


def get_container() -> Container:
    """Get the global container instance."""
    return container