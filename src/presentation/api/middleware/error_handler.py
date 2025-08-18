"""Error handling middleware for Clean Architecture."""

import sys
import traceback
from typing import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
import structlog

from src.domain.exceptions.domain_exceptions import (
    DomainException,
    ValidationError,
    ProcessingNotAllowedError,
    BusinessRuleViolation
)

logger = structlog.get_logger()


class ErrorHandlerMiddleware(BaseHTTPMiddleware):
    """
    Middleware for handling exceptions and converting them to appropriate HTTP responses.
    
    This middleware catches exceptions from all layers and converts them to
    standardized error responses with appropriate HTTP status codes.
    """
    
    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        """
        Process request and handle any exceptions.
        
        Args:
            request: Incoming HTTP request
            call_next: Next middleware or endpoint handler
            
        Returns:
            HTTP response
        """
        try:
            response = await call_next(request)
            return response
            
        except ValidationError as e:
            # Domain validation errors -> 400 Bad Request
            logger.warning(
                "Validation error",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=400,
                content={
                    "error": "validation_error",
                    "message": str(e),
                    "details": getattr(e, 'details', None)
                }
            )
            
        except ProcessingNotAllowedError as e:
            # Processing not allowed -> 409 Conflict
            logger.warning(
                "Processing not allowed",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=409,
                content={
                    "error": "processing_not_allowed",
                    "message": str(e),
                    "entity_type": getattr(e, 'entity_type', None),
                    "entity_id": getattr(e, 'entity_id', None)
                }
            )
            
        except BusinessRuleViolation as e:
            # Business rule violations -> 422 Unprocessable Entity
            logger.warning(
                "Business rule violation",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=422,
                content={
                    "error": "business_rule_violation",
                    "message": str(e),
                    "rule": getattr(e, 'rule', None)
                }
            )
            
        except DomainException as e:
            # Other domain exceptions -> 400 Bad Request
            logger.warning(
                "Domain exception",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=400,
                content={
                    "error": "domain_error",
                    "message": str(e)
                }
            )
            
        except ValueError as e:
            # Value errors -> 400 Bad Request
            logger.warning(
                "Value error",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=400,
                content={
                    "error": "invalid_value",
                    "message": str(e)
                }
            )
            
        except PermissionError as e:
            # Permission errors -> 403 Forbidden
            logger.warning(
                "Permission denied",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=403,
                content={
                    "error": "permission_denied",
                    "message": "You don't have permission to perform this action"
                }
            )
            
        except FileNotFoundError as e:
            # Not found errors -> 404 Not Found
            logger.warning(
                "Resource not found",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=404,
                content={
                    "error": "not_found",
                    "message": str(e)
                }
            )
            
        except TimeoutError as e:
            # Timeout errors -> 504 Gateway Timeout
            logger.error(
                "Request timeout",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=504,
                content={
                    "error": "timeout",
                    "message": "Request processing timed out"
                }
            )
            
        except ConnectionError as e:
            # Connection errors -> 503 Service Unavailable
            logger.error(
                "Connection error",
                error=str(e),
                path=request.url.path,
                method=request.method
            )
            return JSONResponse(
                status_code=503,
                content={
                    "error": "service_unavailable",
                    "message": "Service temporarily unavailable"
                }
            )
            
        except Exception as e:
            # Unexpected errors -> 500 Internal Server Error
            logger.error(
                "Unexpected error",
                error=str(e),
                path=request.url.path,
                method=request.method,
                traceback=traceback.format_exc()
            )
            
            # In production, don't expose internal details
            message = "An internal error occurred"
            if "development" in str(request.url):  # Simple check for dev environment
                message = str(e)
            
            return JSONResponse(
                status_code=500,
                content={
                    "error": "internal_server_error",
                    "message": message,
                    "request_id": request.headers.get("X-Request-Id", "unknown")
                }
            )