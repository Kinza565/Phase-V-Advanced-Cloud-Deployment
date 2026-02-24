"""
Error handling middleware for graceful error responses.
Catches unhandled exceptions and returns structured error responses.
"""
import logging
from fastapi import Request, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy.exc import SQLAlchemyError
from jose.exceptions import JWTError

logger = logging.getLogger(__name__)


class ErrorHandlingMiddleware(BaseHTTPMiddleware):
    """
    Middleware that catches unhandled exceptions and returns structured error responses.
    Prevents sensitive error details from leaking to clients in production.
    """

    async def dispatch(self, request: Request, call_next):
        """
        Process the request and handle any unhandled exceptions.

        Args:
            request: Incoming HTTP request
            call_next: Next middleware or route handler

        Returns:
            Response from the route handler or error response
        """
        try:
            response = await call_next(request)
            return response
        except SQLAlchemyError as exc:
            # Log database-specific errors
            logger.exception(
                f"Database error during request: {request.method} {request.url.path}"
            )
            
            # Return a more helpful error for database issues
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={
                    "detail": "Database service is unavailable. Please check your database connection and ensure it is running.",
                    "type": "database_error"
                }
            )
        except JWTError as exc:
            # Handle JWT-specific errors
            logger.warning(
                f"JWT error during request: {request.method} {request.url.path} - {str(exc)}"
            )
            
            return JSONResponse(
                status_code=status.HTTP_401_UNAUTHORIZED,
                content={
                    "detail": "Invalid or expired token. Please login again.",
                    "type": "auth_error"
                }
            )
        except ValueError as exc:
            # Handle value errors (e.g., invalid data format)
            logger.warning(
                f"Value error during request: {request.method} {request.url.path} - {str(exc)}"
            )
            
            return JSONResponse(
                status_code=status.HTTP_400_BAD_REQUEST,
                content={
                    "detail": str(exc) or "Invalid request data",
                    "type": "validation_error"
                }
            )
        except Exception as exc:
            # Log the full exception with stack trace
            logger.exception(
                f"Unhandled exception during request: {request.method} {request.url.path}"
            )

            # Return a generic error response
            return JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content={
                    "detail": "An unexpected error occurred. Please try again later.",
                    "type": "internal_error"
                }
            )
