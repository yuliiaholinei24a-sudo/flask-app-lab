"""`flask demo seed` — живі демо-дані для презентації (читачі, рецензії, коментарі, полиці).

Запускати на окремій демо-базі:  DATABASE_URL=sqlite:///demo.sqlite
"""
import os
from datetime import datetime, timedelta

import click
from flask.cli import AppGroup

from app import db

demo_cli = AppGroup("demo", help="Демо-дані для презентації.")

BOOKS = [
    ("Хоббіт", "Дж. Р. Р. Толкін", "fantasy", 1937, "Більбо Беґінс неохоче вирушає в мандрівку з ґномами до Самотньої гори."),
    ("Ребекка", "Дафна дю Мор'є", "classic", 1938, "Молода дружина приїжджає до маєтку Мендерлі, де все досі нагадує про першу пані Де Вінтер."),
    ("Земномор'я", "Урсула Ле Ґуїн", "fantasy", 1968, "Юний чарівник Гед випускає у світ тінь і мусить її наздогнати."),
    ("Вбивство в «Східному експресі»", "Аґата Крісті", "detective", 1934, "Еркюль Пуаро розслідує вбивство в потязі, що застряг у снігах."),
    ("Дюна", "Френк Герберт", "sci-fi", 1965, "Пустельна планета Арракіс, прянощі та доля юного Пола Атріда."),
    ("Маленький принц", "Антуан де Сент-Екзюпері", "classic", 1943, "Казка для дорослих про дружбу, любов і відповідальність."),
]

USERS = [
    # username, ім'я, біо, жанр, ціль, адмін
    ("bookworm", "Юля Книжкова", "Читаю під пледом з какао. Люблю атмосферні романи та осінь.", "fantasy", 12, True),
    ("olia_reads", "Оля", "Детективи, класика й дуже багато чаю.", "detective", 20, False),
    ("taras", "Тарас", "Нон-фікшн та наукова фантастика. Іноді — фентезі.", "sci-fi", 15, False),
    ("maria_books", "Марія", "Перечитую улюблене і веду книжковий щоденник.", "classic", 30, False),
]

FOLLOWS = [("bookworm", "olia_reads"), ("olia_reads", "bookworm"), ("taras", "bookworm"),
           ("maria_books", "olia_reads"), ("olia_reads", "maria_books"), ("taras", "maria_books")]

POSTS = [
    # автор, тип, книга, оцінка, заголовок, текст, теги, днів тому
    ("bookworm", "review", "Піранезі", 5, "Дім, у якому хочеться залишитися",
     "<p>Повільна, <strong>тиха</strong> і дивовижно тепла книга. Читала під пледом з какао — ідеально.</p>"
     "<h3>Що сподобалось</h3><ul><li>атмосфера Дому</li><li>щоденниковий формат</li></ul>"
     "<p>А фінал: ||Піранезі — це Метью Роуз Сорренсен||. Читайте!</p>", ["фентезі", "затишок"], 1),
    ("olia_reads", "quote", "Таємна історія", None, "Про красу і жах",
     "<p>Краса — це жах. Те, що ми називаємо прекрасним, змушує нас тремтіти.</p>", ["класика", "цитати"], 2),
    ("taras", "discussion", None, None, "Що читаєте цієї зими?",
     "<p>Шукаю щось атмосферне на довгі вечори. Діліться своїми зимовими улюбленцями!</p>", ["зима", "затишок"], 3),
    ("maria_books", "review", "Ребекка", 4, "Мендерлі не відпускає",
     "<p>Готичний роман, у якому головна героїня — сам будинок. Тривожно й красиво.</p>", ["класика", "готика"], 4),
    ("olia_reads", "review", "Вбивство в «Східному експресі»", 5, "Класика жанру, що досі дивує",
     "<p>Знала розв'язку, але все одно отримала задоволення від кожної сцени.</p>", ["детектив"], 6),
    ("taras", "quote", "Дюна", None, "Страх — убивця розуму",
     "<blockquote><p>Я не повинен боятися. Страх — убивця розуму.</p></blockquote>", ["фантастика", "цитати"], 8),
]

COMMENTS = [
    # пост, автор, текст, відповідь на (індекс у списку або None)
    (0, "olia_reads", "Теж її обожнюю! Особливо сцени з припливами.", None),
    (0, "bookworm", "Так! Хочеться перечитати взимку.", 0),
    (0, "taras", "Додав собі в список, дякую за рецензію.", None),
    (2, "bookworm", "Раджу «Земномор'я» — ідеально під сніг за вікном.", None),
    (2, "maria_books", "А я перечитую «Маленького принца» щогрудня.", None),
    (1, "maria_books", "Одна з найкращих перших сторінок у літературі.", None),
]

LIKES = [("olia_reads", 0), ("taras", 0), ("maria_books", 0), ("bookworm", 1), ("maria_books", 1),
         ("bookworm", 3), ("bookworm", 4), ("taras", 4), ("olia_reads", 5)]

SHELVES = [
    # користувач, книга, полиця, місяць прочитання (поточного року)
    ("bookworm", "Піранезі", "read", 1), ("bookworm", "Хоббіт", "read", 2), ("bookworm", "Ребекка", "read", 2),
    ("bookworm", "Дюна", "read", 5), ("bookworm", "Вбивство в «Східному експресі»", "read", 8),
    ("bookworm", "Таємна історія", "read", 10), ("bookworm", "Bunny", "read", 11),
    ("bookworm", "Земномор'я", "reading", None), ("bookworm", "Маленький принц", "want", None),
    ("olia_reads", "Вбивство в «Східному експресі»", "read", 3), ("olia_reads", "Таємна історія", "read", 6),
    ("olia_reads", "Піранезі", "reading", None), ("taras", "Дюна", "read", 4), ("taras", "Піранезі", "want", None),
    ("maria_books", "Ребекка", "read", 9), ("maria_books", "Маленький принц", "read", 12),
]


@demo_cli.command("seed")
@click.option("--password", default="demo12345", show_default=True, help="Пароль для всіх демо-акаунтів.")
@click.option("--force", is_flag=True, help="Дозволити запуск при APP_ENV=production.")
def seed(password, force):
    """Наповнити базу демо-даними (повторний запуск нічого не дублює)."""
    from flask import g

    from app.books.commands import seed as seed_books
    from app.books.models import Book, Genre, ShelfEntry
    from app.notifications.models import KIND_COMMENT, KIND_FOLLOW, KIND_LIKE, KIND_REPLY
    from app.notifications.service import notify
    from app.posts.models import Comment, Post, Tag
    from app.text import prepare_post_html
    from app.users.models import Profile, User

    if os.getenv("APP_ENV") == "production" and not force:
        raise click.ClickException("Це продакшн. Додайте --force, якщо справді потрібно.")

    if db.session.scalar(db.select(User).where(User.username == "bookworm")):
        click.echo("Демо-дані вже є (користувач bookworm існує) — нічого не змінено.")
        return

    click.get_current_context().invoke(seed_books)
    genres = {genre.slug: genre for genre in db.session.scalars(db.select(Genre))}
    for title, author, slug, year, description in BOOKS:
        if not db.session.scalar(db.select(Book).where(Book.title == title)):
            db.session.add(Book(title=title, author=author, description=description,
                                published_year=year, genre=genres[slug]))
    db.session.flush()
    books = {book.title: book for book in db.session.scalars(db.select(Book))}

    users = {}
    for username, name, bio, slug, goal, is_admin in USERS:
        user = User(username=username, email=f"{username}@example.com", password="",
                    role="admin" if is_admin else "user",
                    created_at=datetime.now() - timedelta(days=60))
        user.set_password(password)
        user.profile = Profile(display_name=name, bio=bio, favorite_genre=genres[slug], reading_goal=goal)
        db.session.add(user)
        users[username] = user
    db.session.flush()

    for follower, followed in FOLLOWS:
        users[follower].follow(users[followed])
        notify(users[followed], users[follower], KIND_FOLLOW)

    tags = {}

    def tag(name):
        if name not in tags:
            tags[name] = db.session.scalar(db.select(Tag).where(Tag.name == name)) or Tag(name=name)
        return tags[name]

    now = datetime.now().replace(microsecond=0)
    posts = []
    for author, kind, book, rating, title, html, tag_names, days in POSTS:
        post = Post(title=title, content=prepare_post_html(html), post_type=kind, rating=rating,
                    book=books.get(book), user=users[author], posted=now - timedelta(days=days, hours=3),
                    tags=[tag(t) for t in tag_names])
        db.session.add(post)
        posts.append(post)
    db.session.flush()

    comments = []
    for post_index, author, text, reply_to in COMMENTS:
        post = posts[post_index]
        parent = comments[reply_to] if reply_to is not None else None
        comment = Comment(post=post, user=users[author], content=text, parent=parent,
                          created_at=post.posted + timedelta(hours=len(comments) + 1))
        db.session.add(comment)
        comments.append(comment)
        db.session.flush()
        if parent is not None:
            notify(parent.user, users[author], KIND_REPLY, post=post, comment=comment)
        if parent is None or parent.user_id != post.user_id:
            notify(post.user, users[author], KIND_COMMENT, post=post, comment=comment)

    for username, post_index in LIKES:
        posts[post_index].likers.append(users[username])
        notify(posts[post_index].user, users[username], KIND_LIKE, post=posts[post_index])

    year = now.year
    for username, title, status, month in SHELVES:
        entry = ShelfEntry(user=users[username], book=books[title])
        entry.set_status(status)
        if month:
            entry.finished_at = datetime(year, month, 15)
        db.session.add(entry)

    g.pop("pending_notification_emails", None)  # демо-дані не розсилають листи
    db.session.commit()

    click.echo(f"Готово: {len(users)} читачі, {len(posts)} публікацій, {len(comments)} коментарів.")
    click.echo(f"Вхід: bookworm@example.com / {password} (адміністратор)")


def register_demo(app):
    app.cli.add_command(demo_cli)
