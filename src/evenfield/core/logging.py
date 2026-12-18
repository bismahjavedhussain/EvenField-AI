"""Structured, readable logging with rich."""

from __future__ import annotations

import logging

from rich.console import Console
from rich.logging import RichHandler

console = Console(highlight=False)

_CONFIGURED = False


def configure_logging(level: int | str = logging.INFO) -> None:
    """Install a single rich handler on the root ``evenfield`` logger (idempotent)."""
    global _CONFIGURED
    logger = logging.getLogger("evenfield")
    logger.setLevel(level)
    if not _CONFIGURED:
        handler = RichHandler(console=console, show_path=False, rich_tracebacks=True, markup=False)
        handler.setFormatter(logging.Formatter("%(message)s", datefmt="%H:%M:%S"))
        logger.addHandler(handler)
        logger.propagate = False
        _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Return a child of the ``evenfield`` logger, e.g. ``get_logger(__name__)``."""
    if not name.startswith("evenfield"):
        name = f"evenfield.{name}"
    return logging.getLogger(name)
