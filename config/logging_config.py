"""
Logging Configuration - Simple daily rotating log file.

Features:
- Single log file per day: app_2026-01-20.log
- 30 days retention (auto cleanup)
- Simple readable format
- Console + File output
"""

import os
import logging
import glob
from datetime import datetime, timedelta
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path

from config.constants import LogConfig


def setup_logging(log_level: str = LogConfig.LEVEL_INFO) -> None:
    """
    Setup application-wide logging configuration.

    Args:
        log_level: Minimum log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    # Create logs directory
    log_dir = Path(LogConfig.LOG_DIR)
    log_dir.mkdir(parents=True, exist_ok=True)

    # Get current date for log file name
    today = datetime.now().strftime(LogConfig.DATE_FORMAT)
    log_file = log_dir / f"app_{today}.log"

    # Root logger configuration
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, log_level))

    # Clear existing handlers
    root_logger.handlers.clear()

    # Simple formatter
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console Handler
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)

    # File Handler (daily rotation)
    file_handler = TimedRotatingFileHandler(
        filename=str(log_file),
        when="midnight",
        interval=1,
        backupCount=LogConfig.RETENTION_DAYS,
        encoding="utf-8"
    )
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)
    file_handler.suffix = "%Y-%m-%d"
    root_logger.addHandler(file_handler)

    logging.info("Logging setup completed successfully")
    logging.info(f"Log directory: {log_dir}")
    logging.info(f"Log file: {log_file.name}")


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance for a module.

    Args:
        name: Logger name (usually __name__)

    Returns:
        Configured logger instance
    """
    return logging.getLogger(name)


def cleanup_old_logs() -> int:
    """
    Remove log files older than retention period (30 days).

    Returns:
        Number of files removed
    """
    log_dir = Path(LogConfig.LOG_DIR)
    if not log_dir.exists():
        return 0

    cutoff_date = datetime.now() - timedelta(days=LogConfig.RETENTION_DAYS)
    removed_count = 0

    for log_file in log_dir.glob("app_*.log"):
        try:
            # Extract date from filename: app_2026-01-20.log
            date_str = log_file.stem.replace("app_", "")
            file_date = datetime.strptime(date_str, LogConfig.DATE_FORMAT)

            if file_date < cutoff_date:
                log_file.unlink()
                removed_count += 1
                logging.info(f"Removed old log file: {log_file.name}")
        except (ValueError, OSError):
            continue

    return removed_count
