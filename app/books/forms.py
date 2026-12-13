from datetime import date

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileSize
from wtforms import IntegerField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app import db
from app.images import ALLOWED_EXTENSIONS, MAX_FILE_SIZE

from .models import Genre


def strip_text(value):
    return value.strip() if isinstance(value, str) else value


class BookForm(FlaskForm):
    title = StringField(
        "Назва",
        filters=[strip_text],
        validators=[
            DataRequired(message="Введіть назву книги."),
            Length(max=200, message="Максимум 200 символів."),
        ],
    )

    author = StringField(
        "Автор",
        filters=[strip_text],
        validators=[
            DataRequired(message="Введіть автора."),
            Length(max=150, message="Максимум 150 символів."),
        ],
    )

    description = TextAreaField(
        "Опис",
        filters=[strip_text],
        validators=[
            DataRequired(message="Додайте короткий опис."),
            Length(max=5000, message="Максимум 5000 символів."),
        ],
        render_kw={"rows": 6},
    )

    published_year = IntegerField(
        "Рік видання",
        validators=[
            Optional(),
            NumberRange(
                min=1450,
                max=date.today().year,
                message="Вкажіть рік від 1450 до поточного.",
            ),
        ],
    )

    genre_id = SelectField(
        "Жанр",
        coerce=int,
        validators=[DataRequired(message="Оберіть жанр.")],
    )

    cover = FileField(
        "Обкладинка",
        validators=[
            FileAllowed(ALLOWED_EXTENSIONS, "Дозволені лише JPG, PNG або WEBP."),
            FileSize(MAX_FILE_SIZE, message="Розмір файлу — до 5 МБ."),
        ],
    )

    submit = SubmitField("Зберегти")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        genres = db.session.scalars(db.select(Genre).order_by(Genre.name)).all()
        self.genre_id.choices = [(0, "— Оберіть жанр —")] + [(g.id, g.name) for g in genres]


class DeleteBookForm(FlaskForm):
    submit = SubmitField("Так, видалити")
