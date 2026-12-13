from datetime import datetime, timezone
from typing import Optional

from flask_login import UserMixin
from sqlalchemy import CheckConstraint, Column, DateTime, Enum, ForeignKey, Integer, String, Table, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app import bcrypt, db, login_manager


ROLE_USER = "user"
ROLE_ADMIN = "admin"
ROLES = (ROLE_USER, ROLE_ADMIN)


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


@login_manager.user_loader
def user_loader(user_id):
    return db.session.get(User, int(user_id))


# Self-referential Many-to-Many: хто на кого підписаний.
follows = Table(
    "follows",
    db.Model.metadata,
    Column("follower_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("followed_id", Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
    Column("created_at", DateTime, default=utc_now, nullable=False),
    CheckConstraint("follower_id <> followed_id", name="ck_follows_not_self"),
)


class User(db.Model, UserMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    password: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[Optional[datetime]] = mapped_column(DateTime, default=utc_now)

    role: Mapped[str] = mapped_column(
        Enum(
            *ROLES,
            name="user_role",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
        ),
        default=ROLE_USER,
        server_default=ROLE_USER,
        nullable=False,
    )

    # One-to-One: розширений профіль.
    profile: Mapped[Optional["Profile"]] = relationship(
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )

    posts: Mapped[list["Post"]] = relationship(  # noqa: F821
        back_populates="user",
        cascade="all, delete-orphan",
    )

    comments: Mapped[list["Comment"]] = relationship(  # noqa: F821
        back_populates="user",
        cascade="all, delete-orphan",
    )

    liked_posts: Mapped[list["Post"]] = relationship(  # noqa: F821
        secondary="post_likes",
        back_populates="likers",
    )

    added_books: Mapped[list["Book"]] = relationship(  # noqa: F821
        back_populates="added_by",
    )

    following: Mapped[list["User"]] = relationship(
        secondary=follows,
        primaryjoin=lambda: User.id == follows.c.follower_id,
        secondaryjoin=lambda: User.id == follows.c.followed_id,
        back_populates="followers",
    )
    followers: Mapped[list["User"]] = relationship(
        secondary=follows,
        primaryjoin=lambda: User.id == follows.c.followed_id,
        secondaryjoin=lambda: User.id == follows.c.follower_id,
        back_populates="following",
    )

    # ---------- ролі / пароль ----------

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN

    def set_password(self, raw_password: str) -> None:
        self.password = bcrypt.generate_password_hash(raw_password).decode("utf-8")

    def check_password(self, raw_password: str) -> bool:
        return bcrypt.check_password_hash(self.password, raw_password)

    # ---------- профіль ----------

    @property
    def display_name(self) -> str:
        if self.profile and self.profile.display_name:
            return self.profile.display_name
        return self.username

    @property
    def avatar_path(self):
        if self.profile and self.profile.avatar:
            return f"avatars/{self.profile.avatar}"
        return None

    @property
    def initials(self) -> str:
        parts = self.display_name.split()
        letters = "".join(part[0] for part in parts[:2]) or self.username[:1]
        return letters.upper()

    def get_or_create_profile(self) -> "Profile":
        if self.profile is None:
            self.profile = Profile()
        return self.profile

    # ---------- підписки ----------

    def is_following(self, user) -> bool:
        if user is None or user.id is None:
            return False
        return db.session.execute(
            db.select(follows.c.follower_id).where(
                follows.c.follower_id == self.id,
                follows.c.followed_id == user.id,
            )
        ).first() is not None

    def follow(self, user) -> bool:
        """Повертає True, якщо підписка створена (False — вже існувала)."""
        if user.id == self.id:
            raise ValueError("Не можна підписатися на себе.")
        if self.is_following(user):
            return False
        self.following.append(user)
        return True

    def unfollow(self, user) -> bool:
        if not self.is_following(user):
            return False
        self.following.remove(user)
        return True

    def followers_count(self) -> int:
        return db.session.scalar(
            db.select(db.func.count()).select_from(follows).where(follows.c.followed_id == self.id)
        )

    def following_count(self) -> int:
        return db.session.scalar(
            db.select(db.func.count()).select_from(follows).where(follows.c.follower_id == self.id)
        )

    def __str__(self):
        return self.username

    def __repr__(self):
        return f"User({self.email!r})"


class Profile(db.Model):
    __tablename__ = "profiles"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    display_name: Mapped[Optional[str]] = mapped_column(String(60))
    bio: Mapped[Optional[str]] = mapped_column(Text)
    avatar: Mapped[Optional[str]] = mapped_column(String(64))
    reading_goal: Mapped[Optional[int]] = mapped_column(Integer)  # книг на рік
    email_notifications: Mapped[bool] = mapped_column(
        default=True, server_default=db.true(), nullable=False,
    )
    favorite_genre_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("genres.id", ondelete="SET NULL"),
    )

    user: Mapped["User"] = relationship(back_populates="profile")
    favorite_genre: Mapped[Optional["Genre"]] = relationship()  # noqa: F821

    def __repr__(self):
        return f"<Profile of user {self.user_id}>"
