from flask import flash, redirect, render_template, url_for
from flask_login import current_user, login_required
from flask_wtf import FlaskForm

from app import db

from . import notifications_bp
from .models import Notification

PER_PAGE = 20


@notifications_bp.route("/")
@login_required
def index():
    stmt = (
        db.select(Notification)
        .where(Notification.recipient_id == current_user.id)
        .order_by(Notification.created_at.desc(), Notification.id.desc())
    )
    pagination = db.paginate(stmt, per_page=PER_PAGE, error_out=False)
    items = pagination.items
    unread_ids = {n.id for n in items if not n.is_read}

    html = render_template(
        "notifications/index.html",
        title="Сповіщення",
        pagination=pagination,
        notifications=items,
        unread_ids=unread_ids,
        form=FlaskForm(),
    )

    # Показані сповіщення вважаються прочитаними.
    if unread_ids:
        db.session.execute(
            db.update(Notification).where(Notification.id.in_(unread_ids)).values(is_read=True)
        )
        db.session.commit()
    return html


@notifications_bp.post("/read-all")
@login_required
def read_all():
    if FlaskForm().validate_on_submit():
        db.session.execute(
            db.update(Notification)
            .where(Notification.recipient_id == current_user.id, Notification.is_read.is_(False))
            .values(is_read=True)
        )
        db.session.commit()
        flash("Усі сповіщення позначено як прочитані.", "success")
    return redirect(url_for("notifications.index"))
