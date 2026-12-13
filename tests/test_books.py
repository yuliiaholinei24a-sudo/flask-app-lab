import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from app import create_app, db
from app.books.models import Book, Genre
from app.users.models import ROLE_ADMIN, User


def make_image(fmt="JPEG", size=(1200, 1800), color=(120, 40, 40)):
    buffer = io.BytesIO()
    Image.new("RGB", size, color).save(buffer, format=fmt)
    buffer.seek(0)
    return buffer


class BookTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

        self.app = create_app("testing")
        self.app.config["UPLOAD_FOLDER"] = self.temp_dir.name
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        self.fantasy = Genre(name="Фентезі", slug="fantasy")
        self.classic = Genre(name="Класика", slug="classic")
        db.session.add_all([self.fantasy, self.classic])
        db.session.commit()

        self.owner = self.create_user("reader", "reader@example.com")
        self.other = self.create_user("stranger", "stranger@example.com")
        self.admin = self.create_user("boss", "boss@example.com", role=ROLE_ADMIN)

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.temp_dir.cleanup()

    # ---------- helpers ----------

    def create_user(self, username, email, role=None):
        user = User(username=username, email=email, password="")
        if role:
            user.role = role
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, user):
        self.client.post("/users/login", data={"email": user.email, "password": "secret123"})

    def add_book(self, title="Піранезі", author="Сюзанна Кларк", genre=None, **extra):
        book = Book(
            title=title,
            author=author,
            description="Опис книги",
            genre=genre or self.fantasy,
            added_by_id=self.owner.id,
            **extra,
        )
        db.session.add(book)
        db.session.commit()
        return book.id

    def form_data(self, **changes):
        data = {
            "title": "Майстер і Маргарита",
            "author": "Михайло Булгаков",
            "description": "Роман про диявола в Москві.",
            "published_year": "1967",
            "genre_id": str(self.classic.id),
        }
        data.update(changes)
        return data

    def covers(self):
        folder = Path(self.temp_dir.name) / "covers"
        return list(folder.iterdir()) if folder.exists() else []

    # ---------- list / detail ----------

    def test_list_shows_books(self):
        self.add_book()
        html = self.client.get("/books/").get_data(as_text=True)

        self.assertIn("Піранезі", html)
        self.assertIn("Фентезі", html)
        self.assertNotIn("Додати книгу", html)

    def test_detail(self):
        book_id = self.add_book()
        response = self.client.get(f"/books/{book_id}")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Сюзанна Кларк", html)
        self.assertNotIn("Редагувати", html)
        self.assertNotIn("Видалити", html)

    def test_detail_404(self):
        self.assertEqual(self.client.get("/books/999").status_code, 404)

    def test_search_by_title_and_author(self):
        self.add_book("Піранезі", "Сюзанна Кларк")
        self.add_book("Таємна історія", "Донна Тартт", genre=self.classic)

        html = self.client.get("/books/?q=тартт").get_data(as_text=True)
        self.assertIn("Таємна історія", html)
        self.assertNotIn("Піранезі", html)

        html = self.client.get("/books/?q=Піран").get_data(as_text=True)
        self.assertIn("Піранезі", html)
        self.assertNotIn("Таємна історія", html)

    def test_search_is_safe_from_sql_injection(self):
        self.add_book()
        response = self.client.get("/books/?q=' OR 1=1 --")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Піранезі", response.get_data(as_text=True))

    def test_filter_by_genre(self):
        self.add_book("Піранезі", genre=self.fantasy)
        self.add_book("Таємна історія", genre=self.classic)

        html = self.client.get("/books/?genre=classic").get_data(as_text=True)
        self.assertIn("Таємна історія", html)
        self.assertNotIn("Піранезі", html)

    def test_pagination_keeps_filters(self):
        for i in range(12):
            self.add_book(f"Книга {i:02d}", genre=self.classic)

        page1 = self.client.get("/books/?genre=classic").get_data(as_text=True)
        page2 = self.client.get("/books/?genre=classic&page=2").get_data(as_text=True)

        self.assertIn("Книга 00", page1)
        self.assertNotIn("Книга 10", page1)
        self.assertIn("Книга 10", page2)
        self.assertIn("genre=classic", page1)
        self.assertIn("page=2", page1)

    def test_page_out_of_range_is_empty_not_error(self):
        self.add_book()
        self.assertEqual(self.client.get("/books/?page=50").status_code, 200)

    # ---------- add ----------

    def test_add_requires_login(self):
        response = self.client.post("/books/add", data=self.form_data())

        self.assertEqual(response.status_code, 302)
        self.assertIn("/users/login", response.headers["Location"])
        self.assertEqual(db.session.scalar(db.select(db.func.count(Book.id))), 0)

    def test_add_book_with_cover(self):
        self.login(self.owner)

        data = self.form_data(cover=(make_image(), "cover.jpg"))
        response = self.client.post("/books/add", data=data, content_type="multipart/form-data")

        self.assertEqual(response.status_code, 302)

        book = db.session.scalar(db.select(Book))
        self.assertEqual(book.title, "Майстер і Маргарита")
        self.assertEqual(book.published_year, 1967)
        self.assertEqual(book.added_by_id, self.owner.id)
        self.assertTrue(book.cover)

        saved = self.covers()
        self.assertEqual(len(saved), 1)
        with Image.open(saved[0]) as image:
            self.assertLessEqual(image.width, 600)
            self.assertLessEqual(image.height, 900)

    def test_add_book_without_cover(self):
        self.login(self.owner)
        response = self.client.post("/books/add", data=self.form_data())

        self.assertEqual(response.status_code, 302)
        self.assertIsNone(db.session.scalar(db.select(Book)).cover)

    def test_fake_image_is_rejected(self):
        self.login(self.owner)

        data = self.form_data(cover=(io.BytesIO(b"<script>alert(1)</script>"), "evil.jpg"))
        response = self.client.post("/books/add", data=data, content_type="multipart/form-data")

        self.assertEqual(response.status_code, 200)
        self.assertIn("не є зображенням", response.get_data(as_text=True))
        self.assertIsNone(db.session.scalar(db.select(Book)))
        self.assertEqual(self.covers(), [])

    def test_wrong_extension_is_rejected(self):
        self.login(self.owner)

        data = self.form_data(cover=(make_image(), "cover.html"))
        response = self.client.post("/books/add", data=data, content_type="multipart/form-data")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(db.session.scalar(db.select(Book)))

    def test_invalid_form(self):
        self.login(self.owner)

        for changes in [
            {"title": "  "},
            {"author": ""},
            {"genre_id": "0"},
            {"published_year": "3000"},
        ]:
            with self.subTest(changes=changes):
                response = self.client.post("/books/add", data=self.form_data(**changes))
                self.assertEqual(response.status_code, 200)
                self.assertIsNone(db.session.scalar(db.select(Book)))

    # ---------- edit ----------

    def test_owner_can_edit_and_replace_cover(self):
        self.login(self.owner)
        self.client.post(
            "/books/add",
            data=self.form_data(cover=(make_image(), "a.jpg")),
            content_type="multipart/form-data",
        )
        book = db.session.scalar(db.select(Book))
        old_cover = book.cover

        response = self.client.post(
            f"/books/{book.id}/edit",
            data=self.form_data(title="Нова назва", cover=(make_image("PNG"), "b.png")),
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        book = db.session.get(Book, book.id)
        self.assertEqual(book.title, "Нова назва")
        self.assertNotEqual(book.cover, old_cover)
        self.assertEqual([p.name for p in self.covers()], [book.cover])

    def test_edit_forbidden_for_other_user(self):
        book_id = self.add_book()
        self.login(self.other)

        self.assertEqual(self.client.get(f"/books/{book_id}/edit").status_code, 403)
        response = self.client.post(f"/books/{book_id}/edit", data=self.form_data(title="Хак"))
        self.assertEqual(response.status_code, 403)

        db.session.expire_all()
        self.assertEqual(db.session.get(Book, book_id).title, "Піранезі")

    def test_admin_can_edit_any_book(self):
        book_id = self.add_book()
        self.login(self.admin)

        response = self.client.post(f"/books/{book_id}/edit", data=self.form_data(title="Від адміна"))
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        self.assertEqual(db.session.get(Book, book_id).title, "Від адміна")

    # ---------- delete ----------

    def test_delete_only_for_admin(self):
        book_id = self.add_book()

        response = self.client.post(f"/books/{book_id}/delete")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/users/login", response.headers["Location"])

        self.login(self.owner)
        self.assertEqual(self.client.post(f"/books/{book_id}/delete").status_code, 403)
        self.assertIsNotNone(db.session.get(Book, book_id))

    def test_admin_deletes_book_and_cover(self):
        self.login(self.owner)
        self.client.post(
            "/books/add",
            data=self.form_data(cover=(make_image(), "a.jpg")),
            content_type="multipart/form-data",
        )
        book_id = db.session.scalar(db.select(Book.id))
        self.client.get("/users/logout")

        self.login(self.admin)
        self.assertIn("Видалити", self.client.get(f"/books/{book_id}").get_data(as_text=True))

        response = self.client.post(f"/books/{book_id}/delete")
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        self.assertIsNone(db.session.get(Book, book_id))
        self.assertEqual(self.covers(), [])

    def test_delete_requires_csrf(self):
        book_id = self.add_book()
        self.login(self.admin)
        self.app.config["WTF_CSRF_ENABLED"] = True

        self.assertEqual(self.client.post(f"/books/{book_id}/delete").status_code, 400)
        self.assertIsNotNone(db.session.get(Book, book_id))

    # ---------- роздача завантажених файлів ----------

    def test_uploaded_cover_is_served(self):
        self.login(self.owner)
        self.client.post(
            "/books/add",
            data=self.form_data(cover=(make_image(), "a.jpg")),
            content_type="multipart/form-data",
        )
        book = db.session.scalar(db.select(Book))

        html = self.client.get(f"/books/{book.id}").get_data(as_text=True)
        self.assertIn(f"/uploads/covers/{book.cover}", html)

        response = self.client.get(f"/uploads/covers/{book.cover}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.mimetype, "image/jpeg")
        response.close()

    def test_uploads_path_traversal_blocked(self):
        for path in ("/uploads/../config.py", "/uploads/..%2F..%2F.env", "/uploads/covers/../../app/config.py"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 404)

    # ---------- integrity / cli ----------

    def test_deleting_user_keeps_book(self):
        book_id = self.add_book()

        db.session.delete(self.owner)
        db.session.commit()
        db.session.expire_all()

        book = db.session.get(Book, book_id)
        self.assertIsNotNone(book)
        self.assertIsNone(book.added_by_id)

    def test_seed_command_is_idempotent(self):
        runner = self.app.test_cli_runner()

        self.assertEqual(runner.invoke(args=["books", "seed"]).exit_code, 0)
        self.assertEqual(runner.invoke(args=["books", "seed"]).exit_code, 0)

        titles = db.session.scalars(db.select(Book.title)).all()
        self.assertEqual(len(titles), len(set(titles)))
        self.assertIn("Піранезі", titles)
        self.assertGreaterEqual(len(self.covers()), 3)


if __name__ == "__main__":
    unittest.main()
