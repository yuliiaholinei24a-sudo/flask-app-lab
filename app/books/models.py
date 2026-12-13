from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, backref, mapped_column, relationship

from app import db


def utc_now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Genre(db.Model):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    slug: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)

    books: Mapped[list["Book"]] = relationship(back_populates="genre")

    def __str__(self):
        return self.name

    def __repr__(self):
        return f"<Genre {self.name!r}>"


class Book(db.Model):
    __tablename__ = "books"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    author: Mapped[str] = mapped_column(String(150), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    published_year: Mapped[Optional[int]] = mapped_column(Integer)
    cover: Mapped[Optional[str]] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)

    genre_id: Mapped[int] = mapped_column(ForeignKey("genres.id"), nullable=False)
    genre: Mapped["Genre"] = relationship(back_populates="books")

    added_by_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
    )
    added_by: Mapped[Optional["User"]] = relationship(  # noqa: F821
        back_populates="added_books",
    )

    posts: Mapped[list["Post"]] = relationship(back_populates="book")  # noqa: F821

    @property
    def cover_path(self):
        """Шлях до обкладинки відносно UPLOAD_FOLDER (або None)."""
        return f"covers/{self.cover}" if self.cover else None

    def can_be_edited_by(self, user) -> bool:
        if user is None or not user.is_authenticated:
            return False
        return user.is_admin or user.id == self.added_by_id

    def __str__(self):
        return self.title

    def __repr__(self):
        return f"<Book {self.id}: {self.title!r}>"


SHELF_WANT = "want"
SHELF_READING = "reading"
SHELF_READ = "read"
SHELF_STATUSES = {
    SHELF_WANT: "Хочу прочитати",
    SHELF_READING: "Читаю",
    SHELF_READ: "Прочитано",
}


class ShelfEntry(db.Model):
    """Association Object (Many-to-Many з даними): книга на полиці користувача."""

    __tablename__ = "shelf_entries"

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(
        Enum(*SHELF_STATUSES, name="shelf_status", native_enum=False, create_constraint=True),
        nullable=False,
        index=True,
    )
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now, nullable=False)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime)

    user = relationship("User", backref=backref("shelf_entries", cascade="all, delete-orphan", lazy="dynamic"))
    book = relationship("Book", backref=backref("shelf_entries", cascade="all, delete-orphan", lazy="dynamic"))

    @property
    def status_label(self) -> str:
        return SHELF_STATUSES[self.status]

    def set_status(self, status: str) -> None:
        self.status = status
        self.updated_at = utc_now()
        if status == SHELF_READ:
            self.finished_at = self.finished_at or utc_now()
        else:
            self.finished_at = None

    def __repr__(self):
        return f"<ShelfEntry user={self.user_id} book={self.book_id} {self.status}>"
