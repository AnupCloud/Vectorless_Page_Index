import logging
import sys
import structlog
from structlog.types import Processor

def setup_logging(log_level: str = "INFO"):
    """
    Configures structlog to output JSON in production and 
    pretty console output in development.
    """
    
    # Standard Python logging configuration
    logging.basicConfig(
        format="%(message)s",
        stream=sys.stdout,
        level=log_level,
    )

    processors: list[Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.StackInfoRenderer(),
        structlog.dev.set_exc_info,
        structlog.processors.TimeStamper(fmt="iso"),
    ]

    # Use JSON renderer if not in a TTY (production-like) or explicitly requested
    # For simplicity, we'll check if we are in a terminal
    if sys.stderr.isatatty():
        processors.append(structlog.dev.ConsoleRenderer())
    else:
        processors.append(structlog.processors.dict_tracebacks)
        processors.append(structlog.processors.JSONRenderer())

    structlog.configure(
        processors=processors,
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
