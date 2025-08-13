"""
Pytest configuration and fixtures for Salesforce Event Monitoring tests
"""
import pytest
import asyncio
import os
import asyncpg
from typing import AsyncGenerator

# Test configuration
TEST_DB_CONFIG = {
    'host': 'localhost',
    'port': 15432,
    'database': 'salesforce_logs_test',
    'user': 'sfadmin',
    'password': 'sfLogs2024Secure!'
}

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
async def test_db_pool() -> AsyncGenerator[asyncpg.Pool, None]:
    """Create a test database connection pool."""
    pool = await asyncpg.create_pool(**TEST_DB_CONFIG)
    yield pool
    await pool.close()

@pytest.fixture
async def clean_database(test_db_pool: asyncpg.Pool):
    """Clean database before each test."""
    async with test_db_pool.acquire() as conn:
        # Clean test tables
        await conn.execute("TRUNCATE TABLE api_calls, event_log_files, processing_runs RESTART IDENTITY CASCADE")
    yield
    # Cleanup after test if needed

@pytest.fixture
def test_env_vars():
    """Set test environment variables."""
    env_vars = {
        'TEST_MODE': 'true',
        'DB_HOST': 'localhost',
        'DB_PORT': '15432',
        'DB_PASSWORD': 'sfLogs2024Secure!',
        'METRICS_PORT': '18000'
    }
    
    # Set environment variables
    for key, value in env_vars.items():
        os.environ[key] = value
    
    yield env_vars
    
    # Cleanup environment variables
    for key in env_vars.keys():
        os.environ.pop(key, None)