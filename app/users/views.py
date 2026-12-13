from urllib.parse import urlsplit

from flask import (
    abort,
    flash,
    make_response,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user

from sqlalchemy import func, or_

from app import db, limiter
from app.images import ImageUploadError, delete_image, save_image
from app.books.models import SHELF_STATUSES

from .models import Profile, User, follows
from .stats import reading_stats, shelf_counts

from . import user_bp
from .forms import LoginForm, ProfileForm, RegistrationForm


COOKIE_PREFIX = "lab4_"


def is_safe_redirect(target):
    """Дозволяє лише відносні шляхи в межах сайту (захист від open redirect)."""
    if not target:
        return False
    parsed = urlsplit(target)
    return not parsed.scheme and not parsed.netloc and target.startswith("/") and not target.startswith("//")


@user_bp.route("/hi/<string:name>")
def greetings(name):
    name = name.upper()
    age = request.args.get("age", None, int)

    return render_template(
        "users/hi.html",
        name=name,
        age=age,
    )


@user_bp.route("/admin")
def admin():
    return redirect(
        url_for("users.greetings", name="administrator", age=45)
    )


@user_bp.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("users.account"))

    form = RegistrationForm()

    if form.validate_on_submit():
        user = User(
            username=form.username.data,
            email=form.email.data,
            password="",
        )
        user.set_password(form.password.data)

        db.session.add(user)
        db.session.commit()

        flash(f"Account created for {form.username.data}!", "success")
        return redirect(url_for("users.login"))

    return render_template(
        "users/register.html",
        title="Register",
        form=form,
    )


@user_bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"])  # захист від перебору паролів
def login():
    if current_user.is_authenticated:
        return redirect(url_for("users.account"))

    form = LoginForm()

    if form.validate_on_submit():
        user = db.session.scalar(
            db.select(User).where(User.email == form.email.data)
        )

        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            session["username"] = user.username
            flash("You logged in successfully!", "success")

            next_page = request.args.get("next")
            if not is_safe_redirect(next_page):
                next_page = None
            return redirect(next_page or url_for("users.account"))

        flash("Error: Invalid email or password.", "danger")

    return render_template(
        "users/login.html",
        title="Login",
        form=form,
    )


PEOPLE_PER_PAGE = 12
PROFILE_POSTS_PER_PAGE = 9
AVATARS_FOLDER = "avatars"


def following_ids_of_current_user(users) -> set[int]:
    if not current_user.is_authenticated or not users:
        return set()
    return set(db.session.scalars(
        db.select(follows.c.followed_id).where(
            follows.c.follower_id == current_user.id,
            follows.c.followed_id.in_([u.id for u in users]),
        )
    ))


def get_user_or_404(username):
    return db.one_or_404(db.select(User).where(User.username == username))


@user_bp.route("/account")
@login_required
def account():
    return render_template(
        "users/account.html",
        title="Мій акаунт",
        user=current_user,
        followers_count=current_user.followers_count(),
        following_count=current_user.following_count(),
    )


@user_bp.route("/account/edit", methods=["GET", "POST"])
@login_required
def edit_profile():
    profile = current_user.get_or_create_profile()
    form = ProfileForm(obj=profile)

    if not form.is_submitted():
        form.favorite_genre_id.data = profile.favorite_genre_id or 0

    if form.validate_on_submit():
        try:
            new_avatar = save_image(form.avatar.data, AVATARS_FOLDER, max_size=(256, 256), square=True)
        except ImageUploadError as error:
            form.avatar.errors.append(str(error))
        else:
            if new_avatar or form.remove_avatar.data:
                delete_image(profile.avatar, AVATARS_FOLDER)
                profile.avatar = new_avatar

            profile.display_name = form.display_name.data or None
            profile.bio = form.bio.data or None
            profile.favorite_genre_id = form.favorite_genre_id.data or None
            profile.email_notifications = form.email_notifications.data
            profile.reading_goal = form.reading_goal.data or None
            db.session.commit()

            flash("Профіль оновлено.", "success")
            return redirect(url_for("users.public_profile", username=current_user.username))

    return render_template(
        "users/edit_profile.html",
        title="Редагування профілю",
        form=form,
        profile=profile,
    )


@user_bp.route("/list")
def users_list():
    query = request.args.get("q", "").strip().lstrip("@")

    stmt = db.select(User).outerjoin(Profile).order_by(User.username)
    if query:
        pattern = f"%{query}%"
        stmt = stmt.where(or_(User.username.ilike(pattern), Profile.display_name.ilike(pattern)))

    pagination = db.paginate(stmt, per_page=PEOPLE_PER_PAGE, error_out=False)

    suggestions = []
    if current_user.is_authenticated and not query and pagination.page == 1:
        from app.recommendations import suggested_people

        suggestions = suggested_people(current_user, limit=3)

    return render_template(
        "users/users_list.html",
        title="Читачі",
        suggestions=suggestions,
        heading="Читачі",
        pagination=pagination,
        users=pagination.items,
        following_ids=following_ids_of_current_user(pagination.items),
        query=query,
        searchable=True,
    )


@user_bp.route("/u/<username>")
def public_profile(username):
    from app.posts.helpers import liked_post_ids
    from app.posts.models import POST_REVIEW, Post

    user = get_user_or_404(username)
    is_owner = current_user.is_authenticated and current_user.id == user.id

    stmt = db.select(Post).where(Post.user_id == user.id)
    if not is_owner:
        stmt = stmt.where(Post.is_active.is_(True))
    stmt = stmt.order_by(Post.posted.desc(), Post.id.desc())

    pagination = db.paginate(stmt, per_page=PROFILE_POSTS_PER_PAGE, error_out=False)

    reviews_count = db.session.scalar(
        db.select(func.count(Post.id)).where(
            Post.user_id == user.id, Post.post_type == POST_REVIEW, Post.is_active.is_(True),
        )
    )

    return render_template(
        "users/public_profile.html",
        title=user.display_name,
        profile_user=user,
        is_owner=is_owner,
        is_following=current_user.is_authenticated and current_user.is_following(user),
        pagination=pagination,
        posts=pagination.items,
        liked_ids=liked_post_ids(pagination.items),
        followers_count=user.followers_count(),
        following_count=user.following_count(),
        reviews_count=reviews_count,
        shelves=shelf_counts(user),
        stats=reading_stats(user),
        shelf_labels=SHELF_STATUSES,
    )


SHELF_PAGE_SIZE = 24


@user_bp.route("/u/<username>/shelf/<status>")
def shelf(username, status):
    from app.books.models import Book, ShelfEntry

    if status not in SHELF_STATUSES:
        abort(404)
    user = get_user_or_404(username)

    stmt = (
        db.select(ShelfEntry)
        .join(Book)
        .where(ShelfEntry.user_id == user.id, ShelfEntry.status == status)
        .order_by(ShelfEntry.updated_at.desc())
    )
    pagination = db.paginate(stmt, per_page=SHELF_PAGE_SIZE, error_out=False)

    return render_template(
        "users/shelf.html",
        title=f"{SHELF_STATUSES[status]} · {user.display_name}",
        profile_user=user,
        status=status,
        shelf_labels=SHELF_STATUSES,
        shelves=shelf_counts(user),
        pagination=pagination,
        entries=pagination.items,
    )


def people_page(user, relation):
    if relation == "followers":
        stmt = (
            db.select(User).join(follows, follows.c.follower_id == User.id)
            .where(follows.c.followed_id == user.id)
        )
        heading = f"Підписники {user.display_name}"
    else:
        stmt = (
            db.select(User).join(follows, follows.c.followed_id == User.id)
            .where(follows.c.follower_id == user.id)
        )
        heading = f"{user.display_name} читає"

    stmt = stmt.order_by(follows.c.created_at.desc())
    pagination = db.paginate(stmt, per_page=PEOPLE_PER_PAGE, error_out=False)

    return render_template(
        "users/users_list.html",
        title=heading,
        heading=heading,
        back_user=user,
        pagination=pagination,
        users=pagination.items,
        following_ids=following_ids_of_current_user(pagination.items),
        query="",
        searchable=False,
    )


@user_bp.route("/u/<username>/followers")
def followers(username):
    return people_page(get_user_or_404(username), "followers")


@user_bp.route("/u/<username>/following")
def following(username):
    return people_page(get_user_or_404(username), "following")


@user_bp.route("/logout", methods=["GET", "POST"])
@login_required
def logout():
    logout_user()
    session.pop("username", None)
    flash("You have been logged out.", "info")
    return redirect(url_for("users.login"))


@user_bp.route("/profile")
@login_required
def profile():
    cookies = {
        key: value
        for key, value in request.cookies.items()
        if key.startswith(COOKIE_PREFIX)
    }

    return render_template(
        "users/profile.html",
        title="Профіль",
        username=current_user.username,
        cookies=cookies,
        theme=session.get("theme", "light"),
    )


@user_bp.route("/cookies/add", methods=["POST"])
@login_required
def add_cookie():
    key = request.form.get("key", "").strip()
    value = request.form.get("value", "")
    max_age = request.form.get("max_age", "").strip()

    if not key or not max_age:
        flash("Заповніть усі обов'язкові поля", "danger")
        return redirect(url_for("users.profile"))

    try:
        max_age = int(max_age)
    except ValueError:
        flash("Термін дії має бути цілим числом", "danger")
        return redirect(url_for("users.profile"))

    if not 1 <= max_age <= 34560000:
        flash("Термін дії має бути від 1 до 34560000 секунд", "danger")
        return redirect(url_for("users.profile"))

    response = make_response(redirect(url_for("users.profile")))
    response.set_cookie(
        f"{COOKIE_PREFIX}{key}",
        value,
        max_age=max_age,
        httponly=True,
        samesite="Lax",
    )

    flash("Cookie є", "success")
    return response


@user_bp.route("/cookies/delete", methods=["POST"])
@login_required
def delete_cookie():
    key = request.form.get("key", "").strip()
    cookie_name = f"{COOKIE_PREFIX}{key}"

    if not key or cookie_name not in request.cookies:
        flash("Cookie з таким ключем не знайдено", "danger")
        return redirect(url_for("users.profile"))

    response = make_response(redirect(url_for("users.profile")))
    response.delete_cookie(cookie_name)

    flash("Cookie успішно видалено", "success")
    return response


@user_bp.route("/cookies/delete-all", methods=["POST"])
@login_required
def delete_all_cookies():
    response = make_response(redirect(url_for("users.profile")))

    for key in request.cookies:
        if key.startswith(COOKIE_PREFIX):
            response.delete_cookie(key)

    flash("Усі додані cookies видалено", "success")
    return response


@user_bp.route("/theme/<string:theme>", methods=["POST"])
@login_required
def change_theme(theme):
    if theme not in ("light", "dark"):
        flash("Невідома кольорова тема", "danger")
        return redirect(url_for("users.profile"))

    session["theme"] = theme
    flash("Кольорову тему змінено", "success")
    return redirect(url_for("users.profile"))