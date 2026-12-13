from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileSize
from wtforms import BooleanField, IntegerField, PasswordField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Email, EqualTo, Length, NumberRange, Optional, Regexp, ValidationError

from app.images import ALLOWED_EXTENSIONS, MAX_FILE_SIZE

from app import db
from .models import User


class RegistrationForm(FlaskForm):
    username = StringField(
        "Username",
        validators=[
            DataRequired(message="Введіть ім'я користувача."),
            Length(min=4, max=16, message="Довжина має бути від 4 до 16 символів."),
            Regexp(
                r"^[A-Za-z][A-Za-z0-9_.]*$",
                message="Username must start with a letter and contain only letters, numbers, dots or underscores.",
            ),
        ],
    )

    email = StringField(
        "Email",
        validators=[
            DataRequired(message="Введіть електронну пошту."),
            Email(message="Некоректна адреса електронної пошти."),
        ],
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Введіть пароль."),
            Length(min=6, message="Пароль має містити щонайменше 6 символів."),
        ],
    )

    confirm_password = PasswordField(
        "Confirm Password",
        validators=[
            DataRequired(message="Підтвердіть пароль."),
            EqualTo("password", message="Паролі не збігаються."),
        ],
    )

    submit = SubmitField("Register")

    def validate_username(self, username):
        user = db.session.scalar(
            db.select(User).where(User.username == username.data)
        )
        if user:
            raise ValidationError(
                f"Користувач з таким іменем {username.data} вже існує."
            )

    def validate_email(self, email):
        user = db.session.scalar(
            db.select(User).where(User.email == email.data)
        )
        if user:
            raise ValidationError(
                f"Користувач з таким емейлом {email.data} вже існує."
            )


class LoginForm(FlaskForm):
    email = StringField(
        "Email",
        validators=[
            DataRequired(message="Введіть електронну пошту."),
            Email(message="Некоректна адреса електронної пошти."),
        ],
    )

    password = PasswordField(
        "Password",
        validators=[
            DataRequired(message="Введіть пароль."),
        ],
    )

    remember = BooleanField("Remember Me")
    submit = SubmitField("Login")

class ProfileForm(FlaskForm):
    display_name = StringField(
        "Ім'я для показу",
        filters=[lambda v: v.strip() if isinstance(v, str) else v],
        validators=[Optional(), Length(max=60, message="Максимум 60 символів.")],
    )

    bio = TextAreaField(
        "Про себе",
        filters=[lambda v: v.strip() if isinstance(v, str) else v],
        validators=[Optional(), Length(max=500, message="Максимум 500 символів.")],
        render_kw={"rows": 4, "placeholder": "Що любите читати, де найзатишніше читається…"},
    )

    favorite_genre_id = SelectField("Улюблений жанр", coerce=int, default=0)

    avatar = FileField(
        "Аватар",
        validators=[
            FileAllowed(ALLOWED_EXTENSIONS, "Дозволені лише JPG, PNG або WEBP."),
            FileSize(MAX_FILE_SIZE, message="Розмір файлу — до 5 МБ."),
        ],
    )

    remove_avatar = BooleanField("Видалити аватар")

    reading_goal = IntegerField(
        "Ціль на рік (книг)",
        validators=[Optional(), NumberRange(min=1, max=365, message="Від 1 до 365 книг.")],
        render_kw={"placeholder": "наприклад, 24"},
    )

    email_notifications = BooleanField("Надсилати листи про нових підписників і коментарі", default=True)

    submit = SubmitField("Зберегти профіль")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from app.books.models import Genre

        genres = db.session.scalars(db.select(Genre).order_by(Genre.name)).all()
        self.favorite_genre_id.choices = [(0, "— не обрано —")] + [(g.id, g.name) for g in genres]
