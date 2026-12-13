from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Table,
    Text,
    true,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import db
from app.users.models import User  # noqa: F401  (зворотна сумісність імпортів)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


POST_REVIEW = "review"
POST_QUOTE = "quote"
POST_DISCUSSION = "discussion"

POST_TYPES = {
    POST_REVIEW: "Рецензія",
    POST_QUOTE: "Цитата",
    POST_DISCUSSION: "Обговорення",
}

# Типи постів, що обов'язково стосуються конкретної книги.
BOOK_REQUIRED_TYPES = {POST_REVIEW, POST_QUOTE}


post_tags = Table(
    "post_tags",
    db.Model.metadata,
    Column("post_id", Integer, ForeignKey("posts.id"), primary_key=True),
    Column("tag_id", Integer, ForeignKey("tags.id"), primary_key=True),
)


class Tag(db.Model):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    posts: Mapped[list["Post"]] = relationship(
        secondary=post_tags,
        back_populates="tags",
    )

    def __repr__(self):
        return f"<Tag {self.name!r}>"


class Post(db.Model):
    __tablename__ = "posts"
    __table_args__ = (
        CheckConstraint(
            "rating IS NULL OR (rating >= 1 AND rating <= 5)",
            name="ck_posts_rating_range",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    title: Mapped[str] = mapped_column(String(150), nullable=False)

    # Санітизований HTML із візуального редактора (див. app/text.py).
    content: Mapped[str] = mapped_column(Text, nullable=False)

    posted: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    post_type: Mapped[str] = mapped_column(
        Enum(
            *POST_TYPES,
            name="post_type",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        default=POST_DISCUSSION,
        server_default=POST_DISCUSSION,
        nullable=False,
    )

    rating: Mapped[Optional[int]] = mapped_column(Integer)

    image: Mapped[Optional[str]] = mapped_column(String(64))

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False,
    )

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    user: Mapped["User"] = relationship(back_populates="posts")

    book_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("books.id", ondelete="SET NULL"),
        index=True,
    )
    book: Mapped[Optional["Book"]] = relationship(back_populates="posts")  # noqa: F821

    tags: Mapped[list["Tag"]] = relationship(
        secondary=post_tags,
        back_populates="posts",
    )

    @property
    def type_label(self) -> str:
        return POST_TYPES.get(self.post_type, "")

    @property
    def image_path(self):
        return f"uploads/posts/{self.image}" if self.image else None

    @property
    def is_review(self) -> bool:
        return self.post_type == POST_REVIEW

    @property
    def is_quote(self) -> bool:
        return self.post_type == POST_QUOTE

    def can_be_edited_by(self, user) -> bool:
        if user is None or not user.is_authenticated:
            return False
        return user.is_admin or user.id == self.user_id

    def __repr__(self):
        return f"<Post {self.id}: {self.title!r}>"
