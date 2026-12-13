"""Журнал подій застосунку: файл з ротацією + консоль.

Шлях і рівень задаються змінними середовища LOG_DIR / LOG_LEVEL.
"""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import has_request_context, request
from flask_login import current_user

FORMAT = "%(asctime)s %(levelname)-7s [%(name)s] %(message)s | %(request_info)s"


class RequestInfoFilter(logging.Filter):
    """Додає до кожного запису метод, шлях, IP і користувача (якщо є запит)."""

    def filter(self, record):
        info = "-"
        if has_request_context():
            user = getattr(current_user, "id", None) if current_user else None
            info = f"{request.method} {request.path} ip={request.remote_addr} user={user or 'anon'}"
        record.request_info = info
        return True


def setup_logging(app):
    if app.testing:
        return

    level = getattr(logging, str(app.config.get("LOG_LEVEL", "INFO")).upper(), logging.INFO)
    log_dir = Path(app.config.get("LOG_DIR") or Path(app.instance_path) / "logs")
    log_dir.mkdir(parents=True, exist_ok=True)

    file_handler = RotatingFileHandler(
        log_dir / "app.log", maxBytes=1_000_000, backupCount=5, encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(FORMAT))
    file_handler.addFilter(RequestInfoFilter())
    file_handler.setLevel(level)

    app.logger.addHandler(file_handler)
    app.logger.setLevel(level)
    # Flask-Admin та Flask-Mail пишуть у власні логери — збираємо і їх.
    for name in ("flask-admin", "flask_limiter"):
        logging.getLogger(name).addHandler(file_handler)

    app.logger.info("Застосунок запущено (config=%s)", app.config.get("ENV_NAME", "?"))
