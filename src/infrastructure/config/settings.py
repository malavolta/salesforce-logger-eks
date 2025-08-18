"""
Infrastructure settings and configuration.

Provides centralized configuration management for all infrastructure components.
"""

import os
from typing import Optional, Dict, Any
from dataclasses import dataclass, field
from enum import Enum

import yaml
from pydantic import BaseSettings, Field, PostgresDsn, validator


class Environment(Enum):
    """Application environments."""
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


class DatabaseSettings(BaseSettings):
    """Database configuration settings."""
    
    dsn: Optional[PostgresDsn] = Field(None, env="DATABASE_DSN")
    host: str = Field("localhost", env="DATABASE_HOST")
    port: int = Field(5432, env="DATABASE_PORT")
    name: str = Field("salesforce_logs", env="DATABASE_NAME")
    user: str = Field("postgres", env="DATABASE_USER")
    password: str = Field(..., env="DATABASE_PASSWORD")
    
    min_pool_size: int = Field(10, env="DATABASE_MIN_POOL")
    max_pool_size: int = Field(20, env="DATABASE_MAX_POOL")
    max_queries: int = Field(50000, env="DATABASE_MAX_QUERIES")
    max_inactive_connection_lifetime: float = Field(300.0, env="DATABASE_MAX_INACTIVE")
    command_timeout: float = Field(60.0, env="DATABASE_COMMAND_TIMEOUT")
    
    ssl: str = Field("prefer", env="DATABASE_SSL")
    echo: bool = Field(False, env="DATABASE_ECHO")
    
    class Config:
        env_prefix = "DB_"
        case_sensitive = False
    
    @validator("dsn", pre=True)
    def assemble_dsn(cls, v, values):
        if v:
            return v
        return PostgresDsn.build(
            scheme="postgresql",
            user=values.get("user"),
            password=values.get("password"),
            host=values.get("host"),
            port=str(values.get("port")),
            path=f"/{values.get('name')}"
        )


class SalesforceSettings(BaseSettings):
    """Salesforce configuration settings."""
    
    username: str = Field(..., env="SALESFORCE_USERNAME")
    password: str = Field(..., env="SALESFORCE_PASSWORD")
    security_token: str = Field(..., env="SALESFORCE_TOKEN")
    domain: str = Field("login.salesforce.com", env="SALESFORCE_DOMAIN")
    
    client_id: Optional[str] = Field(None, env="SALESFORCE_CLIENT_ID")
    client_secret: Optional[str] = Field(None, env="SALESFORCE_CLIENT_SECRET")
    
    login_url: str = Field("https://login.salesforce.com", env="SALESFORCE_LOGIN_URL")
    api_version: str = Field("v58.0", env="SALESFORCE_API_VERSION")
    
    rate_limit: int = Field(15000, env="SALESFORCE_RATE_LIMIT")
    burst_size: int = Field(100, env="SALESFORCE_BURST_SIZE")
    timeout: int = Field(30, env="SALESFORCE_TIMEOUT")
    max_connections: int = Field(100, env="SALESFORCE_MAX_CONNECTIONS")
    
    class Config:
        env_prefix = "SF_"
        case_sensitive = False


class MetricsSettings(BaseSettings):
    """Metrics configuration settings."""
    
    enabled: bool = Field(True, env="METRICS_ENABLED")
    namespace: str = Field("salesforce_logs", env="METRICS_NAMESPACE")
    port: int = Field(9090, env="METRICS_PORT")
    path: str = Field("/metrics", env="METRICS_PATH")
    
    push_gateway_url: Optional[str] = Field(None, env="METRICS_PUSH_GATEWAY")
    push_interval: int = Field(60, env="METRICS_PUSH_INTERVAL")
    
    class Config:
        case_sensitive = False


class CircuitBreakerSettings(BaseSettings):
    """Circuit breaker configuration settings."""
    
    failure_threshold: int = Field(5, env="CIRCUIT_FAILURE_THRESHOLD")
    recovery_timeout: int = Field(60, env="CIRCUIT_RECOVERY_TIMEOUT")
    half_open_max_calls: int = Field(1, env="CIRCUIT_HALF_OPEN_MAX")
    
    class Config:
        env_prefix = "CIRCUIT_"
        case_sensitive = False


class RetrySettings(BaseSettings):
    """Retry policy configuration settings."""
    
    max_attempts: int = Field(3, env="RETRY_MAX_ATTEMPTS")
    backoff_base: float = Field(2.0, env="RETRY_BACKOFF_BASE")
    backoff_multiplier: float = Field(1.0, env="RETRY_BACKOFF_MULTIPLIER")
    max_delay: float = Field(30.0, env="RETRY_MAX_DELAY")
    jitter: bool = Field(True, env="RETRY_JITTER")
    
    class Config:
        env_prefix = "RETRY_"
        case_sensitive = False


class LoggingSettings(BaseSettings):
    """Logging configuration settings."""
    
    level: str = Field("INFO", env="LOG_LEVEL")
    format: str = Field(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        env="LOG_FORMAT"
    )
    
    file_enabled: bool = Field(False, env="LOG_FILE_ENABLED")
    file_path: str = Field("/var/log/salesforce-logs/app.log", env="LOG_FILE_PATH")
    file_rotation: str = Field("midnight", env="LOG_FILE_ROTATION")
    file_retention: int = Field(30, env="LOG_FILE_RETENTION")
    
    json_enabled: bool = Field(True, env="LOG_JSON_ENABLED")
    
    class Config:
        env_prefix = "LOG_"
        case_sensitive = False


class KubernetesSettings(BaseSettings):
    """Kubernetes-specific settings."""
    
    namespace: str = Field("default", env="K8S_NAMESPACE")
    pod_name: str = Field("", env="K8S_POD_NAME")
    pod_ip: str = Field("", env="K8S_POD_IP")
    node_name: str = Field("", env="K8S_NODE_NAME")
    
    health_check_enabled: bool = Field(True, env="K8S_HEALTH_CHECK_ENABLED")
    health_check_port: int = Field(8080, env="K8S_HEALTH_CHECK_PORT")
    
    graceful_shutdown_timeout: int = Field(30, env="K8S_GRACEFUL_SHUTDOWN")
    
    class Config:
        env_prefix = "K8S_"
        case_sensitive = False


class Settings(BaseSettings):
    """Main application settings."""
    
    environment: Environment = Field(Environment.PRODUCTION, env="ENVIRONMENT")
    debug: bool = Field(False, env="DEBUG")
    
    # Component settings
    database: DatabaseSettings = DatabaseSettings()
    salesforce: SalesforceSettings = SalesforceSettings()
    metrics: MetricsSettings = MetricsSettings()
    circuit_breaker: CircuitBreakerSettings = CircuitBreakerSettings()
    retry: RetrySettings = RetrySettings()
    logging: LoggingSettings = LoggingSettings()
    kubernetes: KubernetesSettings = KubernetesSettings()
    
    # Application settings
    batch_size: int = Field(1000, env="BATCH_SIZE")
    processing_timeout: int = Field(3600, env="PROCESSING_TIMEOUT")
    retention_days: int = Field(90, env="RETENTION_DAYS")
    
    # Feature flags
    enable_auto_retry: bool = Field(True, env="ENABLE_AUTO_RETRY")
    enable_parallel_processing: bool = Field(True, env="ENABLE_PARALLEL")
    enable_compression: bool = Field(True, env="ENABLE_COMPRESSION")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
    
    @classmethod
    def from_yaml(cls, path: str) -> "Settings":
        """Load settings from YAML file."""
        with open(path, 'r') as f:
            data = yaml.safe_load(f)
        return cls(**data)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert settings to dictionary."""
        return self.dict(exclude_unset=True)
    
    def validate_settings(self) -> bool:
        """Validate all settings."""
        # Check database connection
        if not self.database.dsn and not (
            self.database.host and 
            self.database.user and 
            self.database.password
        ):
            raise ValueError("Database configuration incomplete")
        
        # Check Salesforce credentials
        if not (
            self.salesforce.username and
            self.salesforce.password and
            self.salesforce.security_token
        ):
            raise ValueError("Salesforce credentials incomplete")
        
        return True


# Global settings instance
_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Get the global settings instance."""
    global _settings
    
    if _settings is None:
        _settings = Settings()
        _settings.validate_settings()
    
    return _settings


def load_settings(
    config_path: Optional[str] = None,
    environment: Optional[str] = None
) -> Settings:
    """
    Load settings from file or environment.
    
    Args:
        config_path: Path to configuration file
        environment: Environment name to load
        
    Returns:
        Loaded settings
    """
    global _settings
    
    if config_path and os.path.exists(config_path):
        _settings = Settings.from_yaml(config_path)
    else:
        _settings = Settings()
    
    # Override with environment-specific settings
    if environment:
        _settings.environment = Environment(environment)
        env_config = f"config/{environment}.yaml"
        if os.path.exists(env_config):
            env_settings = Settings.from_yaml(env_config)
            _settings = Settings(**{**_settings.to_dict(), **env_settings.to_dict()})
    
    _settings.validate_settings()
    return _settings


def reload_settings() -> Settings:
    """Reload settings from environment."""
    global _settings
    _settings = Settings()
    _settings.validate_settings()
    return _settings