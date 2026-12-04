"""Structured Logging with Secret Redaction and Rotating File Output."""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from app.core.config import settings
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
        formatter = SafeFormatter(
            fmt="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.setFormatter(formatter)
        logger.addHandler(console_handler)

        try:
            log_dir = Path(settings.LOG_STORAGE_PATH)
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_dir / "chainreaction.log",
                maxBytes=5 * 1024 * 1024,
                backupCount=5,
                encoding="utf-8",
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            logger.addHandler(file_handler)
        except Exception:
            # Keep console logging active even if log path is temporarily read-only
            pass

    return logger


logger = setup_logging()
