from datetime import datetime, timezone
from typing import Optional

from flask import url_for
from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, false
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


KIND_FOLLOW = "follow"
KIND_LIKE = "like"
KIND_COMMENT = "comment"
KIND_REPLY = "reply"
KINDS = (KIND_FOLLOW, KIND_LIKE, KIND_COMMENT, KIND_REPLY)


class Notification(db.Model):
    """Внутрішнє сповіщення: хтось (actor) щось зробив для recipient."""

    __tablename__ = "notifications"

    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(
        Enum(*KINDS, name="notification_kind", native_enum=False, create_constraint=True),
        nullable=False,
    )
    is_read: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False, index=True)

    recipient_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    post_id: Mapped[Optional[int]] = mapped_column(ForeignKey("posts.id", ondelete="CASCADE"))
    comment_id: Mapped[Optional[int]] = mapped_column(ForeignKey("comments.id", ondelete="CASCADE"))

    recipient = relationship(
        "User", foreign_keys=[recipient_id],
        backref=backref("notifications", cascade="all, delete-orphan", lazy="dynamic"),
    )
    actor = relationship(
        "User", foreign_keys=[actor_id],
        backref=backref("notifications_sent", cascade="all, delete-orphan", lazy="dynamic"),
    )
    post = relationship("Post", backref=backref("notifications", cascade="all, delete-orphan"))
    comment = relationship("Comment", backref=backref("notifications", cascade="all, delete-orphan"))

    @property
    def text(self) -> str:
        title = f"«{self.post.title}»" if self.post else ""
        return {
            KIND_FOLLOW: "підписується на вас",
            KIND_LIKE: f"вподобав(-ла) вашу публікацію {title}",
            KIND_COMMENT: f"прокоментував(-ла) вашу публікацію {title}",
            KIND_REPLY: f"відповів(-ла) на ваш коментар під {title}",
        }[self.kind]

    @property
    def url(self) -> str:
        if self.kind == KIND_FOLLOW:
            return url_for("users.public_profile", username=self.actor.username)
        anchor = "#comments" if self.kind in (KIND_COMMENT, KIND_REPLY) else ""
        return url_for("posts.detail_post", id=self.post_id) + anchor

    def __repr__(self):
        return f"<Notification {self.kind} for {self.recipient_id}>"
