from flask import current_app, jsonify
from flask_login import current_user

from app import db, limiter
from app.notifications.models import KIND_FOLLOW
from app.notifications.service import notify, retract, send_pending_emails
from app.users.models import User

from . import api_bp
from .errors import api_login_required, error_response


def follow_state(user, status=200):
    return jsonify({
        "username": user.username,
        "following": current_user.is_following(user),
        "followers_count": user.followers_count(),
    }), status


def get_user(username):
    return db.one_or_404(
        db.select(User).where(User.username == username),
        description="Користувача не знайдено.",
    )


@api_bp.post("/users/<username>/follow")
@limiter.limit("30 per minute")
@api_login_required
def follow_user(username):
    user = get_user(username)
    if user.id == current_user.id:
        return error_response(400, "Не можна підписатися на себе.")

    created = current_user.follow(user)
    if created:
        notify(user, current_user, KIND_FOLLOW)
    db.session.commit()
    if created:
        send_pending_emails()
        current_app.logger.info("User %s followed %s", current_user.id, user.id)
    return follow_state(user, 201 if created else 200)


@api_bp.delete("/users/<username>/follow")
@api_login_required
def unfollow_user(username):
    user = get_user(username)
    if current_user.unfollow(user):
        retract(user, current_user, KIND_FOLLOW)
    db.session.commit()
    return follow_state(user)
