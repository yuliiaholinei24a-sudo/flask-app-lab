from flask import abort, current_app, jsonify
from flask_login import current_user

from app import db, limiter
from app.notifications.models import KIND_LIKE
from app.notifications.service import notify, retract
from app.posts.models import Post

from . import api_bp
from .errors import api_login_required


def get_visible_post(post_id):
    post = db.get_or_404(Post, post_id, description="Публікацію не знайдено.")
    if not post.is_active and not post.can_be_edited_by(current_user):
        abort(404, description="Публікацію не знайдено.")
    return post


def like_state(post, status=200):
    db.session.refresh(post)
    return jsonify({
        "post_id": post.id,
        "liked": current_user in post.likers,
        "likes_count": post.likes_count,
    }), status


@api_bp.post("/posts/<int:post_id>/like")
@limiter.limit("60 per minute")
@api_login_required
def like_post(post_id):
    post = get_visible_post(post_id)

    if current_user in post.likers:
        return like_state(post)  # повторний лайк — ідемпотентно

    post.likers.append(current_user)
    notify(post.user, current_user, KIND_LIKE, post=post)
    db.session.commit()
    current_app.logger.info("User %s liked post %s", current_user.id, post.id)
    return like_state(post, 201)


@api_bp.delete("/posts/<int:post_id>/like")
@api_login_required
def unlike_post(post_id):
    post = get_visible_post(post_id)

    if current_user in post.likers:
        post.likers.remove(current_user)
        retract(post.user, current_user, KIND_LIKE, post=post)
        db.session.commit()

    return like_state(post)
