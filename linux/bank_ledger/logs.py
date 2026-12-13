"""Log output: debug lines go to a rotating file, warnings and above also reach the terminal."""

import logging
import logging.handlers
import sys

from .constants import LOG_PATH

logger = logging.getLogger("bankledger")


def setup_logging():
    """Attaches the file and terminal handlers once, and returns the application logger."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    if logger.handlers:
        return logger
    logger.setLevel(logging.DEBUG)
    file_handler = logging.handlers.RotatingFileHandler(
        LOG_PATH, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
    )
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    file_handler.setLevel(logging.DEBUG)
    logger.addHandler(file_handler)
    if sys.stderr is not None:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
        console.setLevel(logging.INFO)
        logger.addHandler(console)
    logger.info("logging started, file: %s", LOG_PATH)
    return logger
