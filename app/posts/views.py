from flask import abort, current_app, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload, selectinload

from app import db
from app.books.models import Book
from app.images import ImageUploadError, delete_image, save_image
from app.text import prepare_post_html
from app.users.permissions import require_owner_or_admin

from . import post_bp
from .forms import DeletePostForm, PostForm, parse_tags
from app.users.models import follows

from .helpers import liked_post_ids
from .models import POST_REVIEW, POST_TYPES, Post, Tag


POSTS_PER_PAGE = 9
POSTS_FOLDER = "posts"


# ---------- helpers ----------

def resolve_tags(names):
    """Повертає об'єкти Tag для імен; відсутні теги створює."""
    tags = []
    for name in names:
        tag = db.session.scalar(db.select(Tag).where(func.lower(Tag.name) == name))
        if tag is None:
            tag = Tag(name=name)
            db.session.add(tag)
        tags.append(tag)
    return tags


def fill_post_from_form(post, form):
    post.title = form.title.data
    post.content = prepare_post_html(form.content.data)
    post.posted = form.publish_date.data
    post.post_type = form.post_type.data
    post.rating = form.rating.data if form.post_type.data == POST_REVIEW else None
    post.book_id = form.book_id.data or None
    post.is_active = form.enabled.data
    post.tags = resolve_tags(parse_tags(form.tags.data))


def store_uploaded_image(form):
    """Зберігає зображення з форми. Повертає (ім'я файлу | None, чи успішно)."""
    try:
        return save_image(form.image.data, POSTS_FOLDER, max_size=(1200, 1200)), True
    except ImageUploadError as error:
        form.image.errors.append(str(error))
        return None, False


def feed_query():
    return db.select(Post).options(
        joinedload(Post.user),
        joinedload(Post.book),
        selectinload(Post.tags),
    )


# ---------- views ----------

@post_bp.route("")
def all_posts():
    query = request.args.get("q", "").strip()
    post_type = request.args.get("type", "").strip()
    tag_name = request.args.get("tag", "").strip().lstrip("#").lower()
    scope = request.args.get("scope", "all")

    stmt = feed_query().where(Post.is_active.is_(True))

    if scope == "following":
        if not current_user.is_authenticated:
            return current_app.login_manager.unauthorized()
        # Персоналізована стрічка: пости тих, на кого підписаний, і власні.
        followed_ids = db.select(follows.c.followed_id).where(follows.c.follower_id == current_user.id)
        stmt = stmt.where(or_(Post.user_id.in_(followed_ids), Post.user_id == current_user.id))
    else:
        scope = "all"

    if query:
        pattern = f"%{query}%"
        stmt = stmt.where(or_(Post.title.ilike(pattern), Post.content.ilike(pattern)))

    if post_type in POST_TYPES:
        stmt = stmt.where(Post.post_type == post_type)
    else:
        post_type = ""

    if tag_name:
        stmt = stmt.where(Post.tags.any(func.lower(Tag.name) == tag_name))

    stmt = stmt.order_by(Post.posted.desc(), Post.id.desc())
    pagination = db.paginate(stmt, per_page=POSTS_PER_PAGE, error_out=False)

    return render_template(
        "posts/all_posts.html",
        title="Стрічка",
        pagination=pagination,
        posts=pagination.items,
        liked_ids=liked_post_ids(pagination.items),
        scope=scope,
        query=query,
        post_type=post_type,
        tag_name=tag_name,
        post_types=POST_TYPES,
    )


@post_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_post():
    form = PostForm()

    if not form.is_submitted():
        requested_type = request.args.get("type")
        if requested_type in POST_TYPES:
            form.post_type.data = requested_type

        requested_book = request.args.get("book_id", type=int)
        if requested_book and db.session.get(Book, requested_book):
            form.book_id.data = requested_book

    if form.validate_on_submit():
        image, ok = store_uploaded_image(form)

        if ok:
            post = Post(user_id=current_user.id, image=image)
            fill_post_from_form(post, form)

            db.session.add(post)
            db.session.commit()

            current_app.logger.info("Post %s created by user %s", post.id, current_user.id)
            flash("Публікацію створено.", "success")
            return redirect(url_for("posts.detail_post", id=post.id))

    return render_template(
        "posts/add_post.html",
        title="Нова публікація",
        form=form,
        post=None,
    )


@post_bp.route("/<int:id>")
def detail_post(id):
    post = db.get_or_404(Post, id)

    # Чернетку бачать лише автор та адміністратор.
    if not post.is_active and not post.can_be_edited_by(current_user):
        abort(404)

    return render_template(
        "posts/detail_post.html",
        title=post.title,
        post=post,
        can_edit=post.can_be_edited_by(current_user),
        liked=post.id in liked_post_ids([post]),
    )


@post_bp.route("/<int:id>/update", methods=["GET", "POST"])
@login_required
def update_post(id):
    post = db.get_or_404(Post, id)
    require_owner_or_admin(post.user_id)

    form = PostForm(obj=post)

    if not form.is_submitted():
        form.enabled.data = post.is_active
        form.publish_date.data = post.posted
        form.book_id.data = post.book_id or 0
        form.rating.data = post.rating or 0
        form.tags.data = ", ".join(f"#{tag.name}" for tag in post.tags)

    if form.validate_on_submit():
        new_image, ok = store_uploaded_image(form)

        if ok:
            if new_image or form.remove_image.data:
                delete_image(post.image, POSTS_FOLDER)
                post.image = new_image

            fill_post_from_form(post, form)
            db.session.commit()

            flash("Публікацію оновлено.", "success")
            return redirect(url_for("posts.detail_post", id=post.id))

    return render_template(
        "posts/add_post.html",
        title="Редагування публікації",
        form=form,
        post=post,
    )


@post_bp.route("/<int:id>/delete", methods=["GET", "POST"])
@login_required
def delete_post(id):
    post = db.get_or_404(Post, id)
    require_owner_or_admin(post.user_id)

    form = DeletePostForm()

    if form.validate_on_submit():
        image = post.image
        db.session.delete(post)
        db.session.commit()
        delete_image(image, POSTS_FOLDER)

        current_app.logger.info("Post %s deleted by user %s", id, current_user.id)
        flash("Публікацію видалено.", "success")
        return redirect(url_for("posts.all_posts"))

    return render_template(
        "posts/delete_confirm.html",
        title="Видалення публікації",
        form=form,
        post=post,
    )
