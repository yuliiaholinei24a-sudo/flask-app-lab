from flask import Blueprint

notifications_bp = Blueprint(
    "notifications",
    __name__,
    url_prefix="/notifications",
    template_folder="templates",
)

from . import models, views  # noqa: E402,F401
