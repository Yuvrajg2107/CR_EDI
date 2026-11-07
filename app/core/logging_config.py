"""Structured Logging and Audit Logging Configuration."""

import logging
import sys
from app.core.security import mask_secrets_in_text


class SafeFormatter(logging.Formatter):
    """Formatter that masks secrets automatically in all log messages."""
    
    def format(self, record: logging.LogRecord) -> str:
        orig = super().format(record)
        return mask_secrets_in_text(orig)


def setup_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("chainreaction")
    logger.setLevel(level)
    
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        handler.setLevel(level)
        formatter = SafeFormatter(
            fmt="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S"
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
        
    return logger


logger = setup_logging()
