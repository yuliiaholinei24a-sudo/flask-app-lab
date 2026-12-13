import os
import sqlite3
from pathlib import Path

from flask import Flask, flash, redirect, render_template, request, send_from_directory, url_for
from flask_babel import Babel
from flask_bcrypt import Bcrypt
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_login import LoginManager
from flask_mail import Mail
from flask_migrate import Migrate
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase

from .config import configurations


class Base(DeclarativeBase):
    pass


def _unicode_lower(value):
    return value.lower() if isinstance(value, str) else value


@event.listens_for(Engine, "connect")
def _sqlite_unicode_lower(dbapi_connection, connection_record):
    """Вбудований LOWER() у SQLite працює лише з ASCII, тож пошук без
    урахування регістру (ilike) не знаходив кирилицю. Замінюємо його на
    Python-версію, що підтримує Unicode."""
    if isinstance(dbapi_connection, sqlite3.Connection):
        dbapi_connection.create_function("lower", 1, _unicode_lower, deterministic=True)


db = SQLAlchemy(model_class=Base)
migrate = Migrate()
csrf = CSRFProtect()
bcrypt = Bcrypt()
mail = Mail()
babel = Babel()
limiter = Limiter(get_remote_address)
login_manager = LoginManager()
login_manager.login_view = "users.login"
login_manager.login_message = "Будь ласка, увійдіть у систему для доступу до цієї сторінки."
login_manager.login_message_category = "warning"


def create_app(config_name=None):
    app = Flask(__name__)
    config_name = config_name or os.getenv("APP_ENV", "development")

    if config_name not in configurations:
        raise ValueError(f"Невідома конфігурація: {config_name}")

    app.config.from_object(configurations[config_name])
    app.config["ENV_NAME"] = config_name

    if not app.config["SECRET_KEY"]:
        raise RuntimeError("Укажи SECRET_KEY у файлі .env")

    Path(app.instance_path).mkdir(parents=True, exist_ok=True)

    from .logging_setup import setup_logging

    setup_logging(app)

    db.init_app(app)
    migrate.init_app(app, db)
    csrf.init_app(app)
    bcrypt.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    limiter.init_app(app)
    # Українська локаль (зокрема для вбудованого перекладу Flask-Admin).
    babel.init_app(app, locale_selector=lambda: app.config.get("BABEL_DEFAULT_LOCALE", "uk"))

    from .views import register_routes
    from .users import user_bp
    from .books import book_bp
    from .posts import post_bp
    from .api import api_bp
    from .notifications import notifications_bp
    from .admin import setup_admin

    from .text import register_text_filters

    register_text_filters(app)
    register_routes(app)
    app.register_blueprint(user_bp)
    app.register_blueprint(book_bp)
    app.register_blueprint(post_bp)
    app.register_blueprint(api_bp)
    app.register_blueprint(notifications_bp)
    setup_admin(app)

    from .demo import register_demo

    register_demo(app)

    @app.context_processor
    def inject_unread_notifications():
        from flask_login import current_user
        from .notifications.service import unread_count

        if current_user.is_authenticated:
            return {"unread_notifications": unread_count(current_user)}
        return {"unread_notifications": 0}

    @app.route("/uploads/<path:filename>")
    def uploaded_file(filename):
        """Файли користувачів (обкладинки, аватари, фото постів).

        send_from_directory не дозволяє вийти за межі UPLOAD_FOLDER (../),
        тож теку можна винести будь-куди через змінну середовища.
        """
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename, max_age=7 * 24 * 3600)

    @app.template_global()
    def url_with_page(page):
        """URL поточної сторінки з іншим номером сторінки (зберігає пошук і фільтри)."""
        args = request.args.to_dict()
        args["page"] = page
        return url_for(request.endpoint, **(request.view_args or {}), **args)

    @app.errorhandler(413)
    def request_too_large(error):
        flash("Файл завеликий. Максимальний розмір — 5 МБ.", "danger")
        return redirect(request.path)

    @app.errorhandler(CSRFError)
    def csrf_error(error):
        from .api.errors import error_response, is_api_request

        if is_api_request():
            return error_response(400, "CSRF-токен відсутній або недійсний. Оновіть сторінку.")
        return render_template("403.html", title="Сесія застаріла"), 400

    @app.errorhandler(429)
    def too_many_requests(error):
        from .api.errors import error_response, is_api_request

        app.logger.warning("Rate limit exceeded: %s", error.description)
        if is_api_request():
            return error_response(429, "Забагато запитів. Спробуйте трохи згодом.")
        return render_template("429.html", title="Забагато запитів"), 429

    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        app.logger.exception("Unhandled error")
        from .api.errors import error_response, is_api_request

        if is_api_request():
            return error_response(500, "Внутрішня помилка сервера.")
        return render_template("500.html", title="Щось пішло не так"), 500

    @app.errorhandler(403)
    def forbidden(error):
        return render_template(
            "403.html",
            title="Доступ заборонено",
        ), 403

    @app.errorhandler(405)
    def method_not_allowed(error):
        from .api.errors import error_response, is_api_request

        if is_api_request():
            return error_response(405, "Метод не підтримується для цього ресурсу.")
        return error

    @app.errorhandler(404)
    def page_not_found(error):
        from .api.errors import error_response, is_api_request

        if is_api_request():
            return error_response(404, "Ресурс не знайдено.")
        return render_template(
            "404.html",
            title="Сторінку не знайдено",
        ), 404

    return app