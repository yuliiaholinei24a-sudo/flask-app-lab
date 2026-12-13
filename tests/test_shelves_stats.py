"""Книжкові полиці, спойлери, статистика читання та рекомендації."""
import json
import re
import unittest
from datetime import datetime

from app import create_app, db
from app.books.models import Book, Genre, ShelfEntry
from app.posts.models import Post
from app.recommendations import recommended_books, similar_books, suggested_people
from app.users.models import Profile, User
from app.users.stats import reading_stats


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        self.fantasy = Genre(name="Фентезі", slug="fantasy")
        self.classic = Genre(name="Класика", slug="classic")
        self.books = {
            title: Book(title=title, author="Автор", description="Опис", genre=genre)
            for title, genre in [
                ("Піранезі", self.fantasy), ("Хоббіт", self.fantasy), ("Земномор'я", self.fantasy),
                ("Таємна історія", self.classic), ("Ребекка", self.classic),
            ]
        }
        self.anna = self.make_user("anna")
        self.bohdan = self.make_user("bohdan")
        db.session.add_all([self.fantasy, self.classic, *self.books.values()])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def make_user(self, username):
        user = User(username=username, email=f"{username}@example.com", password="")
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, user):
        self.client.get("/users/logout")
        self.client.post("/users/login", data={"email": user.email, "password": "secret123"})

    def shelve(self, user, title, status, finished=None):
        entry = ShelfEntry(user_id=user.id, book_id=self.books[title].id)
        entry.set_status(status)
        if finished:
            entry.finished_at = finished
        db.session.add(entry)
        db.session.commit()
        return entry


class ShelfApiTests(BaseCase):
    def url(self, title="Піранезі"):
        return f"/api/v1/books/{self.books[title].id}/shelf"

    def test_requires_login(self):
        self.assertEqual(self.client.put(self.url(), json={"status": "read"}).status_code, 401)

    def test_put_change_and_remove(self):
        self.login(self.anna)

        response = self.client.put(self.url(), json={"status": "want"})
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["counts"], {"want": 1, "reading": 0, "read": 0})

        response = self.client.put(self.url(), json={"status": "read"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["status"], "read")
        self.assertIsNotNone(db.session.get(ShelfEntry, (self.anna.id, self.books["Піранезі"].id)).finished_at)

        self.client.put(self.url(), json={"status": "reading"})
        db.session.expire_all()
        self.assertIsNone(db.session.get(ShelfEntry, (self.anna.id, self.books["Піранезі"].id)).finished_at)

        response = self.client.delete(self.url())
        self.assertEqual(response.get_json()["status"], None)
        self.assertEqual(db.session.scalar(db.select(db.func.count()).select_from(ShelfEntry)), 0)

    def test_invalid_status_and_book(self):
        self.login(self.anna)

        response = self.client.put(self.url(), json={"status": "lost"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.get_json()["error"]["field"], "status")

        self.assertEqual(self.client.put("/api/v1/books/999/shelf", json={"status": "read"}).status_code, 404)

    def test_book_page_shows_counts_and_my_shelf(self):
        self.shelve(self.bohdan, "Піранезі", "read")
        self.login(self.anna)
        self.client.put(self.url(), json={"status": "reading"})

        html = self.client.get(f"/books/{self.books['Піранезі'].id}").get_data(as_text=True)
        self.assertIn('data-shelf-count="reading">1<', html)
        self.assertIn('data-shelf-count="read">1<', html)
        self.assertRegex(html, r'shelf-btn is-active"\s+data-shelf-status="reading"')

    def test_deleting_book_or_user_cleans_shelves(self):
        self.shelve(self.anna, "Піранезі", "read")
        self.shelve(self.anna, "Хоббіт", "want")

        db.session.delete(self.books["Піранезі"])
        db.session.commit()
        self.assertEqual(db.session.scalar(db.select(db.func.count()).select_from(ShelfEntry)), 1)

        db.session.delete(self.anna)
        db.session.commit()
        self.assertEqual(db.session.scalar(db.select(db.func.count()).select_from(ShelfEntry)), 0)


class ProfileShelvesAndStatsTests(BaseCase):
    def test_shelf_tiles_and_page(self):
        self.shelve(self.anna, "Піранезі", "read")
        self.shelve(self.anna, "Хоббіт", "read")
        self.shelve(self.anna, "Ребекка", "want")

        html = self.client.get("/users/u/anna").get_data(as_text=True)
        self.assertIn('shelf-tile-value">2<', html)
        self.assertIn("chart-monthly", html)
        self.assertIn("chart.umd.min.js", html)

        html = self.client.get("/users/u/anna/shelf/read").get_data(as_text=True)
        self.assertIn("Піранезі", html)
        self.assertNotIn("Ребекка", html)

        self.assertEqual(self.client.get("/users/u/anna/shelf/nonsense").status_code, 404)

    def test_no_charts_without_read_books(self):
        html = self.client.get("/users/u/bohdan").get_data(as_text=True)
        self.assertNotIn("chart.umd.min.js", html)
        self.assertIn("Статистика з'явиться", html)

    def test_reading_stats(self):
        db.session.add(Profile(user=self.anna, reading_goal=4))
        db.session.commit()
        self.shelve(self.anna, "Піранезі", "read", finished=datetime(2026, 1, 10))
        self.shelve(self.anna, "Хоббіт", "read", finished=datetime(2026, 1, 20))
        self.shelve(self.anna, "Ребекка", "read", finished=datetime(2026, 3, 5))
        self.shelve(self.anna, "Таємна історія", "read", finished=datetime(2025, 12, 31))  # інший рік
        self.shelve(self.anna, "Земномор'я", "reading")

        stats = reading_stats(self.anna, year=2026)

        self.assertEqual(stats["monthly"][:3], [2, 0, 1])
        self.assertEqual(sum(stats["monthly"]), 3)
        self.assertEqual(stats["read_this_year"], 3)
        self.assertEqual(stats["goal_percent"], 75)
        self.assertEqual(stats["genres"], [{"name": "Класика", "count": 2}, {"name": "Фентезі", "count": 2}])

    def test_stats_json_embedded_safely(self):
        self.shelve(self.anna, "Піранезі", "read")
        html = self.client.get("/users/u/anna").get_data(as_text=True)

        raw = re.search(r'<script type="application/json" id="reading-stats">(.*?)</script>', html, re.S).group(1)
        data = json.loads(raw)
        self.assertEqual(sum(data["monthly"]), 1)

    def test_reading_goal_form(self):
        self.login(self.anna)
        self.client.post("/users/account/edit", data={"favorite_genre_id": "0", "reading_goal": "24"})
        db.session.expire_all()
        self.assertEqual(db.session.get(User, self.anna.id).profile.reading_goal, 24)

        response = self.client.post("/users/account/edit", data={"favorite_genre_id": "0", "reading_goal": "1000"})
        self.assertEqual(response.status_code, 200)
        self.assertIn("Від 1 до 365", response.get_data(as_text=True))


class SpoilerTests(BaseCase):
    def test_spoiler_markup_hidden_in_feed(self):
        self.login(self.anna)
        self.client.post("/post/create", data={
            "post_type": "review", "book_id": str(self.books["Піранезі"].id), "rating": "5",
            "title": "Рецензія", "content": "<p>Фінал: ||він і є Піранезі||. Раджу!</p>",
            "publish_date": "2026-12-01T10:00", "enabled": "y", "tags": "",
        })

        post = db.session.scalar(db.select(Post))
        self.assertIn('<span class="spoiler">він і є Піранезі</span>', post.content)

        feed = self.client.get("/post").get_data(as_text=True)
        self.assertNotIn("він і є Піранезі", feed)
        self.assertIn("[спойлер]", feed)

        detail = self.client.get(f"/post/{post.id}").get_data(as_text=True)
        self.assertIn('<span class="spoiler">він і є Піранезі</span>', detail)


class RecommendationTests(BaseCase):
    def test_similar_books_same_genre(self):
        similar = similar_books(self.books["Піранезі"])
        titles = {b.title for b in similar}

        self.assertEqual(titles, {"Хоббіт", "Земномор'я"})

    def test_similar_books_ranked_by_reviews(self):
        db.session.add(Post(title="r", content="<p>r</p>", post_type="review", rating=5,
                            book=self.books["Земномор'я"], user_id=self.bohdan.id))
        db.session.commit()

        self.assertEqual(similar_books(self.books["Піранезі"])[0].title, "Земномор'я")

    def test_recommended_books_follow_taste_and_skip_shelved(self):
        self.shelve(self.anna, "Піранезі", "read")
        self.shelve(self.anna, "Хоббіт", "want")

        titles = [b.title for b in recommended_books(self.anna)]
        self.assertEqual(titles, ["Земномор'я"])

    def test_recommended_books_on_catalog_page(self):
        self.shelve(self.anna, "Піранезі", "read")
        self.login(self.anna)

        html = self.client.get("/books/").get_data(as_text=True)
        self.assertIn("Рекомендуємо вам", html)
        self.assertNotIn("Рекомендуємо вам", self.client.get("/books/?q=x").get_data(as_text=True))

    def test_suggested_people_friends_of_friends(self):
        vira, taras = self.make_user("vira"), self.make_user("taras")
        self.anna.follow(self.bohdan)
        self.bohdan.follow(vira)
        db.session.commit()

        people = suggested_people(self.anna, limit=2)
        self.assertEqual(people[0].username, "vira")
        self.assertNotIn(self.anna, people)
        self.assertNotIn(self.bohdan, people)          # уже підписана
        self.assertIn(taras, people)                    # доповнення популярними

        self.login(self.anna)
        self.assertIn("Кого почитати", self.client.get("/users/list").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
