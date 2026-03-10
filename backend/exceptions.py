from fastapi import Request
from fastapi.responses import JSONResponse
import structlog
from typing import Any, Dict, Optional

logger = structlog.get_logger(__name__)

class AppException(Exception):
    """Base application exception."""
    def __init__(self, message: str, status_code: int = 400, details: Optional[Dict[str, Any]] = None):
        self.message = message
        self.status_code = status_code
        self.details = details or {}
        super().__init__(self.message)

class DocumentProcessingError(AppException):
    """Raised when there's an error processing a document."""
    def __init__(self, message: str, doc_id: Optional[str] = None):
        details = {"doc_id": doc_id} if doc_id else {}
        super().__init__(message, status_code=500, details=details)

class LLMQueryError(AppException):
    """Raised when an LLM query fails."""
    def __init__(self, message: str):
        super().__init__(message, status_code=500)

async def app_exception_handler(request: Request, exc: AppException):
    """Handle custom application exceptions."""
    logger.error("AppException occurred", 
                 path=request.url.path, 
                 message=exc.message, 
                 status_code=exc.status_code, 
                 details=exc.details)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error": exc.message,
            "details": exc.details
        }
    )

async def generic_exception_handler(request: Request, exc: Exception):
    """Handle unhandled exceptions (500 errors)."""
    logger.error("Unhandled exception", 
                 path=request.url.path, 
                 exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={
            "error": "An unexpected error occurred. Please try again later.",
            "details": str(exc) if not isinstance(exc, Exception) else "Internal Server Error"
        }
    )
