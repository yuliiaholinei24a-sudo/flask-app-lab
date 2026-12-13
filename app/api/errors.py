from functools import wraps

from flask import jsonify, request
from flask_login import current_user
from werkzeug.exceptions import HTTPException

from . import api_bp


def error_response(status, message, **extra):
    payload = {"error": {"status": status, "message": message, **extra}}
    return jsonify(payload), status


def is_api_request():
    return request.path.startswith(api_bp.url_prefix)


def api_login_required(view):
    """Як login_required, але повертає 401 JSON замість редиректу на сторінку входу."""
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return error_response(401, "Потрібно увійти в систему.")
        return view(*args, **kwargs)
    return wrapper


@api_bp.errorhandler(HTTPException)
def handle_http_error(error):
    return error_response(error.code, error.description)


def json_body():
    """Тіло запиту як dict (порожній dict, якщо JSON відсутній або некоректний)."""
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}
