from flask import current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_

from app import db
from app.images import ImageUploadError, delete_image, save_image
from app.users.permissions import admin_required, require_owner_or_admin

from . import COVERS_FOLDER, book_bp
from .forms import BookForm, DeleteBookForm
from .models import SHELF_STATUSES, Book, Genre, ShelfEntry


BOOKS_PER_PAGE = 9


@book_bp.route("/")
def book_list():
    query = request.args.get("q", "").strip()
    genre_slug = request.args.get("genre", "").strip()

    stmt = db.select(Book).order_by(Book.title, Book.id)

    if query:
        # Параметризований запит SQLAlchemy — захист від SQL-ін'єкцій.
        pattern = f"%{query}%"
        stmt = stmt.where(or_(Book.title.ilike(pattern), Book.author.ilike(pattern)))

    current_genre = None
    if genre_slug:
        current_genre = db.session.scalar(db.select(Genre).where(Genre.slug == genre_slug))
        if current_genre:
            stmt = stmt.where(Book.genre_id == current_genre.id)

    pagination = db.paginate(stmt, per_page=BOOKS_PER_PAGE, error_out=False)
    genres = db.session.scalars(db.select(Genre).order_by(Genre.name)).all()

    recommended = []
    if current_user.is_authenticated and not query and not current_genre and pagination.page == 1:
        from app.recommendations import recommended_books

        recommended = recommended_books(current_user, limit=6)

    return render_template(
        "books/book_list.html",
        title="Каталог книг",
        pagination=pagination,
        books=pagination.items,
        genres=genres,
        current_genre=current_genre,
        query=query,
        recommended=recommended,
    )


@book_bp.route("/<int:book_id>")
def book_detail(book_id):
    book = db.get_or_404(Book, book_id)

    from app.api.shelves import shelf_counts
    from app.posts.helpers import liked_post_ids
    from app.recommendations import similar_books
    from app.posts.models import POST_REVIEW, Post

    visible = db.select(Post).where(Post.book_id == book.id, Post.is_active.is_(True))

    avg_rating, reviews_count = db.session.execute(
        db.select(func.avg(Post.rating), func.count(Post.id))
        .where(Post.book_id == book.id, Post.is_active.is_(True), Post.post_type == POST_REVIEW)
    ).one()

    posts = db.session.scalars(
        visible.order_by(Post.posted.desc(), Post.id.desc()).limit(6)
    ).all()

    return render_template(
        "books/book_detail.html",
        title=book.title,
        book=book,
        posts=posts,
        liked_ids=liked_post_ids(posts),
        shelf_counts=shelf_counts(book.id),
        my_shelf=(db.session.get(ShelfEntry, (current_user.id, book.id)) if current_user.is_authenticated else None),
        shelf_statuses=SHELF_STATUSES,
        similar=similar_books(book),
        avg_rating=round(avg_rating, 1) if avg_rating else None,
        reviews_count=reviews_count,
        can_edit=book.can_be_edited_by(current_user),
        can_delete=current_user.is_authenticated and current_user.is_admin,
        delete_form=DeleteBookForm(),
    )


@book_bp.route("/add", methods=["GET", "POST"])
@login_required
def book_add():
    form = BookForm()

    if form.validate_on_submit():
        try:
            cover = save_image(form.cover.data, COVERS_FOLDER, max_size=(600, 900))
        except ImageUploadError as error:
            form.cover.errors.append(str(error))
        else:
            book = Book(
                title=form.title.data,
                author=form.author.data,
                description=form.description.data,
                published_year=form.published_year.data,
                genre_id=form.genre_id.data,
                cover=cover,
                added_by_id=current_user.id,
            )
            db.session.add(book)
            db.session.commit()

            current_app.logger.info("Book %s added by user %s", book.id, current_user.id)
            flash("Книгу додано до каталогу.", "success")
            return redirect(url_for("books.book_detail", book_id=book.id))

    return render_template(
        "books/book_form.html",
        title="Додати книгу",
        form=form,
        book=None,
    )


@book_bp.route("/<int:book_id>/edit", methods=["GET", "POST"])
@login_required
def book_edit(book_id):
    book = db.get_or_404(Book, book_id)
    require_owner_or_admin(book.added_by_id)

    form = BookForm(obj=book)

    if form.validate_on_submit():
        try:
            new_cover = save_image(form.cover.data, COVERS_FOLDER, max_size=(600, 900))
        except ImageUploadError as error:
            form.cover.errors.append(str(error))
        else:
            if new_cover:
                delete_image(book.cover, COVERS_FOLDER)
                book.cover = new_cover

            book.title = form.title.data
            book.author = form.author.data
            book.description = form.description.data
            book.published_year = form.published_year.data
            book.genre_id = form.genre_id.data
            db.session.commit()

            flash("Книгу оновлено.", "success")
            return redirect(url_for("books.book_detail", book_id=book.id))

    return render_template(
        "books/book_form.html",
        title="Редагувати книгу",
        form=form,
        book=book,
    )


@book_bp.route("/<int:book_id>/delete", methods=["POST"])
@admin_required
def book_delete(book_id):
    book = db.get_or_404(Book, book_id)
    form = DeleteBookForm()

    if form.validate_on_submit():
        cover = book.cover
        db.session.delete(book)
        db.session.commit()
        delete_image(cover, COVERS_FOLDER)

        current_app.logger.info("Book %s deleted by admin %s", book_id, current_user.id)
        flash("Книгу видалено.", "success")

    return redirect(url_for("books.book_list"))
