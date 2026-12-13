"""Внутрішні сповіщення, email-сповіщення та адміністративна панель."""
import unittest
from datetime import datetime

from app import create_app, db, mail
from app.notifications.models import Notification
from app.posts.models import Comment, Post
from app.users.models import ROLE_ADMIN, Profile, User


class BaseCase(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        self.anna = self.make_user("anna")
        self.bohdan = self.make_user("bohdan")
        self.admin = self.make_user("boss", role=ROLE_ADMIN)
        self.post = Post(title="Пост Анни", content="<p>Текст</p>", posted=datetime(2026, 12, 1), user_id=self.anna.id)
        db.session.add(self.post)
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def make_user(self, username, role=None):
        user = User(username=username, email=f"{username}@example.com", password="")
        if role:
            user.role = role
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
        return user

    def login(self, user):
        self.client.get("/users/logout")
        self.client.post("/users/login", data={"email": user.email, "password": "secret123"})

    def notifications_of(self, user):
        return db.session.scalars(
            db.select(Notification).where(Notification.recipient_id == user.id).order_by(Notification.id)
        ).all()


class NotificationTests(BaseCase):
    def test_follow_creates_notification_and_email(self):
        self.login(self.bohdan)
        with mail.record_messages() as outbox:
            self.client.post("/api/v1/users/anna/follow")

        [note] = self.notifications_of(self.anna)
        self.assertEqual((note.kind, note.actor_id), ("follow", self.bohdan.id))

        self.assertEqual(len(outbox), 1)
        self.assertEqual(outbox[0].recipients, ["anna@example.com"])
        self.assertIn("новий підписник", outbox[0].subject)
        self.assertIn("bohdan", outbox[0].body)
        self.assertIn("/users/u/bohdan", outbox[0].html)

    def test_unfollow_retracts_unread_notification(self):
        self.login(self.bohdan)
        self.client.post("/api/v1/users/anna/follow")
        self.client.delete("/api/v1/users/anna/follow")

        self.assertEqual(self.notifications_of(self.anna), [])

    def test_like_notifies_without_email(self):
        self.login(self.bohdan)
        with mail.record_messages() as outbox:
            self.client.post(f"/api/v1/posts/{self.post.id}/like")

        self.assertEqual([n.kind for n in self.notifications_of(self.anna)], ["like"])
        self.assertEqual(outbox, [])

        self.client.delete(f"/api/v1/posts/{self.post.id}/like")
        self.assertEqual(self.notifications_of(self.anna), [])

    def test_own_actions_do_not_notify(self):
        self.login(self.anna)
        self.client.post(f"/api/v1/posts/{self.post.id}/like")
        self.client.post(f"/api/v1/posts/{self.post.id}/comments", json={"content": "Сама собі"})

        self.assertEqual(self.notifications_of(self.anna), [])

    def test_comment_and_reply_notifications(self):
        self.login(self.bohdan)
        root = self.client.post(f"/api/v1/posts/{self.post.id}/comments", json={"content": "Чудово"}).get_json()

        self.login(self.admin)
        with mail.record_messages() as outbox:
            self.client.post(
                f"/api/v1/posts/{self.post.id}/comments",
                json={"content": "Згоден", "parent_id": root["id"]},
            )

        self.assertEqual([n.kind for n in self.notifications_of(self.anna)], ["comment", "comment"])
        self.assertEqual([n.kind for n in self.notifications_of(self.bohdan)], ["reply"])
        self.assertEqual(sorted(m.recipients[0] for m in outbox), ["anna@example.com", "bohdan@example.com"])

    def test_reply_to_post_author_is_single_notification(self):
        self.login(self.anna)
        root = self.client.post(f"/api/v1/posts/{self.post.id}/comments", json={"content": "Питання?"}).get_json()

        self.login(self.bohdan)
        self.client.post(f"/api/v1/posts/{self.post.id}/comments", json={"content": "Відповідь", "parent_id": root["id"]})

        self.assertEqual([n.kind for n in self.notifications_of(self.anna)], ["reply"])

    def test_email_opt_out(self):
        db.session.add(Profile(user=self.anna, email_notifications=False))
        db.session.commit()

        self.login(self.bohdan)
        with mail.record_messages() as outbox:
            self.client.post("/api/v1/users/anna/follow")

        self.assertEqual(len(self.notifications_of(self.anna)), 1)
        self.assertEqual(outbox, [])

    def test_profile_form_saves_email_preference(self):
        self.login(self.anna)
        self.client.post("/users/account/edit", data={"favorite_genre_id": "0"})

        db.session.expire_all()
        self.assertFalse(db.session.get(User, self.anna.id).profile.email_notifications)

    def test_bell_counter_and_page_marks_read(self):
        self.login(self.bohdan)
        self.client.post("/api/v1/users/anna/follow")
        self.client.post(f"/api/v1/posts/{self.post.id}/like")

        self.login(self.anna)
        self.assertIn('nav-bell-badge">2<', self.client.get("/post").get_data(as_text=True))

        html = self.client.get("/notifications/").get_data(as_text=True)
        self.assertIn("підписується на вас", html)
        self.assertIn("вподобав(-ла) вашу публікацію «Пост Анни»", html)

        self.assertNotIn("nav-bell-badge", self.client.get("/post").get_data(as_text=True))
        self.assertTrue(all(n.is_read for n in self.notifications_of(self.anna)))

    def test_notifications_require_login(self):
        response = self.client.get("/notifications/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/users/login", response.headers["Location"])

    def test_deleting_post_removes_its_notifications(self):
        self.login(self.bohdan)
        self.client.post(f"/api/v1/posts/{self.post.id}/like")

        db.session.delete(db.session.get(Post, self.post.id))
        db.session.commit()

        self.assertEqual(self.notifications_of(self.anna), [])

    def test_mail_failure_does_not_break_request(self):
        def broken_send(message):
            raise ConnectionError("SMTP недоступний")

        original = mail.send
        mail.send = broken_send
        try:
            self.login(self.bohdan)
            response = self.client.post("/api/v1/users/anna/follow")
        finally:
            mail.send = original

        self.assertEqual(response.status_code, 201)
        self.assertEqual(len(self.notifications_of(self.anna)), 1)


class AdminTests(BaseCase):
    PAGES = ["/admin/", "/admin/user/", "/admin/post/", "/admin/comment/", "/admin/book/", "/admin/genre/", "/admin/tag/"]

    def test_anonymous_redirected_to_login(self):
        for path in self.PAGES:
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 302)
                self.assertIn("/users/login", response.headers["Location"])

    def test_regular_user_forbidden(self):
        self.login(self.bohdan)
        for path in self.PAGES:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 403)

    def test_admin_pages_render(self):
        db.session.add(Comment(post=self.post, user=self.bohdan, content="Коментар для модерації"))
        db.session.commit()
        self.login(self.admin)

        for path in self.PAGES:
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

        self.assertIn("Пост Анни", self.client.get("/admin/post/").get_data(as_text=True))
        self.assertIn("Коментар для модерації", self.client.get("/admin/comment/").get_data(as_text=True))
        self.assertNotIn("$2b$", self.client.get("/admin/user/").get_data(as_text=True))  # без хешів паролів

    def test_admin_link_only_for_admins(self):
        self.login(self.bohdan)
        self.assertNotIn("/admin/", self.client.get("/post").get_data(as_text=True))

        self.login(self.admin)
        self.assertIn("/admin/", self.client.get("/post").get_data(as_text=True))

    def test_hide_action_moderates_posts(self):
        self.login(self.admin)
        response = self.client.post(
            "/admin/post/action/",
            data={"action": "hide", "rowid": [str(self.post.id)]},
        )
        self.assertEqual(response.status_code, 302)

        db.session.expire_all()
        self.assertFalse(db.session.get(Post, self.post.id).is_active)

    def test_admin_edit_sanitizes_content(self):
        self.login(self.admin)
        self.client.post(
            f"/admin/post/edit/?id={self.post.id}",
            data={
                "title": "Пост Анни",
                "post_type": "discussion",
                "content": "<p>ok</p><script>alert(1)</script>",
                "is_active": "y",
            },
        )

        db.session.expire_all()
        content = db.session.get(Post, self.post.id).content
        self.assertIn("<p>ok</p>", content)
        self.assertNotIn("<script", content)

    def test_admin_cannot_demote_self(self):
        self.login(self.admin)
        self.client.post(
            f"/admin/user/edit/?id={self.admin.id}",
            data={"username": "boss", "email": "boss@example.com", "role": "user"},
        )

        db.session.expire_all()
        self.assertTrue(db.session.get(User, self.admin.id).is_admin)

    def test_admin_change_role(self):
        self.login(self.admin)
        self.client.post(
            f"/admin/user/edit/?id={self.bohdan.id}",
            data={"username": "bohdan", "email": "bohdan@example.com", "role": "admin"},
        )

        db.session.expire_all()
        self.assertTrue(db.session.get(User, self.bohdan.id).is_admin)

    def test_admin_forms_require_csrf(self):
        self.login(self.admin)
        self.app.config["WTF_CSRF_ENABLED"] = True

        response = self.client.post("/admin/post/action/", data={"action": "hide", "rowid": [str(self.post.id)]})
        self.assertEqual(response.status_code, 400)

        db.session.expire_all()
        self.assertTrue(db.session.get(Post, self.post.id).is_active)


if __name__ == "__main__":
    unittest.main()
