"""Прості рекомендації на основі даних застосунку (без зовнішніх сервісів)."""
from sqlalchemy import func

from app import db
from app.books.models import SHELF_READ, SHELF_READING, Book, ShelfEntry
from app.posts.models import POST_REVIEW, Post
from app.users.models import User, follows


def _book_popularity():
    """Підзапити: кількість читачів на полицях і середня оцінка рецензій."""
    readers = (
        db.select(ShelfEntry.book_id, func.count().label("readers"))
        .group_by(ShelfEntry.book_id).subquery()
    )
    ratings = (
        db.select(Post.book_id, func.avg(Post.rating).label("avg_rating"))
        .where(Post.post_type == POST_REVIEW, Post.is_active.is_(True))
        .group_by(Post.book_id).subquery()
    )
    return readers, ratings


def _ranked(stmt):
    readers, ratings = _book_popularity()
    return (
        stmt.outerjoin(readers, readers.c.book_id == Book.id)
        .outerjoin(ratings, ratings.c.book_id == Book.id)
        .order_by(
            func.coalesce(ratings.c.avg_rating, 0).desc(),
            func.coalesce(readers.c.readers, 0).desc(),
            Book.title,
        )
    )


def similar_books(book, limit=4):
    """Книги того ж жанру, найпопулярніші першими."""
    stmt = db.select(Book).where(Book.genre_id == book.genre_id, Book.id != book.id)
    return db.session.scalars(_ranked(stmt).limit(limit)).all()


def recommended_books(user, limit=6):
    """Жанри, які людина читає (+ улюблений), мінус книги, що вже на її полицях."""
    genre_ids = set(db.session.scalars(
        db.select(Book.genre_id).join(ShelfEntry, ShelfEntry.book_id == Book.id)
        .where(ShelfEntry.user_id == user.id, ShelfEntry.status.in_([SHELF_READ, SHELF_READING]))
    ))
    if user.profile and user.profile.favorite_genre_id:
        genre_ids.add(user.profile.favorite_genre_id)

    on_shelves = db.select(ShelfEntry.book_id).where(ShelfEntry.user_id == user.id)
    stmt = db.select(Book).where(Book.id.not_in(on_shelves))
    if genre_ids:
        stmt = stmt.where(Book.genre_id.in_(genre_ids))

    books = db.session.scalars(_ranked(stmt).limit(limit)).all()
    if not books and genre_ids:  # у улюблених жанрах усе прочитано — беремо загальний топ
        books = db.session.scalars(_ranked(db.select(Book).where(Book.id.not_in(on_shelves))).limit(limit)).all()
    return books


def suggested_people(user, limit=3):
    """«Друзі друзів»: на кого підписані ті, на кого підписаний користувач."""
    mine = db.select(follows.c.followed_id).where(follows.c.follower_id == user.id)
    second = follows.alias("second")

    stmt = (
        db.select(User, func.count().label("mutual"))
        .join(second, second.c.followed_id == User.id)
        .where(second.c.follower_id.in_(mine), User.id != user.id, User.id.not_in(mine))
        .group_by(User.id)
        .order_by(func.count().desc(), User.username)
        .limit(limit)
    )
    people = [row.User for row in db.session.execute(stmt)]

    if len(people) < limit:  # доповнюємо найпопулярнішими
        exclude = {user.id, *(p.id for p in people)}
        popular = (
            db.select(User)
            .outerjoin(follows, follows.c.followed_id == User.id)
            .where(User.id.not_in(exclude), User.id.not_in(mine))
            .group_by(User.id)
            .order_by(func.count(follows.c.follower_id).desc(), User.username)
            .limit(limit - len(people))
        )
        people += db.session.scalars(popular).all()
    return people
