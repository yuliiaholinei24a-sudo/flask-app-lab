"""REST API (JSON) для асинхронної взаємодії: лайки, коментарі, підписки.

Автентифікація — сесія Flask-Login, CSRF — заголовок X-CSRFToken.
"""
from flask import Blueprint

api_bp = Blueprint("api", __name__, url_prefix="/api/v1")

from . import errors, likes, comments, follows, shelves, openapi  # noqa: E402,F401
