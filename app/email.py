"""Надсилання електронних листів (Flask-Mail).

Лист рендериться в контексті запиту (щоб працювали абсолютні url_for),
а надсилається у фоновому потоці, щоб не гальмувати відповідь сервера.
Якщо SMTP не налаштовано (MAIL_SERVER порожній), листи лише логуються.
"""
from threading import Thread

from flask import current_app, render_template
from flask_mail import Message

from app import mail


def _deliver(app, message):
    with app.app_context():
        try:
            mail.send(message)
            app.logger.info("Email '%s' sent to %s", message.subject, message.recipients)
        except Exception:  # noqa: BLE001 — помилка пошти не повинна ламати застосунок
            app.logger.exception("Email '%s' to %s failed", message.subject, message.recipients)


def send_email(to, subject, template, **context):
    app = current_app._get_current_object()
    message = Message(
        subject=f"{app.config['SITE_NAME']} · {subject}",
        recipients=[to],
        body=render_template(f"email/{template}.txt", **context),
        html=render_template(f"email/{template}.html", **context),
    )

    if app.config.get("MAIL_SUPPRESS_SEND"):
        app.logger.info("Email (не надіслано, SMTP вимкнено) '%s' -> %s", message.subject, to)

    if app.config.get("MAIL_ASYNC", True):
        Thread(target=_deliver, args=(app, message), daemon=True).start()
    else:
        _deliver(app, message)
