"""Structured logging setup for TRACEFORGE."""

import logging
import sys


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    """Configure consistent application-wide logging."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )
    return logging.getLogger("traceforge")


logger = configure_logging()
