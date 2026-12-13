"""Робота з форматованим (HTML) вмістом публікацій.

HTML із візуального редактора ніколи не довіряємо: перед збереженням і
перед виведенням він проходить через білий список тегів nh3 (захист від XSS).
"""
import re

import nh3
from markupsafe import Markup, escape


ALLOWED_TAGS = {
    "p", "br", "strong", "b", "em", "i", "u", "s",
    "h2", "h3", "h4", "blockquote", "ul", "ol", "li",
    "a", "code", "pre", "hr", "span",
}
ALLOWED_ATTRIBUTES = {"a": {"href", "title"}}
ALLOWED_CLASSES = {"span": {"spoiler"}}
URL_SCHEMES = {"http", "https", "mailto"}


def clean_html(html) -> str:
    return nh3.clean(
        html or "",
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        allowed_classes=ALLOWED_CLASSES,
        url_schemes=URL_SCHEMES,
        link_rel="noopener noreferrer nofollow",
    )


def html_to_text(html) -> str:
    """Текст без тегів — для анонсів у стрічці та перевірки на порожнечу."""
    # Між блоками (абзаци, пункти списку) ставимо пробіл, інакше слова злипаються.
    spaced = re.sub(r"</(?:p|h[1-6]|li|blockquote|pre)>|<br\s*/?>", lambda m: m.group(0) + " ", clean_html(html))
    text = Markup(spaced).striptags()
    return re.sub(r"\s+", " ", text).strip()


def looks_like_html(value) -> bool:
    return bool(re.search(r"<[a-zA-Z/][^>]*>", value or ""))


def rich_text(value) -> Markup:
    """Jinja-фільтр: безпечний HTML поста.

    Старі пости (до lab10) зберігалися простим текстом — для них
    екрануємо вміст і перетворюємо абзаци на <p>.
    """
    if not value:
        return Markup("")

    if looks_like_html(value):
        return Markup(clean_html(value))

    paragraphs = [p for p in re.split(r"\n\s*\n", value.strip()) if p.strip()]
    return Markup("".join(
        f"<p>{escape(p).replace(chr(10), Markup('<br>'))}</p>" for p in paragraphs
    ))


def register_text_filters(app):
    app.add_template_filter(rich_text, "rich_text")
    app.add_template_filter(html_to_text, "plain_text")
