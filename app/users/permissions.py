from functools import wraps

from flask import abort
from flask_login import current_user


def is_owner_or_admin(owner_id) -> bool:
    """Чи може поточний користувач змінювати ресурс, що належить owner_id."""
    if not current_user.is_authenticated:
        return False
    return current_user.is_admin or current_user.id == owner_id


def require_owner_or_admin(owner_id) -> None:
    if not is_owner_or_admin(owner_id):
        abort(403)


def admin_required(view):
    """Доступ лише для адміністраторів (неавтентифікованих перенаправляє на вхід)."""
    from app import login_manager

    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user.is_authenticated:
            return login_manager.unauthorized()
        if not current_user.is_admin:
            abort(403)
        return view(*args, **kwargs)

    return wrapper
