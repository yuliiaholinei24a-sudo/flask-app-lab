from flask import abort, current_app, jsonify
from flask_login import current_user
from sqlalchemy.orm import selectinload

from app import db, limiter
from app.notifications.models import KIND_COMMENT, KIND_REPLY
from app.notifications.service import notify, send_pending_emails
from app.posts.models import Comment, utc_now

from . import api_bp
from .errors import api_login_required, error_response, json_body
from .likes import get_visible_post
from .serializers import comment_to_dict


MAX_COMMENT_LENGTH = 2000


def validate_content(data):
    content = data.get("content")
    if not isinstance(content, str) or not content.strip():
        return None, error_response(422, "Коментар не може бути порожнім.", field="content")
    content = content.strip()
    if len(content) > MAX_COMMENT_LENGTH:
        return None, error_response(
            422, f"Коментар задовгий (максимум {MAX_COMMENT_LENGTH} символів).", field="content",
        )
    return content, None


@api_bp.get("/posts/<int:post_id>/comments")
def list_comments(post_id):
    post = get_visible_post(post_id)

    top_level = db.session.scalars(
        db.select(Comment)
        .where(Comment.post_id == post.id, Comment.parent_id.is_(None))
        .options(
            selectinload(Comment.user),
            selectinload(Comment.replies).selectinload(Comment.user),
        )
        .order_by(Comment.created_at, Comment.id)
    ).all()

    return jsonify({
        "post_id": post.id,
        "count": post.comments_count,
        "comments": [comment_to_dict(c) for c in top_level],
    })


@api_bp.post("/posts/<int:post_id>/comments")
@limiter.limit("10 per minute")
@api_login_required
def create_comment(post_id):
    post = get_visible_post(post_id)
    data = json_body()

    content, error = validate_content(data)
    if error:
        return error

    parent = None
    parent_id = data.get("parent_id")
    if parent_id is not None:
        if not isinstance(parent_id, int):
            return error_response(422, "Некоректний parent_id.", field="parent_id")
        parent = db.session.get(Comment, parent_id)
        if parent is None or parent.post_id != post.id:
            return error_response(422, "Коментар, на який ви відповідаєте, не знайдено.", field="parent_id")
        replied_to = parent
        # Один рівень вкладеності: відповідь на відповідь чіпляємо до кореневого коментаря.
        if parent.parent_id is not None:
            parent = parent.parent

    comment = Comment(content=content, post=post, user=current_user, parent=parent)
    db.session.add(comment)

    # Сповіщення: автору коментаря, на який відповіли, і автору поста (без дублів).
    notified = set()
    if parent is not None and not replied_to.is_deleted:
        notify(replied_to.user, current_user, KIND_REPLY, post=post, comment=comment)
        notified.add(replied_to.user_id)
    if post.user_id not in notified:
        notify(post.user, current_user, KIND_COMMENT, post=post, comment=comment)

    db.session.commit()
    send_pending_emails()

    current_app.logger.info("Comment %s on post %s by user %s", comment.id, post.id, current_user.id)
    return jsonify(comment_to_dict(comment)), 201


def get_comment(comment_id):
    comment = db.get_or_404(Comment, comment_id, description="Коментар не знайдено.")
    get_visible_post(comment.post_id)
    return comment


@api_bp.patch("/comments/<int:comment_id>")
@limiter.limit("30 per minute")
@api_login_required
def update_comment(comment_id):
    comment = get_comment(comment_id)
    if not comment.can_be_edited_by(current_user):
        abort(403, description="Редагувати можна лише власні коментарі.")

    content, error = validate_content(json_body())
    if error:
        return error

    comment.content = content
    comment.updated_at = utc_now()
    db.session.commit()
    return jsonify(comment_to_dict(comment))


@api_bp.delete("/comments/<int:comment_id>")
@api_login_required
def delete_comment(comment_id):
    comment = get_comment(comment_id)
    if not comment.can_be_deleted_by(current_user):
        abort(403, description="Ви не можете видалити цей коментар.")

    parent = comment.parent

    if comment.replies:
        # Є відповіді — зберігаємо гілку обговорення, але прибираємо вміст.
        comment.is_deleted = True
        comment.content = ""
    else:
        db.session.delete(comment)
        # Якщо це була остання відповідь під уже видаленим коментарем — прибираємо і його.
        if parent is not None and parent.is_deleted and len(parent.replies) <= 1:
            db.session.delete(parent)

    db.session.commit()
    current_app.logger.info("Comment %s deleted by user %s", comment_id, current_user.id)
    return "", 204
