from flask_login import current_user

from app import db

from .models import post_likes


def liked_post_ids(posts) -> set[int]:
    """Які з переданих постів вподобав поточний користувач — одним запитом."""
    if not current_user.is_authenticated or not posts:
        return set()

    ids = [post.id for post in posts]
    return set(db.session.scalars(
        db.select(post_likes.c.post_id).where(
            post_likes.c.user_id == current_user.id,
            post_likes.c.post_id.in_(ids),
        )
    ))
