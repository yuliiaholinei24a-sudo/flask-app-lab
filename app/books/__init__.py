from flask import Blueprint

book_bp = Blueprint(
    "books",
    __name__,
    url_prefix="/books",
    template_folder="templates",
)

COVERS_FOLDER = "covers"

from . import models, views, commands  # noqa: E402,F401
