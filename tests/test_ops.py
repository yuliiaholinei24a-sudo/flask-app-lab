"""Документація API (OpenAPI/Swagger), обмеження частоти запитів, обробка помилок і логування."""
import logging
import re
import unittest

from app import create_app, db, limiter
from app.config import TestingConfig
from app.users.models import User


class OpenApiTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.client = self.app.test_client()

    def test_spec_is_served(self):
        spec = self.client.get("/api/v1/openapi.json").get_json()

        self.assertEqual(spec["openapi"], "3.0.3")
        self.assertIn("/posts/{post_id}/comments", spec["paths"])

    def test_every_api_route_is_documented(self):
        spec_paths = self.client.get("/api/v1/openapi.json").get_json()["paths"]
        documented = {
            (path, method.upper())
            for path, ops in spec_paths.items()
            for method in ops if method != "parameters"
        }

        for rule in self.app.url_map.iter_rules():
            if not rule.endpoint.startswith("api.") or rule.endpoint in ("api.openapi_spec", "api.swagger_ui"):
                continue
            path = re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", rule.rule.removeprefix("/api/v1"))
            for method in rule.methods - {"HEAD", "OPTIONS"}:
                with self.subTest(route=f"{method} {path}"):
                    self.assertIn((path, method), documented)

    def test_swagger_ui_page(self):
        html = self.client.get("/api/v1/docs").get_data(as_text=True)

        self.assertIn("SwaggerUIBundle", html)
        self.assertIn("/api/v1/openapi.json", html)


class RateLimitTests(unittest.TestCase):
    def setUp(self):
        # Ліміти мають бути увімкнені вже під час init_app (тоді створюється сховище).
        TestingConfig.RATELIMIT_ENABLED = True
        self.app = create_app("testing")
        limiter.reset()
        self.client = self.app.test_client()
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

    def tearDown(self):
        limiter.reset()
        TestingConfig.RATELIMIT_ENABLED = False
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_login_bruteforce_is_limited(self):
        statuses = [
            self.client.post("/users/login", data={"email": "x@example.com", "password": "wrong"}).status_code
            for _ in range(11)
        ]

        self.assertEqual(statuses[:10], [200] * 10)
        self.assertEqual(statuses[10], 429)
        self.assertEqual(self.client.get("/users/login").status_code, 200)  # GET не обмежується

    def test_api_limit_returns_json(self):
        user = User(username="spammer", email="s@example.com", password="")
        user.set_password("secret123")
        db.session.add(user)
        db.session.commit()
        self.client.post("/users/login", data={"email": "s@example.com", "password": "secret123"})

        from app.posts.models import Post
        post = Post(title="t", content="<p>t</p>", user_id=user.id)
        db.session.add(post)
        db.session.commit()

        codes = [
            self.client.post(f"/api/v1/posts/{post.id}/comments", json={"content": f"#{i}"}).status_code
            for i in range(11)
        ]
        self.assertEqual(codes[:10], [201] * 10)
        self.assertEqual(codes[10], 429)


class ErrorHandlingTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app("testing")
        self.app.config["PROPAGATE_EXCEPTIONS"] = False

        @self.app.get("/__boom")
        def boom():
            raise RuntimeError("тестова помилка")

        self.client = self.app.test_client()

    def test_500_page_and_log(self):
        with self.assertLogs(self.app.logger, level=logging.ERROR) as logs:
            response = self.client.get("/__boom")

        self.assertEqual(response.status_code, 500)
        self.assertIn("Щось пішло не так", response.get_data(as_text=True))
        self.assertNotIn("тестова помилка", response.get_data(as_text=True))  # деталі не світимо
        self.assertTrue(any("Unhandled error" in line for line in logs.output))


class DemoSeedTests(unittest.TestCase):
    def test_demo_seed_is_idempotent(self):
        app = create_app("testing")
        with app.app_context():
            db.create_all()
            runner = app.test_cli_runner()

            first = runner.invoke(args=["demo", "seed", "--password", "pass12345"])
            self.assertEqual(first.exit_code, 0, first.output)
            second = runner.invoke(args=["demo", "seed"])
            self.assertIn("вже є", second.output)

            from app.notifications.models import Notification
            from app.posts.models import Post

            self.assertEqual(db.session.scalar(db.select(db.func.count(Post.id))), 6)
            bookworm = db.session.scalar(db.select(User).where(User.username == "bookworm"))
            self.assertTrue(bookworm.is_admin and bookworm.check_password("pass12345"))
            self.assertGreater(db.session.scalar(
                db.select(db.func.count(Notification.id)).where(Notification.recipient_id == bookworm.id)), 0)
            db.drop_all()


if __name__ == "__main__":
    unittest.main()
