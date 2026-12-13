"""Типи публікацій, форматований вміст (XSS), хештеги, зображення, стрічка."""
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from PIL import Image

from app import create_app, db
from app.books.models import Book, Genre
from app.posts.models import Post, Tag
from app.text import clean_html, html_to_text, rich_text
from app.users.models import User


def make_image(fmt="JPEG", size=(2000, 1500)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (90, 60, 40)).save(buffer, format=fmt)
    buffer.seek(0)
    return buffer


class SanitizerTests(unittest.TestCase):
    def test_removes_scripts_and_event_handlers(self):
        dirty = (
            '<p onclick="steal()">Привіт<script>alert(1)</script></p>'
            '<img src=x onerror=alert(1)>'
            '<a href="javascript:alert(1)">клік</a>'
            '<iframe src="https://evil.example"></iframe>'
        )
        clean = clean_html(dirty)

        for bad in ("<script", "onclick", "onerror", "<img", "javascript:", "<iframe"):
            self.assertNotIn(bad, clean)
        self.assertIn("<p>Привіт</p>", clean)

    def test_keeps_formatting_and_safe_links(self):
        html = '<h2>Думки</h2><p><strong>Жирний</strong> <em>курсив</em> <a href="https://ex.com">лінк</a></p><blockquote>Цитата</blockquote>'
        clean = clean_html(html)

        for good in ("<h2>", "<strong>", "<em>", "<blockquote>", 'href="https://ex.com"'):
            self.assertIn(good, clean)
        self.assertIn('rel="noopener noreferrer nofollow"', clean)

    def test_only_spoiler_class_allowed(self):
        self.assertEqual(
            clean_html('<span class="spoiler hacker">x</span>'),
            '<span class="spoiler">x</span>',
        )

    def test_plain_text_for_excerpts(self):
        self.assertEqual(html_to_text("<p>Один</p><p>два   три</p><ul><li>а</li><li>б</li></ul>"), "Один два три а б")
        self.assertEqual(html_to_text("<p>&nbsp;</p>"), "")

    def test_legacy_plain_text_is_escaped(self):
        rendered = str(rich_text("2 < 3 & 5 > 4\nрядок 2\n\nНовий абзац"))

        self.assertIn("2 &lt; 3 &amp; 5 &gt; 4", rendered)
        self.assertIn("<br>", rendered)
        self.assertEqual(rendered.count("<p>"), 2)


class PostContentTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app("testing")
        self.app.config["UPLOAD_FOLDER"] = self.temp_dir.name
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        self.user = User(username="reader", email="reader@example.com", password="")
        self.user.set_password("secret123")
        genre = Genre(name="Фентезі", slug="fantasy")
        self.book = Book(title="Піранезі", author="Сюзанна Кларк", description="Дім", genre=genre)
        db.session.add_all([self.user, genre, self.book])
        db.session.commit()

        self.client.post("/users/login", data={"email": "reader@example.com", "password": "secret123"})

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.temp_dir.cleanup()

    def data(self, **changes):
        data = {
            "post_type": "discussion",
            "title": "Осінні читання",
            "content": "<p>Що читаєте цієї осені?</p>",
            "publish_date": "2026-11-12T12:30",
            "enabled": "y",
            "book_id": "0",
            "rating": "0",
            "tags": "",
        }
        data.update(changes)
        return data

    def create(self, **changes):
        return self.client.post("/post/create", data=self.data(**changes))

    def make_post(self, title, **fields):
        post = Post(
            title=title,
            content=f"<p>{title}</p>",
            posted=fields.pop("posted", datetime(2026, 1, 1)),
            user_id=self.user.id,
            **fields,
        )
        db.session.add(post)
        db.session.commit()
        return post

    # ---------- типи ----------

    def test_review_requires_book_and_rating(self):
        response = self.create(post_type="review")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("оберіть книгу", html)
        self.assertIn("оцінку від 1 до 5", html)
        self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_create_review(self):
        response = self.create(post_type="review", book_id=str(self.book.id), rating="4")
        self.assertEqual(response.status_code, 302)

        post = db.session.scalar(db.select(Post))
        self.assertEqual(post.post_type, "review")
        self.assertEqual(post.rating, 4)
        self.assertEqual(post.book_id, self.book.id)

    def test_rating_out_of_range_rejected(self):
        response = self.create(post_type="review", book_id=str(self.book.id), rating="9")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_unknown_book_rejected(self):
        response = self.create(post_type="quote", book_id="999")

        self.assertEqual(response.status_code, 200)
        self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_quote_requires_book_but_not_rating(self):
        self.assertEqual(self.create(post_type="quote").status_code, 200)

        response = self.create(post_type="quote", book_id=str(self.book.id), rating="5")
        self.assertEqual(response.status_code, 302)
        self.assertIsNone(db.session.scalar(db.select(Post)).rating)

    def test_discussion_rating_is_ignored(self):
        self.create(rating="3")
        self.assertIsNone(db.session.scalar(db.select(Post)).rating)

    def test_create_prefilled_from_book_page(self):
        html = self.client.get(f"/post/create?book_id={self.book.id}&type=review").get_data(as_text=True)

        self.assertIn(f'<option selected value="{self.book.id}">', html)
        self.assertRegex(html, r'<input[^>]*checked[^>]*value="review"')

    # ---------- XSS ----------

    def test_content_is_sanitized_on_save_and_render(self):
        self.create(content='<p>Добра книга</p><script>alert("xss")</script><img src=x onerror=alert(1)>')

        post = db.session.scalar(db.select(Post))
        self.assertNotIn("<script", post.content)
        self.assertNotIn("onerror", post.content)

        html = self.client.get(f"/post/{post.id}").get_data(as_text=True)
        self.assertIn("<p>Добра книга</p>", html)
        self.assertNotIn('alert("xss")', html)

    def test_legacy_unsafe_content_is_sanitized_on_render(self):
        post = self.make_post("Старий пост")
        post.content = '<p>Старий</p><script>alert(1)</script>'
        db.session.commit()

        html = self.client.get(f"/post/{post.id}").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)", html)

    def test_title_is_escaped(self):
        self.create(title='<script>alert("t")</script>')
        post = db.session.scalar(db.select(Post))

        html = self.client.get(f"/post/{post.id}").get_data(as_text=True)
        self.assertNotIn('<script>alert("t")', html)
        self.assertIn("&lt;script&gt;", html)

    # ---------- хештеги ----------

    def test_tags_are_parsed_normalized_and_reused(self):
        db.session.add(Tag(name="Класика"))
        db.session.commit()

        self.create(tags="#Фентезі, класика  #фентезі")

        post = db.session.scalar(db.select(Post))
        self.assertEqual(sorted(t.name for t in post.tags), ["Класика", "фентезі"])
        self.assertEqual(db.session.scalar(db.select(db.func.count(Tag.id))), 2)

    def test_invalid_tags_rejected(self):
        for tags in ("#<script>", " ".join(f"t{i}" for i in range(9))):
            with self.subTest(tags=tags):
                response = self.create(tags=tags)
                self.assertEqual(response.status_code, 200)
                self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_update_prefills_tags(self):
        self.create(tags="осінь, затишок")
        post = db.session.scalar(db.select(Post))

        html = self.client.get(f"/post/{post.id}/update").get_data(as_text=True)
        self.assertIn("#осінь, #затишок", html)

    # ---------- зображення ----------

    def posts_dir(self):
        folder = Path(self.temp_dir.name) / "posts"
        return list(folder.iterdir()) if folder.exists() else []

    def test_post_image_upload_resized(self):
        response = self.client.post(
            "/post/create",
            data=self.data(image=(make_image(), "photo.jpg")),
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)

        files = self.posts_dir()
        self.assertEqual(len(files), 1)
        with Image.open(files[0]) as image:
            self.assertLessEqual(max(image.size), 1200)

    def test_remove_and_replace_image(self):
        self.client.post(
            "/post/create",
            data=self.data(image=(make_image(), "a.jpg")),
            content_type="multipart/form-data",
        )
        post = db.session.scalar(db.select(Post))

        self.client.post(
            f"/post/{post.id}/update",
            data=self.data(image=(make_image("PNG"), "b.png")),
            content_type="multipart/form-data",
        )
        db.session.expire_all()
        self.assertEqual([f.name for f in self.posts_dir()], [db.session.get(Post, post.id).image])

        self.client.post(f"/post/{post.id}/update", data=self.data(remove_image="y"))
        db.session.expire_all()
        self.assertIsNone(db.session.get(Post, post.id).image)
        self.assertEqual(self.posts_dir(), [])

    def test_delete_post_removes_image(self):
        self.client.post(
            "/post/create",
            data=self.data(image=(make_image(), "a.jpg")),
            content_type="multipart/form-data",
        )
        post_id = db.session.scalar(db.select(Post.id))

        self.client.post(f"/post/{post_id}/delete")
        self.assertEqual(self.posts_dir(), [])

    def test_fake_image_rejected(self):
        response = self.client.post(
            "/post/create",
            data=self.data(image=(io.BytesIO(b"GIF89a<?php system($_GET[c]); ?>"), "shell.jpg")),
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 200)
        self.assertIsNone(db.session.scalar(db.select(Post)))

    # ---------- стрічка ----------

    def test_feed_pagination(self):
        for i in range(11):
            self.make_post(f"Пост {i:02d}", posted=datetime(2026, 1, i + 1))

        page1 = self.client.get("/post").get_data(as_text=True)
        page2 = self.client.get("/post?page=2").get_data(as_text=True)

        self.assertIn("Пост 10", page1)
        self.assertNotIn("Пост 01", page1)
        self.assertIn("Пост 01", page2)

    def test_feed_search_and_type_filter(self):
        self.make_post("Рецензія на Піранезі", post_type="review", rating=5, book_id=self.book.id)
        self.make_post("Кава і книги")

        html = self.client.get("/post?type=review").get_data(as_text=True)
        self.assertIn("Рецензія на Піранезі", html)
        self.assertNotIn("Кава і книги", html)

        html = self.client.get("/post?q=кава").get_data(as_text=True)
        self.assertIn("Кава і книги", html)
        self.assertNotIn("Рецензія на Піранезі", html)

    def test_feed_filter_by_tag(self):
        tagged = self.make_post("З тегом")
        tagged.tags = [Tag(name="осінь")]
        self.make_post("Без тегу")
        db.session.commit()

        html = self.client.get("/post?tag=%23Осінь").get_data(as_text=True)
        self.assertIn("З тегом", html)
        self.assertNotIn("Без тегу", html)

    def test_drafts_hidden_from_feed(self):
        self.make_post("Чернетка", is_active=False)
        self.assertNotIn("Чернетка", self.client.get("/post").get_data(as_text=True))

    # ---------- сторінка книги ----------

    def test_book_page_shows_average_rating_and_posts(self):
        self.make_post("Чудово", post_type="review", rating=5, book_id=self.book.id)
        self.make_post("Непогано", post_type="review", rating=4, book_id=self.book.id)
        self.make_post("Прихована", post_type="review", rating=1, book_id=self.book.id, is_active=False)

        html = self.client.get(f"/books/{self.book.id}").get_data(as_text=True)

        self.assertIn("4.5", html)
        self.assertIn("рецензій: 2", html)
        self.assertIn("Чудово", html)
        self.assertNotIn("Прихована", html)
        self.assertIn("Написати рецензію", html)

    def test_deleting_book_keeps_posts(self):
        post = self.make_post("Про книгу", post_type="quote", book_id=self.book.id)

        db.session.delete(self.book)
        db.session.commit()
        db.session.expire_all()

        self.assertIsNone(db.session.get(Post, post.id).book_id)


if __name__ == "__main__":
    unittest.main()
