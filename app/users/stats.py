"""Статистика читання користувача (для графіків Chart.js у профілі)."""
from datetime import datetime

from app import db
from app.books.models import SHELF_READ, SHELF_STATUSES, Book, Genre, ShelfEntry, utc_now

MONTHS = ["Січ", "Лют", "Бер", "Кві", "Тра", "Чер", "Лип", "Сер", "Вер", "Жов", "Лис", "Гру"]
TOP_GENRES = 6


def shelf_counts(user) -> dict:
    rows = db.session.execute(
        db.select(ShelfEntry.status, db.func.count())
        .where(ShelfEntry.user_id == user.id)
        .group_by(ShelfEntry.status)
    ).all()
    counts = {status: 0 for status in SHELF_STATUSES}
    counts.update(dict(rows))
    return counts


def reading_stats(user, year=None) -> dict:
    year = year or utc_now().year
    finished = db.session.scalars(
        db.select(ShelfEntry.finished_at).where(
            ShelfEntry.user_id == user.id,
            ShelfEntry.status == SHELF_READ,
            ShelfEntry.finished_at >= datetime(year, 1, 1),
            ShelfEntry.finished_at < datetime(year + 1, 1, 1),
        )
    ).all()

    monthly = [0] * 12
    for date in finished:
        monthly[date.month - 1] += 1

    genre_rows = db.session.execute(
        db.select(Genre.name, db.func.count())
        .join(Book, Book.genre_id == Genre.id)
        .join(ShelfEntry, ShelfEntry.book_id == Book.id)
        .where(ShelfEntry.user_id == user.id, ShelfEntry.status == SHELF_READ)
        .group_by(Genre.name)
        .order_by(db.func.count().desc(), Genre.name)
    ).all()
    genres = [{"name": name, "count": count} for name, count in genre_rows[:TOP_GENRES]]
    other = sum(count for _, count in genre_rows[TOP_GENRES:])
    if other:
        genres.append({"name": "Інші", "count": other})

    goal = user.profile.reading_goal if user.profile else None
    read_this_year = len(finished)

    return {
        "year": year,
        "months": MONTHS,
        "monthly": monthly,
        "genres": genres,
        "read_this_year": read_this_year,
        "goal": goal,
        "goal_percent": min(100, round(read_this_year * 100 / goal)) if goal else None,
    }
