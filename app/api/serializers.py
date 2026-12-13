from flask import url_for
from flask_login import current_user


def user_brief(user):
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "initials": user.initials,
        "avatar_url": url_for("uploaded_file", filename=user.avatar_path) if user.avatar_path else None,
        "profile_url": url_for("users.public_profile", username=user.username),
    }


def comment_to_dict(comment, with_replies=True):
    data = {
        "id": comment.id,
        "post_id": comment.post_id,
        "parent_id": comment.parent_id,
        "content": None if comment.is_deleted else comment.content,
        "is_deleted": comment.is_deleted,
        "created_at": comment.created_at.isoformat() + "Z",
        "edited": comment.updated_at is not None,
        "author": None if comment.is_deleted else user_brief(comment.user),
        "can_edit": comment.can_be_edited_by(current_user),
        "can_delete": comment.can_be_deleted_by(current_user),
    }
    if with_replies:
        data["replies"] = [comment_to_dict(reply, with_replies=False) for reply in comment.replies]
    return data
