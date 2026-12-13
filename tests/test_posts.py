import unittest
from datetime import datetime

from app import create_app, db
from app.posts.models import Post
from app.users.models import ROLE_ADMIN, User


class PostTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        self.author = self.create_user("yuliia", "yuliia@example.com")
        self.other = self.create_user("stranger", "stranger@example.com")
        self.admin = self.create_user("boss", "boss@example.com", role=ROLE_ADMIN)

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    # ---------- helpers ----------

    def create_user(self, username, email, password="secret123", role=None):
        user = User(username=username, email=email, password="")
        if role:
            user.role = role
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, user, password="secret123"):
        return self.client.post(
            "/users/login",
            data={"email": user.email, "password": password},
        )

    def data(self, **changes):
        data = {
            "title": "Новий пост",
            "content": "Текст нового поста",
            "post_type": "discussion",
            "publish_date": "2026-11-12T12:30",
            "enabled": "y",
            "book_id": "0",
            "rating": "0",
        }
        data.update(changes)
        return data

    def add_post(self, **changes):
        data = {
            "title": "Початковий пост",
            "content": "Початковий текст",
            "posted": datetime(2026, 11, 12, 12, 30),
            "post_type": "discussion",
            "user_id": self.author.id,
            "is_active": True,
        }
        data.update(changes)

        post = Post(**data)
        db.session.add(post)
        db.session.commit()

        return post.id

    # ---------- create ----------

    def test_create_requires_login(self):
        for method in (self.client.get, self.client.post):
            with self.subTest(method=method.__name__):
                response = method("/post/create")
                self.assertEqual(response.status_code, 302)
                self.assertIn("/users/login", response.headers["Location"])

        self.assertIsNone(db.session.scalar(db.select(Post)))

    def test_create_page(self):
        self.login(self.author)
        response = self.client.get("/post/create")

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Автор", response.get_data(as_text=True))

    def test_create_post_sets_current_user_as_author(self):
        self.login(self.other)
        response = self.client.post("/post/create", data=self.data())

        self.assertEqual(response.status_code, 302)

        post = db.session.scalar(db.select(Post))
        self.assertEqual(post.title, "Новий пост")
        self.assertEqual(post.user_id, self.other.id)

        page = self.client.get(response.headers["Location"])
        self.assertIn("Публікацію створено.", page.get_data(as_text=True))

    def test_create_ignores_forged_author(self):
        self.login(self.other)
        self.client.post(
            "/post/create",
            data=self.data(author_id=str(self.admin.id), user_id=str(self.admin.id)),
        )

        post = db.session.scalar(db.select(Post))
        self.assertEqual(post.user_id, self.other.id)

    def test_invalid_form(self):
        self.login(self.author)

        for changes in [{"title": " "}, {"post_type": "invalid"}, {"content": "<p>&nbsp;</p>"}]:
            with self.subTest(changes=changes):
                response = self.client.post("/post/create", data=self.data(**changes))

                self.assertEqual(response.status_code, 200)
                self.assertIsNone(db.session.scalar(db.select(Post)))

    # ---------- read ----------

    def test_list_filters_and_sorts(self):
        self.add_post(title="Старий пост", posted=datetime(2026, 1, 1))
        self.add_post(title="Новіший пост", posted=datetime(2026, 2, 1))
        self.add_post(title="Прихований пост", is_active=False)

        response = self.client.get("/post")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("Прихований пост", html)
        self.assertLess(html.index("Новіший пост"), html.index("Старий пост"))

    def test_detail_for_anonymous_has_no_edit_buttons(self):
        post_id = self.add_post()
        response = self.client.get(f"/post/{post_id}")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn("Початковий текст", html)
        self.assertNotIn(f"/post/{post_id}/update", html)
        self.assertNotIn(self.author.email, html)

    def test_detail_shows_edit_buttons_to_author(self):
        post_id = self.add_post()
        self.login(self.author)

        html = self.client.get(f"/post/{post_id}").get_data(as_text=True)
        self.assertIn(f"/post/{post_id}/update", html)

    def test_hidden_post_visible_only_to_author_and_admin(self):
        post_id = self.add_post(is_active=False)

        self.assertEqual(self.client.get(f"/post/{post_id}").status_code, 404)

        self.login(self.other)
        self.assertEqual(self.client.get(f"/post/{post_id}").status_code, 404)
        self.client.get("/users/logout")

        self.login(self.author)
        self.assertEqual(self.client.get(f"/post/{post_id}").status_code, 200)
        self.client.get("/users/logout")

        self.login(self.admin)
        self.assertEqual(self.client.get(f"/post/{post_id}").status_code, 200)

    # ---------- update ----------

    def test_update_prefills_form(self):
        post_id = self.add_post(is_active=False)
        self.login(self.author)

        response = self.client.get(f"/post/{post_id}/update")
        html = response.get_data(as_text=True)

        self.assertEqual(response.status_code, 200)
        self.assertIn('value="2026-11-12T12:30"', html)
        self.assertNotRegex(html, r'<input[^>]*checked[^>]*id="enabled"')
        self.assertRegex(html, r'<input[^>]*id="enabled"')

    def test_update_post_by_author(self):
        post_id = self.add_post()
        self.login(self.author)

        data = self.data(title="Оновлений пост")
        data.pop("enabled")

        response = self.client.post(f"/post/{post_id}/update", data=data)
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        post = db.session.get(Post, post_id)

        self.assertEqual(post.title, "Оновлений пост")
        self.assertEqual(post.user_id, self.author.id)
        self.assertFalse(post.is_active)

    def test_update_forbidden_for_other_user(self):
        post_id = self.add_post()
        self.login(self.other)

        self.assertEqual(self.client.get(f"/post/{post_id}/update").status_code, 403)

        response = self.client.post(
            f"/post/{post_id}/update",
            data=self.data(title="Зламаний пост"),
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("Доступ заборонено", response.get_data(as_text=True))

        db.session.expire_all()
        self.assertEqual(db.session.get(Post, post_id).title, "Початковий пост")

    def test_admin_can_update_any_post_and_author_is_kept(self):
        post_id = self.add_post()
        self.login(self.admin)

        response = self.client.post(
            f"/post/{post_id}/update",
            data=self.data(title="Відредаговано адміном"),
        )
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        post = db.session.get(Post, post_id)
        self.assertEqual(post.title, "Відредаговано адміном")
        self.assertEqual(post.user_id, self.author.id)

    def test_invalid_update_preserves_data(self):
        post_id = self.add_post()
        self.login(self.author)

        response = self.client.post(
            f"/post/{post_id}/update",
            data=self.data(
                title="",
                content="Введений текст",
                publish_date="2026-12-01T09:15",
            ),
        )
        html = response.get_data(as_text=True)

        self.assertIn("Введений текст", html)
        self.assertIn('value="2026-12-01T09:15"', html)

        db.session.expire_all()
        self.assertEqual(db.session.get(Post, post_id).title, "Початковий пост")

    # ---------- delete ----------

    def test_delete_post_by_author(self):
        post_id = self.add_post()
        self.login(self.author)

        response = self.client.get(f"/post/{post_id}/delete")
        self.assertEqual(response.status_code, 200)
        self.assertIsNotNone(db.session.get(Post, post_id))

        response = self.client.post(f"/post/{post_id}/delete")
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        self.assertIsNone(db.session.get(Post, post_id))

    def test_delete_forbidden_for_other_user(self):
        post_id = self.add_post()
        self.login(self.other)

        response = self.client.post(f"/post/{post_id}/delete")
        self.assertEqual(response.status_code, 403)

        db.session.expire_all()
        self.assertIsNotNone(db.session.get(Post, post_id))

    def test_admin_can_delete_any_post(self):
        post_id = self.add_post()
        self.login(self.admin)

        response = self.client.post(f"/post/{post_id}/delete")
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        self.assertIsNone(db.session.get(Post, post_id))

    def test_delete_requires_login(self):
        post_id = self.add_post()

        response = self.client.post(f"/post/{post_id}/delete")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/users/login", response.headers["Location"])
        self.assertIsNotNone(db.session.get(Post, post_id))

    def test_csrf_protection(self):
        post_id = self.add_post()
        self.login(self.author)
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.client.post(f"/post/{post_id}/delete")

        self.assertEqual(response.status_code, 400)
        self.assertIsNotNone(db.session.get(Post, post_id))

    # ---------- errors ----------

    def test_404(self):
        self.login(self.author)

        for path in [
            "/post/9999",
            "/post/9999/update",
            "/post/9999/delete",
            "/missing",
        ]:
            with self.subTest(path=path):
                response = self.client.get(path)

                self.assertEqual(response.status_code, 404)
                self.assertIn("Сторінку не знайдено", response.get_data(as_text=True))


class RoleCommandTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        user = User(username="reader", email="reader@example.com", password="")
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_new_user_has_user_role(self):
        user = db.session.scalar(db.select(User))
        self.assertEqual(user.role, "user")
        self.assertFalse(user.is_admin)

    def test_set_role_command(self):
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=["users", "set-role", "reader@example.com", "admin"])

        self.assertEqual(result.exit_code, 0, result.output)

        db.session.expire_all()
        self.assertTrue(db.session.scalar(db.select(User)).is_admin)

    def test_set_role_unknown_email(self):
        runner = self.app.test_cli_runner()
        result = runner.invoke(args=["users", "set-role", "nobody@example.com", "admin"])

        self.assertNotEqual(result.exit_code, 0)


if __name__ == "__main__":
    unittest.main()
