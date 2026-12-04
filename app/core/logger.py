import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logger():
    """Configure console and rotating-file handlers once per process."""
    os.makedirs("logs", exist_ok=True)
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # 日志格式
    formatter=logging.Formatter(
        "%(asctime)s "
        "%(levelname)s "
        "%(name)s "
        "%(message)s")

    if not any(getattr(handler, "_little_aftercare_handler", False) for handler in logger.handlers):
        console = logging.StreamHandler()
        console.setFormatter(formatter)
        console._little_aftercare_handler = True
        logger.addHandler(console)

        file_handler = RotatingFileHandler(
            "logs/app.log",
            maxBytes=10 * 1024 * 1024,
            backupCount=5,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler._little_aftercare_handler = True
        logger.addHandler(file_handler)

    return logger
