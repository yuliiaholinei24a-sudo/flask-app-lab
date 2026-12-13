"""Адміністративна панель (Flask-Admin): користувачі, публікації, коментарі, каталог."""
from flask import abort, flash, redirect, request, url_for
from flask_admin import Admin, AdminIndexView, expose
from flask_admin.actions import action
from flask_admin.contrib.sqla import ModelView
from flask_admin.theme import Bootstrap4Theme
from flask_login import current_user
from flask_wtf import FlaskForm
from wtforms.validators import ValidationError

from app import db
from app.text import clean_html


class AdminForm(FlaskForm):
    """FlaskForm (CSRF-токен Flask-WTF) + атрибут _obj, який потрібен валідатору
    унікальності Flask-Admin, щоб не вважати дублікатом сам редагований запис."""

    def __init__(self, *args, **kwargs):
        self._obj = kwargs.get("obj")
        super().__init__(*args, **kwargs)


class AdminOnlyMixin:
    form_base_class = AdminForm
    page_size = 25

    def is_accessible(self):
        return current_user.is_authenticated and current_user.is_admin

    def inaccessible_callback(self, name, **kwargs):
        if not current_user.is_authenticated:
            return redirect(url_for("users.login", next=request.url))
        abort(403)


class DashboardView(AdminOnlyMixin, AdminIndexView):
    @expose("/")
    def index(self):
        from app.books.models import Book
        from app.notifications.models import Notification
        from app.posts.models import Comment, Post
        from app.users.models import User

        def count(model, *where):
            return db.session.scalar(db.select(db.func.count()).select_from(model).where(*where))

        stats = [
            ("Читачів", count(User), "user.index_view"),
            ("Публікацій", count(Post), "post.index_view"),
            ("Чернеток / прихованих", count(Post, Post.is_active.is_(False)), "post.index_view"),
            ("Коментарів", count(Comment, Comment.is_deleted.is_(False)), "comment.index_view"),
            ("Книг у каталозі", count(Book), "book.index_view"),
            ("Сповіщень", count(Notification), None),
        ]
        latest_posts = db.session.scalars(db.select(Post).order_by(Post.id.desc()).limit(5)).all()
        latest_users = db.session.scalars(db.select(User).order_by(User.id.desc()).limit(5)).all()
        return self.render("admin/dashboard.html", stats=stats, latest_posts=latest_posts, latest_users=latest_users)


class UserAdmin(AdminOnlyMixin, ModelView):
    can_create = False
    column_list = ("id", "username", "email", "role", "created_at")
    column_labels = {"username": "Нікнейм", "role": "Роль", "created_at": "Зареєстровано"}
    column_searchable_list = ("username", "email")
    column_filters = ("role",)
    column_default_sort = ("id", True)
    form_columns = ("username", "email", "role")

    def on_model_change(self, form, model, is_created):
        if model.id == current_user.id and model.role != "admin":
            raise ValidationError("Не можна зняти роль адміністратора із самого себе.")

    def on_model_delete(self, model):
        if model.id == current_user.id:
            raise ValidationError("Не можна видалити власний акаунт з адмінки.")


class PostAdmin(AdminOnlyMixin, ModelView):
    can_create = False
    column_list = ("id", "title", "post_type", "user", "book", "rating", "is_active", "posted")
    column_labels = {
        "title": "Заголовок", "post_type": "Тип", "user": "Автор", "book": "Книга",
        "rating": "Оцінка", "is_active": "Опубліковано", "posted": "Дата",
    }
    column_searchable_list = ("title",)
    column_filters = ("post_type", "is_active", "rating")
    column_default_sort = ("posted", True)
    form_columns = ("title", "post_type", "rating", "book", "tags", "is_active", "content")

    def on_model_change(self, form, model, is_created):
        model.content = clean_html(model.content)   # навіть адмін не вставить скрипт

    @action("hide", "Приховати", "Приховати обрані публікації?")
    def action_hide(self, ids):
        self._set_active(ids, False)

    @action("publish", "Опублікувати", "Опублікувати обрані публікації?")
    def action_publish(self, ids):
        self._set_active(ids, True)

    def _set_active(self, ids, value):
        from app.posts.models import Post

        db.session.execute(db.update(Post).where(Post.id.in_([int(i) for i in ids])).values(is_active=value))
        db.session.commit()
        flash(f"Оновлено публікацій: {len(ids)}.", "success")


class CommentAdmin(AdminOnlyMixin, ModelView):
    can_create = False
    can_edit = False
    column_list = ("id", "user", "post", "content", "is_deleted", "created_at")
    column_labels = {"user": "Автор", "post": "Публікація", "content": "Текст", "is_deleted": "Видалено", "created_at": "Дата"}
    column_searchable_list = ("content",)
    column_filters = ("is_deleted",)
    column_default_sort = ("created_at", True)
    column_formatters = {"content": lambda v, c, m, p: (m.content or "")[:120]}


class BookAdmin(AdminOnlyMixin, ModelView):
    column_list = ("id", "title", "author", "genre", "published_year", "added_by", "created_at")
    column_labels = {"title": "Назва", "author": "Автор", "genre": "Жанр", "published_year": "Рік", "added_by": "Додав(ла)"}
    column_searchable_list = ("title", "author")
    column_filters = ("genre.name", "published_year")
    form_columns = ("title", "author", "description", "published_year", "genre")


class GenreAdmin(AdminOnlyMixin, ModelView):
    column_list = ("id", "name", "slug")
    form_columns = ("name", "slug")

    def on_model_delete(self, model):
        if model.books:
            raise ValidationError("Жанр використовується книгами — спершу змініть їм жанр.")


class TagAdmin(AdminOnlyMixin, ModelView):
    column_list = ("id", "name")
    column_searchable_list = ("name",)
    form_columns = ("name",)


def setup_admin(app):
    from app.books.models import Book, Genre
    from app.posts.models import Comment, Post, Tag
    from app.users.models import User

    admin = Admin(
        app,
        name=app.config["SITE_NAME"],
        index_view=DashboardView(name="Огляд", url="/admin"),
        theme=Bootstrap4Theme(base_template="admin/cozy_base.html"),
    )
    admin.add_view(UserAdmin(User, db.session, name="Читачі", endpoint="user"))
    admin.add_view(PostAdmin(Post, db.session, name="Публікації", endpoint="post"))
    admin.add_view(CommentAdmin(Comment, db.session, name="Коментарі", endpoint="comment"))
    admin.add_view(BookAdmin(Book, db.session, name="Книги", endpoint="book", category="Каталог"))
    admin.add_view(GenreAdmin(Genre, db.session, name="Жанри", endpoint="genre", category="Каталог"))
    admin.add_view(TagAdmin(Tag, db.session, name="Теги", endpoint="tag", category="Каталог"))
    return admin
