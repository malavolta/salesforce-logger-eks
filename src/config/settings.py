import os
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional

class Settings(BaseSettings):
    # Application Mode
    test_mode: bool = Field(default=False, env="TEST_MODE")
    
    # Salesforce Configuration
    sf_username: Optional[str] = Field(default=None, env="SF_USERNAME")
    sf_password: Optional[str] = Field(default=None, env="SF_PASSWORD")
    sf_token: Optional[str] = Field(default=None, env="SF_TOKEN")
    sf_domain: str = Field(default="test", env="SF_DOMAIN")
    
    # Database Configuration
    db_host: str = Field(default="postgres", env="DB_HOST")
    db_port: int = Field(default=5432, env="DB_PORT")
    db_name: str = Field(default="salesforce_logs", env="DB_NAME")
    db_user: str = Field(default="sfadmin", env="DB_USER")
    db_password: str = Field(..., env="DB_PASSWORD")
    db_pool_min: int = Field(default=2, env="DB_POOL_MIN")
    db_pool_max: int = Field(default=10, env="DB_POOL_MAX")
    
    # Application Configuration
    log_level: str = Field(default="INFO", env="LOG_LEVEL")
    collection_interval: int = Field(default=300, env="COLLECTION_INTERVAL")
    batch_size: int = Field(default=100, env="BATCH_SIZE")
    max_retries: int = Field(default=3, env="MAX_RETRIES")
    retry_delay: int = Field(default=5, env="RETRY_DELAY")
    
    # Circuit Breaker
    circuit_breaker_threshold: int = Field(default=5, env="CIRCUIT_BREAKER_THRESHOLD")
    circuit_breaker_timeout: int = Field(default=60, env="CIRCUIT_BREAKER_TIMEOUT")
    
    # Monitoring
    metrics_port: int = Field(default=8000, env="METRICS_PORT")
    enable_tracing: bool = Field(default=False, env="ENABLE_TRACING")
    
    class Config:
        env_file = ".env"
        case_sensitive = False
        extra = "ignore"  # Ignorar campos adicionales

settings = Settings()