"""
Main entry point for Clean Architecture implementation of SalesforceLogs.

This replaces the original main.py with a clean, dependency-injected version.
"""

import asyncio
import signal
import sys
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import uvicorn
import structlog
from fastapi import FastAPI

from src.infrastructure.config.dependency_injection import Container
from src.presentation.api.app import create_app

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()


class Application:
    """Main application class managing lifecycle and dependencies."""
    
    def __init__(self, environment: str = "development"):
        """
        Initialize application.
        
        Args:
            environment: Environment name (development, staging, production)
        """
        self.environment = environment
        self.container = None
        self.app = None
        self.server = None
        
    async def startup(self):
        """Initialize application resources."""
        logger.info(
            "Starting SalesforceLogs application",
            environment=self.environment,
            version="3.0.0"
        )
        
        # Initialize dependency injection container
        self.container = Container()
        self.container.config.from_env()
        
        # Override with environment-specific settings
        self.container.config.environment.override(self.environment)
        
        # Initialize resources
        await self.container.init_resources()
        
        # Create FastAPI app
        self.app = create_app(
            title="SalesforceLogs API",
            version="3.0.0",
            environment=self.environment
        )
        
        # Store container in app state for access in endpoints
        self.app.state.container = self.container
        
        # Wire dependencies
        self.container.wire(modules=[
            "src.presentation.api.controllers.event_log_controller",
            "src.presentation.api.controllers.metrics_controller",
            "src.presentation.api.controllers.health_controller"
        ])
        
        logger.info("Application startup complete")
        
    async def shutdown(self):
        """Cleanup application resources."""
        logger.info("Shutting down application")
        
        if self.container:
            await self.container.shutdown_resources()
            
        logger.info("Application shutdown complete")
        
    async def run(self, host: str = "0.0.0.0", port: int = 8000):
        """
        Run the application.
        
        Args:
            host: Host to bind to
            port: Port to bind to
        """
        await self.startup()
        
        # Configure uvicorn
        config = uvicorn.Config(
            app=self.app,
            host=host,
            port=port,
            log_level="info" if self.environment == "production" else "debug",
            access_log=self.environment != "production",
            use_colors=self.environment != "production"
        )
        
        self.server = uvicorn.Server(config)
        
        # Setup signal handlers
        loop = asyncio.get_event_loop()
        
        def signal_handler(sig, frame):
            logger.info(f"Received signal {sig}")
            asyncio.create_task(self.stop())
            
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Run server
        try:
            await self.server.serve()
        except asyncio.CancelledError:
            logger.info("Server cancelled")
        finally:
            await self.shutdown()
            
    async def stop(self):
        """Stop the application gracefully."""
        if self.server:
            self.server.should_exit = True


async def main():
    """Main entry point."""
    # Get environment from env variable or default to development
    import os
    environment = os.getenv("ENVIRONMENT", "development")
    
    # Create and run application
    app = Application(environment=environment)
    
    try:
        await app.run(
            host=os.getenv("HOST", "0.0.0.0"),
            port=int(os.getenv("PORT", "8000"))
        )
    except Exception as e:
        logger.error(f"Application failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    # Run the application
    asyncio.run(main())