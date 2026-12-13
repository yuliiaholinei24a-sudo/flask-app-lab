from flask import abort, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from app import db
from app.users.permissions import require_owner_or_admin

from . import post_bp
from .forms import DeletePostForm, PostForm
from .models import Post, Tag


def get_selected_tags(form):
    if not form.tags.data:
        return []

    return db.session.scalars(
        db.select(Tag).where(Tag.id.in_(form.tags.data))
    ).all()


@post_bp.route("")
def all_posts():
    stmt = (
        db.select(Post)
        .where(Post.is_active.is_(True))
        .order_by(Post.posted.desc(), Post.id.desc())
    )

    posts = db.session.scalars(stmt).all()

    return render_template(
        "posts/all_posts.html",
        title="Пости",
        posts=posts,
    )


@post_bp.route("/create", methods=["GET", "POST"])
@login_required
def create_post():
    form = PostForm()

    if form.validate_on_submit():
        post = Post(
            title=form.title.data,
            content=form.content.data,
            posted=form.publish_date.data,
            category=form.category.data,
            is_active=form.enabled.data,
            user_id=current_user.id,
            tags=get_selected_tags(form),
        )

        db.session.add(post)
        db.session.commit()

        flash("Пост успішно створено.", "success")

        return redirect(
            url_for("posts.detail_post", id=post.id)
        )

    return render_template(
        "posts/add_post.html",
        title="Створення поста",
        form=form,
        post=None,
    )


@post_bp.route("/<int:id>")
def detail_post(id):
    post = db.get_or_404(Post, id)

    # Прихований пост бачать лише автор та адміністратор.
    if not post.is_active and not post.can_be_edited_by(current_user):
        abort(404)

    return render_template(
        "posts/detail_post.html",
        title=post.title,
        post=post,
        can_edit=post.can_be_edited_by(current_user),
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
        form.tags.data = [tag.id for tag in post.tags]

    if form.validate_on_submit():
        post.title = form.title.data
        post.content = form.content.data
        post.posted = form.publish_date.data
        post.category = form.category.data
        post.is_active = form.enabled.data
        post.tags = get_selected_tags(form)

        db.session.commit()

        flash("Пост успішно оновлено.", "success")

        return redirect(
            url_for("posts.detail_post", id=post.id)
        )

    return render_template(
        "posts/add_post.html",
        title="Редагування поста",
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
        db.session.delete(post)
        db.session.commit()

        flash("Пост успішно видалено.", "success")

        return redirect(url_for("posts.all_posts"))

    return render_template(
        "posts/delete_confirm.html",
        title="Видалення поста",
        form=form,
        post=post,
    )
