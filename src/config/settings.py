import os
import sys
from pydantic_settings import BaseSettings
from pydantic import Field, validator, ValidationError
from typing import Optional
import structlog

class Settings(BaseSettings):
    # Application Mode
    test_mode: bool = Field(default=False)
    
    # Salesforce Configuration
    sf_username: Optional[str] = Field(default=None)
    sf_password: Optional[str] = Field(default=None)
    sf_token: Optional[str] = Field(default=None)
    sf_domain: str = Field(default="test")
    
    # Database Configuration - Optimized for high-performance workloads
    db_host: str = Field(default="postgres")
    db_port: int = Field(default=5432)
    db_name: str = Field(default="salesforce_logs")
    db_user: str = Field(default="sfladmin")
    db_password: str = Field(...)
    
    # Optimized connection pool settings
    db_pool_min: int = Field(default=5)  # Increased minimum
    db_pool_max: int = Field(default=50)  # Increased maximum
    db_command_timeout: int = Field(default=300)  # 5 minutes
    db_max_inactive_connection_lifetime: float = Field(default=600.0)  # 10 minutes
    
    # Query performance settings
    db_work_mem: str = Field(default="64MB")
    db_maintenance_work_mem: str = Field(default="256MB")
    db_effective_cache_size: str = Field(default="2GB")
    db_random_page_cost: float = Field(default=1.1)  # SSD optimization
    
    # Connection monitoring settings
    db_health_check_interval: int = Field(default=30)  # seconds
    db_slow_query_threshold: float = Field(default=5.0)  # seconds
    
    # Application Configuration - Performance optimized
    log_level: str = Field(default="INFO")
    collection_interval: int = Field(default=300)
    
    # Batch processing optimization
    batch_size: int = Field(default=1000)  # Increased for better performance
    max_batch_size: int = Field(default=10000)  # Maximum batch size
    copy_batch_threshold: int = Field(default=5000)  # Use COPY for large batches
    
    # Retry and error handling
    max_retries: int = Field(default=3)
    retry_delay: int = Field(default=5)
    exponential_backoff: bool = Field(default=True)
    
    # Performance monitoring
    enable_query_logging: bool = Field(default=False)
    enable_performance_metrics: bool = Field(default=True)
    metrics_cache_ttl: int = Field(default=60)  # seconds
    
    # Circuit Breaker
    circuit_breaker_threshold: int = Field(default=5)
    circuit_breaker_timeout: int = Field(default=60)
    
    # Monitoring
    metrics_port: int = Field(default=8000)
    enable_tracing: bool = Field(default=False)
    
    # Security Configuration
    enable_ssl: bool = Field(default=False)
    ssl_cert_path: Optional[str] = Field(default=None)
    ssl_key_path: Optional[str] = Field(default=None)
    
    # New database environment variables for Docker
    postgres_db: str = Field(default="salesforce_logs")
    postgres_user: str = Field(default="sfadmin")
    postgres_password: str = Field(...)
    
    # Grafana Configuration
    grafana_admin_user: str = Field(default="admin")
    grafana_admin_password: str = Field(...)
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"  # Ignore additional fields
    
    @validator('db_password', 'postgres_password', 'grafana_admin_password')
    def validate_password_strength(cls, v):
        """Validate password strength for critical services"""
        if not v:
            raise ValueError("Password cannot be empty")
        if len(v) < 8:
            raise ValueError("Password must be at least 8 characters long")
        if v.lower() in ['password', 'admin', '123456', 'qwerty', 'password123']:
            raise ValueError("Password is too weak - avoid common passwords")
        return v
    
    @validator('db_pool_min', 'db_pool_max')
    def validate_pool_sizes(cls, v, values):
        """Validate connection pool sizes"""
        if v < 1:
            raise ValueError("Pool size must be at least 1")
        if v > 100:
            raise ValueError("Pool size should not exceed 100 for stability")
        return v
    
    @validator('batch_size', 'max_batch_size')
    def validate_batch_sizes(cls, v):
        """Validate batch processing sizes"""
        if v < 1:
            raise ValueError("Batch size must be at least 1")
        if v > 50000:
            raise ValueError("Batch size should not exceed 50,000 for memory efficiency")
        return v
    
    @validator('sf_username')
    def validate_sf_username(cls, v):
        """Validate Salesforce username format"""
        if v and '@' not in v:
            raise ValueError("Salesforce username must be a valid email address")
        return v
    
    @validator('sf_domain')
    def validate_sf_domain(cls, v):
        """Validate Salesforce domain"""
        valid_domains = ['login', 'test']
        if v not in valid_domains:
            raise ValueError(f"SF_DOMAIN must be one of: {valid_domains}")
        return v
    
    @validator('metrics_port', 'db_port')
    def validate_port_range(cls, v):
        """Validate port numbers are in valid range"""
        if not (1 <= v <= 65535):
            raise ValueError("Port must be between 1 and 65535")
        return v
    
    @validator('collection_interval', 'batch_size', 'max_retries')
    def validate_positive_integers(cls, v):
        """Validate positive integers"""
        if v <= 0:
            raise ValueError("Value must be positive")
        return v
    
    def validate_required_env_vars(self):
        """Validate required environment variables are set properly"""
        logger = structlog.get_logger()
        
        # Critical environment variables that must be set in production
        critical_vars = []
        
        if not self.test_mode:
            # In production mode, these are required
            if not self.sf_username:
                critical_vars.append("SF_USERNAME")
            if not self.sf_password:
                critical_vars.append("SF_PASSWORD")
            if not self.sf_token:
                critical_vars.append("SF_TOKEN")
        
        # Always required regardless of mode
        if not self.postgres_password:
            critical_vars.append("POSTGRES_PASSWORD")
        if not self.grafana_admin_password:
            critical_vars.append("GRAFANA_ADMIN_PASSWORD")
        
        if critical_vars:
            error_msg = f"Critical environment variables not set: {', '.join(critical_vars)}"
            logger.error("Configuration validation failed", missing_vars=critical_vars)
            raise ValueError(error_msg)
        
        # SSL validation
        if self.enable_ssl:
            if not self.ssl_cert_path or not self.ssl_key_path:
                raise ValueError("SSL enabled but SSL_CERT_PATH or SSL_KEY_PATH not specified")
            if not os.path.exists(self.ssl_cert_path):
                raise ValueError(f"SSL certificate file not found: {self.ssl_cert_path}")
            if not os.path.exists(self.ssl_key_path):
                raise ValueError(f"SSL key file not found: {self.ssl_key_path}")
        
        # Database pool validation
        if self.db_pool_min > self.db_pool_max:
            raise ValueError("db_pool_min cannot be greater than db_pool_max")
        
        # Batch size validation
        if self.batch_size > self.max_batch_size:
            raise ValueError("batch_size cannot be greater than max_batch_size")
        
        logger.info(
            "Configuration validation passed", 
            test_mode=self.test_mode,
            db_pool_config={"min": self.db_pool_min, "max": self.db_pool_max},
            batch_config={"size": self.batch_size, "max_size": self.max_batch_size},
            performance_optimizations={
                "query_logging": self.enable_query_logging,
                "performance_metrics": self.enable_performance_metrics,
                "metrics_cache_ttl": self.metrics_cache_ttl
            }
        )


def create_settings() -> Settings:
    """Create and validate settings with proper error handling"""
    try:
        settings = Settings()
        settings.validate_required_env_vars()
        
        # Log performance optimizations being used
        logger = structlog.get_logger()
        logger.info(
            "Performance-optimized configuration loaded",
            database_optimizations={
                "connection_pool": {"min": settings.db_pool_min, "max": settings.db_pool_max},
                "query_timeout": settings.db_command_timeout,
                "work_mem": settings.db_work_mem,
                "maintenance_work_mem": settings.db_maintenance_work_mem,
                "effective_cache_size": settings.db_effective_cache_size
            },
            batch_processing={
                "batch_size": settings.batch_size,
                "max_batch_size": settings.max_batch_size,
                "copy_threshold": settings.copy_batch_threshold
            },
            monitoring={
                "query_logging": settings.enable_query_logging,
                "performance_metrics": settings.enable_performance_metrics
            }
        )
        
        return settings
    except ValidationError as e:
        print(f"Configuration validation error: {e}", file=sys.stderr)
        sys.exit(1)
    except ValueError as e:
        print(f"Environment validation error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"Unexpected configuration error: {e}", file=sys.stderr)
        sys.exit(1)


settings = create_settings()