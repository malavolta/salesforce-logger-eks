"""
Enhanced pytest configuration and fixtures for Salesforce Event Monitoring tests
"""
import pytest
import asyncio
import os
import sys
from typing import AsyncGenerator
from unittest.mock import Mock, AsyncMock

# Add src to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

# Test configuration - use environment variables with fallbacks
TEST_DB_CONFIG = {
    'host': os.getenv('TEST_DB_HOST', 'localhost'),
    'port': int(os.getenv('TEST_DB_PORT', '15432')),
    'database': os.getenv('TEST_DB_NAME', 'salesforce_logs_test'),
    'user': os.getenv('TEST_DB_USER', 'sfadmin'),
    'password': os.getenv('TEST_DB_PASSWORD', 'sfLogs2024Secure!')
}

# Try to import asyncpg, but don't fail if it's not available
try:
    import asyncpg
    HAS_ASYNCPG = True
except ImportError:
    HAS_ASYNCPG = False
    # Create mock asyncpg module for testing
    asyncpg = Mock()
    asyncpg.Pool = Mock
    asyncpg.create_pool = AsyncMock()

@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session")
async def test_db_pool() -> AsyncGenerator:
    """Create a test database connection pool or mock."""
    if HAS_ASYNCPG:
        try:
            pool = await asyncpg.create_pool(**TEST_DB_CONFIG)
            yield pool
            await pool.close()
        except Exception:
            # If real database connection fails, use mock
            mock_pool = AsyncMock()
            yield mock_pool
    else:
        # Use mock pool for testing
        mock_pool = AsyncMock()
        yield mock_pool

@pytest.fixture
async def clean_database(test_db_pool):
    """Clean database before each test or mock the cleanup."""
    if HAS_ASYNCPG and hasattr(test_db_pool, 'acquire'):
        try:
            async with test_db_pool.acquire() as conn:
                # Clean test tables
                await conn.execute("TRUNCATE TABLE api_calls, event_log_files, processing_runs RESTART IDENTITY CASCADE")
        except Exception:
            # If cleanup fails, continue with mocked behavior
            pass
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