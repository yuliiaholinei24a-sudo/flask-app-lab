from pathlib import Path

import click
from flask import current_app
from werkzeug.datastructures import FileStorage

from app import db
from app.images import save_image

from . import COVERS_FOLDER, book_bp
from .models import Book, Genre


GENRES = [
    ("Художня література", "fiction"),
    ("Фентезі", "fantasy"),
    ("Детектив", "detective"),
    ("Романтика", "romance"),
    ("Наукова фантастика", "sci-fi"),
    ("Класика", "classic"),
    ("Нон-фікшн", "non-fiction"),
    ("Наукова література", "science"),
]

DEMO_BOOKS = [
    {
        "title": "Таємна історія",
        "author": "Донна Тартт",
        "description": "Група студентів-класицистів в елітному коледжі Вермонту "
                       "переступає межу моралі — і мусить жити з наслідками.",
        "published_year": 1992,
        "genre": "fiction",
        "cover": "secret-history.jpg",
    },
    {
        "title": "Bunny",
        "author": "Мона Авад",
        "description": "Сатиричний і моторошний роман про письменницьку магістратуру "
                       "та закриту компанію одногрупниць, що називають одна одну «Банні».",
        "published_year": 2019,
        "genre": "fantasy",
        "cover": "bunny.jpg",
    },
    {
        "title": "Піранезі",
        "author": "Сюзанна Кларк",
        "description": "Чоловік живе в нескінченному Домі з залами, статуями та припливами "
                       "і поступово відкриває правду про себе.",
        "published_year": 2020,
        "genre": "fantasy",
        "cover": "piranesi.jpg",
    },
]


@book_bp.cli.command("seed")
def seed():
    """Додати базові жанри та демонстраційні книги (повторний запуск безпечний)."""
    genres = {}
    for name, slug in GENRES:
        genre = db.session.scalar(db.select(Genre).where(Genre.slug == slug))
        if genre is None:
            genre = Genre(name=name, slug=slug)
            db.session.add(genre)
        genres[slug] = genre
    db.session.flush()

    images_dir = Path(current_app.static_folder) / "images" / "books"
    added = 0

    for data in DEMO_BOOKS:
        exists = db.session.scalar(db.select(Book).where(Book.title == data["title"]))
        if exists:
            continue

        cover = None
        cover_path = images_dir / data["cover"]
        if cover_path.is_file():
            with cover_path.open("rb") as stream:
                cover = save_image(
                    FileStorage(stream=stream, filename=cover_path.name),
                    COVERS_FOLDER,
                    max_size=(600, 900),
                )

        db.session.add(Book(
            title=data["title"],
            author=data["author"],
            description=data["description"],
            published_year=data["published_year"],
            genre=genres[data["genre"]],
            cover=cover,
        ))
        added += 1

    db.session.commit()
    click.echo(f"Жанрів: {len(genres)}, нових книг: {added}.")
