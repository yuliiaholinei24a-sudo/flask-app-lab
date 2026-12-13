from flask import jsonify
from flask_login import current_user

from app import db, limiter
from app.books.models import SHELF_STATUSES, Book, ShelfEntry

from . import api_bp
from .errors import api_login_required, error_response, json_body


def shelf_counts(book_id):
    rows = db.session.execute(
        db.select(ShelfEntry.status, db.func.count())
        .where(ShelfEntry.book_id == book_id)
        .group_by(ShelfEntry.status)
    ).all()
    counts = {status: 0 for status in SHELF_STATUSES}
    counts.update(dict(rows))
    return counts


def shelf_state(book, entry, status=200):
    return jsonify({
        "book_id": book.id,
        "status": entry.status if entry else None,
        "status_label": entry.status_label if entry else None,
        "counts": shelf_counts(book.id),
    }), status


@api_bp.put("/books/<int:book_id>/shelf")
@api_login_required
@limiter.limit("60 per minute")
def put_on_shelf(book_id):
    book = db.get_or_404(Book, book_id, description="Книгу не знайдено.")
    status = json_body().get("status")
    if status not in SHELF_STATUSES:
        return error_response(422, "Невідома полиця. Допустимо: " + ", ".join(SHELF_STATUSES), field="status")

    entry = db.session.get(ShelfEntry, (current_user.id, book.id))
    created = entry is None
    if created:
        entry = ShelfEntry(user_id=current_user.id, book_id=book.id)
        db.session.add(entry)
    entry.set_status(status)
    db.session.commit()
    return shelf_state(book, entry, 201 if created else 200)


@api_bp.delete("/books/<int:book_id>/shelf")
@api_login_required
def remove_from_shelf(book_id):
    book = db.get_or_404(Book, book_id, description="Книгу не знайдено.")
    entry = db.session.get(ShelfEntry, (current_user.id, book.id))
    if entry:
        db.session.delete(entry)
        db.session.commit()
    return shelf_state(book, None)
