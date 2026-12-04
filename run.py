"""Universal Application Entrypoint."""

import sys
import uvicorn
from app.core.config import settings
from app.core.logging_config import logger

if __name__ == "__main__":
    logger.info(f"Starting {settings.PROJECT_NAME} v{settings.VERSION} on {settings.HOST}:{settings.PORT}")
    uvicorn.run(
        "app.main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=False,
        log_level="info"
    )

