"""Соціальні функції: профілі, підписки, персональна стрічка, лайки, коментарі (REST API)."""
import io
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from PIL import Image

from app import create_app, db
from app.books.models import Genre
from app.posts.models import Comment, Post
from app.users.models import ROLE_ADMIN, Profile, User


class SocialTestCase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.app = create_app("testing")
        self.app.config["UPLOAD_FOLDER"] = self.temp_dir.name
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        self.anna = self.create_user("anna")
        self.bohdan = self.create_user("bohdan")
        self.vira = self.create_user("vira")
        self.admin = self.create_user("admin", role=ROLE_ADMIN)

        self.anna_post = self.create_post(self.anna, "Пост Анни")
        self.bohdan_post = self.create_post(self.bohdan, "Пост Богдана")
        self.vira_post = self.create_post(self.vira, "Пост Віри")

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()
        self.temp_dir.cleanup()

    # ---------- helpers ----------

    def create_user(self, username, role=None):
        user = User(username=username, email=f"{username}@example.com", password="")
        if role:
            user.role = role
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
        return user

    def create_post(self, user, title, **fields):
        post = Post(
            title=title,
            content=f"<p>{title}</p>",
            posted=fields.pop("posted", datetime(2026, 12, 1)),
            user_id=user.id,
            **fields,
        )
        db.session.add(post)
        db.session.commit()
        return post

    def login(self, user):
        self.client.get("/users/logout")
        self.client.post("/users/login", data={"email": user.email, "password": "secret123"})

    def api(self, method, url, json=None):
        return getattr(self.client, method)(url, json=json)


class ProfileTests(SocialTestCase):
    def test_public_profile(self):
        profile = Profile(user=self.anna, display_name="Анна Читачка", bio="Люблю детективи")
        db.session.add(profile)
        db.session.commit()

        html = self.client.get("/users/u/anna").get_data(as_text=True)

        self.assertIn("Анна Читачка", html)
        self.assertIn("@anna", html)
        self.assertIn("Люблю детективи", html)
        self.assertIn("Пост Анни", html)
        self.assertNotIn("anna@example.com", html)

    def test_unknown_profile_404(self):
        self.assertEqual(self.client.get("/users/u/nobody").status_code, 404)

    def test_drafts_visible_only_to_owner_on_profile(self):
        self.create_post(self.anna, "Чернетка Анни", is_active=False)

        self.assertNotIn("Чернетка Анни", self.client.get("/users/u/anna").get_data(as_text=True))

        self.login(self.anna)
        self.assertIn("Чернетка Анни", self.client.get("/users/u/anna").get_data(as_text=True))

    def test_edit_profile_with_square_avatar(self):
        genre = Genre(name="Детектив", slug="detective")
        db.session.add(genre)
        db.session.commit()

        image = io.BytesIO()
        Image.new("RGB", (800, 500), (200, 150, 100)).save(image, format="PNG")
        image.seek(0)

        self.login(self.anna)
        response = self.client.post(
            "/users/account/edit",
            data={
                "display_name": "Анна",
                "bio": "Читаю щовечора",
                "favorite_genre_id": str(genre.id),
                "avatar": (image, "me.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        profile = db.session.get(User, self.anna.id).profile
        self.assertEqual(profile.display_name, "Анна")
        self.assertEqual(profile.favorite_genre_id, genre.id)

        avatar = Path(self.temp_dir.name) / "avatars" / profile.avatar
        with Image.open(avatar) as saved:
            self.assertEqual(saved.size, (256, 256))

    def test_profile_bio_is_escaped(self):
        db.session.add(Profile(user=self.anna, bio="<script>alert(1)</script>"))
        db.session.commit()

        html = self.client.get("/users/u/anna").get_data(as_text=True)
        self.assertNotIn("<script>alert(1)", html)

    def test_readers_search(self):
        db.session.add(Profile(user=self.vira, display_name="Віра Книжкова"))
        db.session.commit()

        html = self.client.get("/users/list?q=книжк").get_data(as_text=True)
        self.assertIn("@vira", html)
        self.assertNotIn("@bohdan", html)

        html = self.client.get("/users/list?q=@bohd").get_data(as_text=True)
        self.assertIn("@bohdan", html)


class FollowTests(SocialTestCase):
    def test_follow_requires_login(self):
        response = self.api("post", "/api/v1/users/bohdan/follow")

        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.get_json())

    def test_follow_and_unfollow(self):
        self.login(self.anna)

        response = self.api("post", "/api/v1/users/bohdan/follow")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json(), {"username": "bohdan", "following": True, "followers_count": 1})

        again = self.api("post", "/api/v1/users/bohdan/follow")
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.get_json()["followers_count"], 1)

        response = self.api("delete", "/api/v1/users/bohdan/follow")
        self.assertEqual(response.get_json(), {"username": "bohdan", "following": False, "followers_count": 0})

    def test_cannot_follow_self(self):
        self.login(self.anna)
        response = self.api("post", "/api/v1/users/anna/follow")

        self.assertEqual(response.status_code, 400)

    def test_follow_unknown_user(self):
        self.login(self.anna)
        response = self.api("post", "/api/v1/users/ghost/follow")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["status"], 404)

    def test_followers_pages(self):
        self.anna.follow(self.bohdan)
        self.vira.follow(self.bohdan)
        db.session.commit()

        html = self.client.get("/users/u/bohdan/followers").get_data(as_text=True)
        self.assertIn("@anna", html)
        self.assertIn("@vira", html)

        html = self.client.get("/users/u/anna/following").get_data(as_text=True)
        self.assertIn("@bohdan", html)
        self.assertNotIn("@vira", html)

    def test_personal_feed(self):
        self.anna.follow(self.bohdan)
        db.session.commit()
        self.login(self.anna)

        html = self.client.get("/post?scope=following").get_data(as_text=True)
        self.assertIn("Пост Богдана", html)
        self.assertIn("Пост Анни", html)       # власні пости теж у стрічці
        self.assertNotIn("Пост Віри", html)

        html = self.client.get("/post").get_data(as_text=True)
        self.assertIn("Пост Віри", html)

    def test_personal_feed_requires_login(self):
        response = self.client.get("/post?scope=following")

        self.assertEqual(response.status_code, 302)
        self.assertIn("/users/login", response.headers["Location"])

    def test_deleting_user_removes_follows(self):
        self.anna.follow(self.bohdan)
        self.bohdan.follow(self.anna)
        db.session.commit()

        db.session.delete(self.anna)
        db.session.commit()

        self.assertEqual(self.bohdan.followers_count(), 0)
        self.assertEqual(self.bohdan.following_count(), 0)


class LikeTests(SocialTestCase):
    def test_like_requires_login(self):
        self.assertEqual(self.api("post", f"/api/v1/posts/{self.anna_post.id}/like").status_code, 401)

    def test_like_unlike(self):
        url = f"/api/v1/posts/{self.anna_post.id}/like"
        self.login(self.bohdan)

        response = self.api("post", url)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json(), {"post_id": self.anna_post.id, "liked": True, "likes_count": 1})

        self.assertEqual(self.api("post", url).get_json()["likes_count"], 1)  # ідемпотентно

        self.login(self.vira)
        self.assertEqual(self.api("post", url).get_json()["likes_count"], 2)

        response = self.api("delete", url)
        self.assertEqual(response.get_json(), {"post_id": self.anna_post.id, "liked": False, "likes_count": 1})

    def test_like_draft_of_other_user_is_404(self):
        draft = self.create_post(self.anna, "Чернетка", is_active=False)
        self.login(self.bohdan)

        self.assertEqual(self.api("post", f"/api/v1/posts/{draft.id}/like").status_code, 404)

    def test_like_state_rendered_on_feed(self):
        self.login(self.bohdan)
        self.api("post", f"/api/v1/posts/{self.anna_post.id}/like")

        html = self.client.get("/post").get_data(as_text=True)
        self.assertIn('aria-pressed="true"', html)

    def test_api_csrf_protection(self):
        self.login(self.bohdan)
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.api("post", f"/api/v1/posts/{self.anna_post.id}/like")
        self.assertEqual(response.status_code, 400)
        self.assertIn("CSRF", response.get_json()["error"]["message"])

    def test_unknown_api_route_returns_json(self):
        response = self.client.get("/api/v1/nothing")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json()["error"]["status"], 404)

        response = self.client.put(f"/api/v1/posts/{self.anna_post.id}/like")
        self.assertEqual(response.status_code, 405)
        self.assertIn("error", response.get_json())


class CommentTests(SocialTestCase):
    def url(self, post=None):
        return f"/api/v1/posts/{(post or self.anna_post).id}/comments"

    def add(self, content="Чудова думка!", parent_id=None, post=None):
        payload = {"content": content}
        if parent_id is not None:
            payload["parent_id"] = parent_id
        return self.api("post", self.url(post), payload)

    def test_list_is_public(self):
        response = self.client.get(self.url())

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json(), {"post_id": self.anna_post.id, "count": 0, "comments": []})

    def test_create_requires_login(self):
        self.assertEqual(self.add().status_code, 401)

    def test_create_and_list(self):
        self.login(self.bohdan)
        response = self.add("  Згодна з кожним словом  ")

        self.assertEqual(response.status_code, 201)
        data = response.get_json()
        self.assertEqual(data["content"], "Згодна з кожним словом")
        self.assertEqual(data["author"]["username"], "bohdan")
        self.assertTrue(data["can_edit"])

        listing = self.client.get(self.url()).get_json()
        self.assertEqual(listing["count"], 1)
        self.assertEqual(listing["comments"][0]["id"], data["id"])

    def test_validation(self):
        self.login(self.bohdan)

        for payload in ({}, {"content": "   "}, {"content": 123}, {"content": "x" * 2001}):
            with self.subTest(payload=str(payload)[:30]):
                response = self.api("post", self.url(), payload)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.get_json()["error"]["field"], "content")

        self.assertEqual(self.client.post(self.url(), data="не json").status_code, 422)

    def test_content_is_stored_as_plain_text(self):
        self.login(self.bohdan)
        data = self.add("<img src=x onerror=alert(1)>").get_json()

        # API повертає текст як є; на сторінці він вставляється через textContent.
        self.assertEqual(data["content"], "<img src=x onerror=alert(1)>")

    def test_replies_are_one_level_deep(self):
        self.login(self.bohdan)
        root = self.add("Корінь").get_json()

        self.login(self.vira)
        reply = self.add("Відповідь", parent_id=root["id"]).get_json()
        nested = self.add("Відповідь на відповідь", parent_id=reply["id"]).get_json()

        self.assertEqual(reply["parent_id"], root["id"])
        self.assertEqual(nested["parent_id"], root["id"])

        listing = self.client.get(self.url()).get_json()
        self.assertEqual(len(listing["comments"]), 1)
        self.assertEqual(len(listing["comments"][0]["replies"]), 2)
        self.assertEqual(listing["count"], 3)

    def test_reply_to_comment_of_other_post_rejected(self):
        self.login(self.bohdan)
        other = self.add("На іншому пості", post=self.vira_post).get_json()

        response = self.add("Хитра відповідь", parent_id=other["id"])
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.get_json()["error"]["field"], "parent_id")

    def test_edit_only_own_comment(self):
        self.login(self.bohdan)
        comment = self.add("Було").get_json()

        response = self.api("patch", f"/api/v1/comments/{comment['id']}", {"content": "Стало"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["content"], "Стало")
        self.assertTrue(response.get_json()["edited"])

        self.login(self.admin)  # навіть адмін не редагує чужі слова
        response = self.api("patch", f"/api/v1/comments/{comment['id']}", {"content": "Хак"})
        self.assertEqual(response.status_code, 403)

    def test_delete_permissions(self):
        self.login(self.bohdan)
        first = self.add("Перший").get_json()
        second = self.add("Другий").get_json()
        third = self.add("Третій").get_json()

        self.login(self.vira)
        self.assertEqual(self.api("delete", f"/api/v1/comments/{first['id']}").status_code, 403)

        self.login(self.bohdan)   # автор коментаря
        self.assertEqual(self.api("delete", f"/api/v1/comments/{first['id']}").status_code, 204)

        self.login(self.anna)     # автор поста модерує свої обговорення
        self.assertEqual(self.api("delete", f"/api/v1/comments/{second['id']}").status_code, 204)

        self.login(self.admin)
        self.assertEqual(self.api("delete", f"/api/v1/comments/{third['id']}").status_code, 204)

        self.assertEqual(self.client.get(self.url()).get_json()["count"], 0)

    def test_deleting_comment_with_replies_keeps_thread(self):
        self.login(self.bohdan)
        root = self.add("Корінь").get_json()
        self.login(self.vira)
        reply = self.add("Відповідь", parent_id=root["id"]).get_json()

        self.login(self.bohdan)
        self.api("delete", f"/api/v1/comments/{root['id']}")

        listing = self.client.get(self.url()).get_json()
        self.assertTrue(listing["comments"][0]["is_deleted"])
        self.assertIsNone(listing["comments"][0]["content"])
        self.assertIsNone(listing["comments"][0]["author"])
        self.assertEqual(listing["count"], 1)

        # Остання відповідь видалена — прибирається і «порожній» корінь.
        self.login(self.vira)
        self.api("delete", f"/api/v1/comments/{reply['id']}")
        self.assertEqual(self.client.get(self.url()).get_json()["comments"], [])
        self.assertEqual(db.session.scalar(db.select(db.func.count(Comment.id))), 0)

    def test_comments_count_on_cards(self):
        self.login(self.bohdan)
        self.add("Раз")
        self.add("Два")

        db.session.expire_all()
        self.assertEqual(db.session.get(Post, self.anna_post.id).comments_count, 2)

    def test_deleting_post_removes_comments_and_likes(self):
        self.login(self.bohdan)
        self.add("Коментар")
        self.api("post", f"/api/v1/posts/{self.anna_post.id}/like")

        db.session.delete(db.session.get(Post, self.anna_post.id))
        db.session.commit()

        self.assertEqual(db.session.scalar(db.select(db.func.count(Comment.id))), 0)
        self.assertEqual(db.session.get(User, self.bohdan.id).liked_posts, [])


if __name__ == "__main__":
    unittest.main()
