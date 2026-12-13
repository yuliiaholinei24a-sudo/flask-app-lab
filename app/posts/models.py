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
from sqlalchemy import func, select
from sqlalchemy.orm import Mapped, column_property, mapped_column, relationship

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


# Many-to-Many: лайки (хто вподобав який пост).
post_likes = Table(
    "post_likes",
    db.Model.metadata,
    Column("user_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("post_id", Integer, ForeignKey("posts.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime, default=utc_now, nullable=False),
)


class Tag(db.Model):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)

    posts: Mapped[list["Post"]] = relationship(
        secondary=post_tags,
        back_populates="tags",
    )

    def __str__(self):
        return f"#{self.name}"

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

    likers: Mapped[list["User"]] = relationship(
        secondary=post_likes,
        back_populates="liked_posts",
    )

    comments: Mapped[list["Comment"]] = relationship(
        back_populates="post",
        cascade="all, delete-orphan",
        order_by="Comment.created_at",
    )

    @property
    def type_label(self) -> str:
        return POST_TYPES.get(self.post_type, "")

    @property
    def image_path(self):
        return f"posts/{self.image}" if self.image else None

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

    def __str__(self):
        return self.title

    def __repr__(self):
        return f"<Post {self.id}: {self.title!r}>"


class Comment(db.Model):
    """Коментар до поста. Відповіді мають parent_id (один рівень вкладеності)."""

    __tablename__ = "comments"

    id: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    is_deleted: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=db.false(), nullable=False,
    )

    post_id: Mapped[int] = mapped_column(
        ForeignKey("posts.id", ondelete="CASCADE"), nullable=False, index=True,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False,
    )
    parent_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("comments.id", ondelete="CASCADE"), index=True,
    )

    post: Mapped["Post"] = relationship(back_populates="comments")
    user: Mapped["User"] = relationship(back_populates="comments")
    parent: Mapped[Optional["Comment"]] = relationship(
        back_populates="replies", remote_side="Comment.id",
    )
    replies: Mapped[list["Comment"]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
        order_by="Comment.created_at",
    )

    def can_be_edited_by(self, user) -> bool:
        return bool(
            user is not None and user.is_authenticated
            and not self.is_deleted and user.id == self.user_id
        )

    def can_be_deleted_by(self, user) -> bool:
        """Видалити може автор коментаря, автор поста (модерація своїх обговорень) або адмін."""
        if user is None or not user.is_authenticated or self.is_deleted:
            return False
        return user.is_admin or user.id in (self.user_id, self.post.user_id)

    def __repr__(self):
        return f"<Comment {self.id} on post {self.post_id}>"


# Лічильники як корельовані підзапити — завантажуються разом із постом без N+1.
Post.likes_count = column_property(
    select(func.count(post_likes.c.user_id))
    .where(post_likes.c.post_id == Post.id)
    .correlate_except(post_likes)
    .scalar_subquery(),
    deferred=False,
)

Post.comments_count = column_property(
    select(func.count(Comment.id))
    .where(Comment.post_id == Post.id, Comment.is_deleted.is_(False))
    .correlate_except(Comment)
    .scalar_subquery(),
    deferred=False,
)
