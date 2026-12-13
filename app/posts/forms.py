import re

from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField, FileSize
from wtforms import (
    BooleanField,
    DateTimeLocalField,
    RadioField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, ValidationError

from app import db
from app.books.models import Book
from app.images import ALLOWED_EXTENSIONS, MAX_FILE_SIZE
from app.text import html_to_text

from .models import BOOK_REQUIRED_TYPES, POST_DISCUSSION, POST_REVIEW, POST_TYPES, utc_now


MAX_TAGS = 8
TAG_PATTERN = re.compile(r"^[\w-]{1,30}$")


def strip_text(value):
    return value.strip() if isinstance(value, str) else value


def parse_tags(raw) -> list[str]:
    """'#Фентезі, класика  #фентезі' -> ['фентезі', 'класика']"""
    names = []
    for chunk in re.split(r"[,\s]+", raw or ""):
        name = chunk.strip().lstrip("#").lower()
        if name and name not in names:
            names.append(name)
    return names


class PostForm(FlaskForm):
    post_type = RadioField(
        "Тип публікації",
        choices=list(POST_TYPES.items()),
        default=POST_DISCUSSION,
        validators=[DataRequired(message="Оберіть тип публікації.")],
    )

    book_id = SelectField(
        "Книга",
        coerce=int,
        default=0,
    )

    rating = SelectField(
        "Оцінка",
        coerce=int,
        choices=[(0, "— без оцінки —")] + [(i, "★" * i) for i in range(5, 0, -1)],
        default=0,
    )

    title = StringField(
        "Заголовок",
        filters=[strip_text],
        validators=[
            DataRequired(message="Введіть заголовок."),
            Length(max=150, message="Максимум 150 символів."),
        ],
    )

    content = TextAreaField(
        "Текст",
        filters=[strip_text],
        validators=[
            DataRequired(message="Введіть текст публікації."),
            Length(max=50_000, message="Текст задовгий."),
        ],
    )

    image = FileField(
        "Зображення",
        validators=[
            FileAllowed(ALLOWED_EXTENSIONS, "Дозволені лише JPG, PNG або WEBP."),
            FileSize(MAX_FILE_SIZE, message="Розмір файлу — до 5 МБ."),
        ],
    )

    remove_image = BooleanField("Видалити поточне зображення")

    tags = StringField(
        "Хештеги",
        filters=[strip_text],
        description="Через кому або пробіл, напр.: #фентезі, #осінь",
        validators=[Length(max=300, message="Забагато тегів.")],
    )

    enabled = BooleanField("Опублікувати (інакше — чернетка)", default=True)

    publish_date = DateTimeLocalField(
        "Дата та час публікації (UTC)",
        format="%Y-%m-%dT%H:%M",
        default=utc_now,
        validators=[DataRequired(message="Укажіть дату та час.")],
    )

    submit = SubmitField("Зберегти")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        books = db.session.scalars(db.select(Book).order_by(Book.title)).all()
        self.book_id.choices = [(0, "— без книги —")] + [
            (book.id, f"{book.title} — {book.author}") for book in books
        ]

    def validate_content(self, field):
        if not html_to_text(field.data, hide_spoilers=False):
            raise ValidationError("Введіть текст публікації.")

    def validate_book_id(self, field):
        if self.post_type.data in BOOK_REQUIRED_TYPES and not field.data:
            label = POST_TYPES[self.post_type.data].lower()
            raise ValidationError(f"Для типу «{label}» оберіть книгу.")

    def validate_rating(self, field):
        if self.post_type.data == POST_REVIEW and not field.data:
            raise ValidationError("Рецензія повинна мати оцінку від 1 до 5.")

    def validate_tags(self, field):
        names = parse_tags(field.data)
        if len(names) > MAX_TAGS:
            raise ValidationError(f"Не більше {MAX_TAGS} тегів.")
        for name in names:
            if not TAG_PATTERN.match(name):
                raise ValidationError(
                    f"Тег «{name}» може містити лише літери, цифри, «_» або «-» (до 30 символів)."
                )


class DeletePostForm(FlaskForm):
    submit = SubmitField("Так, видалити")
