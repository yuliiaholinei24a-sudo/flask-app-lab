"""Специфікація OpenAPI 3 для /api/v1 та сторінка Swagger UI (/api/docs)."""
from flask import jsonify, render_template_string, url_for

from . import api_bp


def _error(description):
    return {"description": description, "content": {"application/json": {"schema": {"$ref": "#/components/schemas/Error"}}}}


AUTH_ERRORS = {
    "400": _error("Відсутній або недійсний CSRF-токен"),
    "401": _error("Потрібна автентифікація"),
    "404": _error("Ресурс не знайдено"),
    "429": _error("Забагато запитів"),
}

POST_ID = {"name": "post_id", "in": "path", "required": True, "schema": {"type": "integer"}}
COMMENT_ID = {"name": "comment_id", "in": "path", "required": True, "schema": {"type": "integer"}}
BOOK_ID = {"name": "book_id", "in": "path", "required": True, "schema": {"type": "integer"}}
USERNAME = {"name": "username", "in": "path", "required": True, "schema": {"type": "string"}}


def json_response(description, schema_ref):
    return {"description": description, "content": {"application/json": {"schema": {"$ref": f"#/components/schemas/{schema_ref}"}}}}


def build_spec():
    like_ok = json_response("Поточний стан лайка", "LikeState")
    follow_ok = json_response("Поточний стан підписки", "FollowState")
    comment_body = {
        "required": True,
        "content": {"application/json": {"schema": {"$ref": "#/components/schemas/CommentInput"}}},
    }

    return {
        "openapi": "3.0.3",
        "info": {
            "title": "Книжкова соцмережа — REST API",
            "version": "1.0.0",
            "description": (
                "API для асинхронної взаємодії сторінок: лайки, коментарі, підписки.\n\n"
                "**Автентифікація** — сесійна cookie (увійдіть на сайті). "
                "**CSRF** — для POST/PATCH/DELETE передайте заголовок `X-CSRFToken` "
                "(значення є в `<meta name=\"csrf-token\">` будь-якої сторінки)."
            ),
        },
        "servers": [{"url": "/api/v1"}],
        "components": {
            "securitySchemes": {
                "session": {"type": "apiKey", "in": "cookie", "name": "session"},
                "csrf": {"type": "apiKey", "in": "header", "name": "X-CSRFToken"},
            },
            "schemas": {
                "Error": {
                    "type": "object",
                    "properties": {"error": {"type": "object", "properties": {
                        "status": {"type": "integer", "example": 422},
                        "message": {"type": "string", "example": "Коментар не може бути порожнім."},
                        "field": {"type": "string", "example": "content"},
                    }}},
                },
                "Author": {"type": "object", "properties": {
                    "id": {"type": "integer"}, "username": {"type": "string"},
                    "display_name": {"type": "string"}, "initials": {"type": "string"},
                    "avatar_url": {"type": "string", "nullable": True}, "profile_url": {"type": "string"},
                }},
                "Comment": {"type": "object", "properties": {
                    "id": {"type": "integer"}, "post_id": {"type": "integer"},
                    "parent_id": {"type": "integer", "nullable": True},
                    "content": {"type": "string", "nullable": True, "description": "null для видаленого коментаря"},
                    "is_deleted": {"type": "boolean"}, "created_at": {"type": "string", "format": "date-time"},
                    "edited": {"type": "boolean"},
                    "author": {"allOf": [{"$ref": "#/components/schemas/Author"}], "nullable": True},
                    "can_edit": {"type": "boolean"}, "can_delete": {"type": "boolean"},
                    "replies": {"type": "array", "items": {"$ref": "#/components/schemas/Comment"}},
                }},
                "CommentList": {"type": "object", "properties": {
                    "post_id": {"type": "integer"}, "count": {"type": "integer"},
                    "comments": {"type": "array", "items": {"$ref": "#/components/schemas/Comment"}},
                }},
                "CommentInput": {"type": "object", "required": ["content"], "properties": {
                    "content": {"type": "string", "maxLength": 2000, "example": "Чудова рецензія!"},
                    "parent_id": {"type": "integer", "description": "id коментаря, на який відповідаємо"},
                }},
                "LikeState": {"type": "object", "properties": {
                    "post_id": {"type": "integer"}, "liked": {"type": "boolean"}, "likes_count": {"type": "integer"},
                }},
                "ShelfInput": {"type": "object", "required": ["status"], "properties": {
                    "status": {"type": "string", "enum": ["want", "reading", "read"]},
                }},
                "ShelfState": {"type": "object", "properties": {
                    "book_id": {"type": "integer"},
                    "status": {"type": "string", "nullable": True, "enum": ["want", "reading", "read", None]},
                    "status_label": {"type": "string", "nullable": True},
                    "counts": {"type": "object", "properties": {
                        "want": {"type": "integer"}, "reading": {"type": "integer"}, "read": {"type": "integer"},
                    }},
                }},
                "FollowState": {"type": "object", "properties": {
                    "username": {"type": "string"}, "following": {"type": "boolean"}, "followers_count": {"type": "integer"},
                }},
            },
        },
        "tags": [{"name": "Лайки"}, {"name": "Коментарі"}, {"name": "Підписки"}, {"name": "Полиці"}],
        "paths": {
            "/posts/{post_id}/like": {
                "parameters": [POST_ID],
                "post": {
                    "tags": ["Лайки"], "summary": "Вподобати публікацію (ідемпотентно)",
                    "security": [{"session": [], "csrf": []}],
                    "responses": {"201": like_ok, "200": json_response("Лайк уже був", "LikeState"), **AUTH_ERRORS},
                },
                "delete": {
                    "tags": ["Лайки"], "summary": "Прибрати вподобання",
                    "security": [{"session": [], "csrf": []}],
                    "responses": {"200": like_ok, **AUTH_ERRORS},
                },
            },
            "/posts/{post_id}/comments": {
                "parameters": [POST_ID],
                "get": {
                    "tags": ["Коментарі"], "summary": "Дерево коментарів публікації (публічно)",
                    "responses": {"200": json_response("Коментарі з відповідями", "CommentList"), "404": AUTH_ERRORS["404"]},
                },
                "post": {
                    "tags": ["Коментарі"], "summary": "Додати коментар або відповідь",
                    "security": [{"session": [], "csrf": []}],
                    "requestBody": comment_body,
                    "responses": {"201": json_response("Створений коментар", "Comment"),
                                  "422": _error("Помилка валідації"), **AUTH_ERRORS},
                },
            },
            "/comments/{comment_id}": {
                "parameters": [COMMENT_ID],
                "patch": {
                    "tags": ["Коментарі"], "summary": "Редагувати власний коментар",
                    "security": [{"session": [], "csrf": []}],
                    "requestBody": comment_body,
                    "responses": {"200": json_response("Оновлений коментар", "Comment"),
                                  "403": _error("Не ваш коментар"), "422": _error("Помилка валідації"), **AUTH_ERRORS},
                },
                "delete": {
                    "tags": ["Коментарі"],
                    "summary": "Видалити коментар (автор коментаря, автор поста або адмін)",
                    "security": [{"session": [], "csrf": []}],
                    "responses": {"204": {"description": "Видалено"}, "403": _error("Немає прав"), **AUTH_ERRORS},
                },
            },
            "/books/{book_id}/shelf": {
                "parameters": [BOOK_ID],
                "put": {
                    "tags": ["Полиці"], "summary": "Поставити книгу на полицю або змінити полицю",
                    "description": "Статус `read` фіксує дату прочитання (для статистики).",
                    "security": [{"session": [], "csrf": []}],
                    "requestBody": {"required": True, "content": {"application/json": {
                        "schema": {"$ref": "#/components/schemas/ShelfInput"}}}},
                    "responses": {"201": json_response("Книгу додано на полицю", "ShelfState"),
                                  "200": json_response("Полицю змінено", "ShelfState"),
                                  "422": _error("Невідома полиця"), **AUTH_ERRORS},
                },
                "delete": {
                    "tags": ["Полиці"], "summary": "Прибрати книгу з полиць",
                    "security": [{"session": [], "csrf": []}],
                    "responses": {"200": json_response("Стан після видалення", "ShelfState"), **AUTH_ERRORS},
                },
            },
            "/users/{username}/follow": {
                "parameters": [USERNAME],
                "post": {
                    "tags": ["Підписки"], "summary": "Підписатися на користувача",
                    "security": [{"session": [], "csrf": []}],
                    "responses": {"201": follow_ok, "200": json_response("Підписка вже була", "FollowState"), **AUTH_ERRORS},
                },
                "delete": {
                    "tags": ["Підписки"], "summary": "Відписатися",
                    "security": [{"session": [], "csrf": []}],
                    "responses": {"200": follow_ok, **AUTH_ERRORS},
                },
            },
        },
    }


@api_bp.get("/openapi.json")
def openapi_spec():
    return jsonify(build_spec())


SWAGGER_PAGE = """<!DOCTYPE html>
<html lang="uk">
<head>
  <meta charset="utf-8">
  <title>API · документація</title>
  <link rel="icon" href="{{ url_for('static', filename='images/favicon.svg') }}" type="image/svg+xml">
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui.css">
  <style>
    body { margin: 0; background: #f7f4ef; }
    .topbar { display: none; }
    .swagger-ui .info .title, .swagger-ui .opblock-tag { color: #684b35; }
  </style>
</head>
<body>
  <div id="swagger"></div>
  <script src="https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.17.14/swagger-ui-bundle.js"></script>
  <script>
    SwaggerUIBundle({
      url: "{{ spec_url }}",
      dom_id: "#swagger",
      // Сесійна cookie надсилається автоматично; CSRF-токен підставляємо самі.
      requestInterceptor: (req) => { req.headers["X-CSRFToken"] = "{{ csrf_token() }}"; return req; },
    });
  </script>
</body>
</html>"""


@api_bp.get("/docs")
def swagger_ui():
    return render_template_string(SWAGGER_PAGE, spec_url=url_for("api.openapi_spec"))
