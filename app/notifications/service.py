"""Єдина точка створення сповіщень: внутрішніх і email."""
from flask import g

from app import db
from app.email import send_email

from .models import KIND_COMMENT, KIND_FOLLOW, KIND_REPLY, Notification

EMAIL_KINDS = {KIND_FOLLOW, KIND_COMMENT, KIND_REPLY}   # лайки — лише всередині сайту
EMAIL_SUBJECTS = {
    KIND_FOLLOW: "у вас новий підписник",
    KIND_COMMENT: "новий коментар до вашої публікації",
    KIND_REPLY: "вам відповіли в коментарях",
}


def notify(recipient, actor, kind, post=None, comment=None):
    """Створює сповіщення (без commit). Email ставиться в чергу до send_pending_emails()."""
    if recipient is None or actor is None or recipient.id == actor.id:
        return None

    notification = Notification(recipient=recipient, actor=actor, kind=kind, post=post, comment=comment)
    db.session.add(notification)

    profile = recipient.profile
    wants_email = profile is None or profile.email_notifications
    if kind in EMAIL_KINDS and wants_email:
        g.setdefault("pending_notification_emails", []).append(notification)

    return notification


def retract(recipient, actor, kind, post=None):
    """Прибирає ще не прочитане сповіщення (наприклад, після «unlike» чи відписки)."""
    if recipient is None or actor is None or recipient.id == actor.id:
        return
    stmt = db.delete(Notification).where(
        Notification.recipient_id == recipient.id,
        Notification.actor_id == actor.id,
        Notification.kind == kind,
        Notification.is_read.is_(False),
    )
    if post is not None:
        stmt = stmt.where(Notification.post_id == post.id)
    db.session.execute(stmt)


def send_pending_emails():
    """Викликати після успішного commit — листи йдуть лише про збережені події."""
    for notification in g.pop("pending_notification_emails", []):
        send_email(
            notification.recipient.email,
            EMAIL_SUBJECTS[notification.kind],
            "notification",
            notification=notification,
        )


def unread_count(user) -> int:
    return db.session.scalar(
        db.select(db.func.count(Notification.id)).where(
            Notification.recipient_id == user.id, Notification.is_read.is_(False),
        )
    )
