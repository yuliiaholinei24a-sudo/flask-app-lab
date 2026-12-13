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


SPOILER_MARKUP = re.compile(
    r"\|\|((?:(?!\|\||</?(?:p|li|ul|ol|h[1-6]|blockquote|pre)[\s>]).){1,1000}?)\|\|", re.S,
)
SPOILER_SPAN = re.compile(r'<span class="spoiler">.*?</span>', re.S)


def apply_spoilers(html: str) -> str:
    return SPOILER_MARKUP.sub(r'<span class="spoiler">\1</span>', html or "")


def prepare_post_html(html) -> str:
    return clean_html(apply_spoilers(clean_html(html)))


def html_to_text(html, hide_spoilers=True) -> str:
    if hide_spoilers:
        html = SPOILER_SPAN.sub(" [спойлер] ", clean_html(html))
    spaced = re.sub(r"</(?:p|h[1-6]|li|blockquote|pre)>|<br\s*/?>", lambda m: m.group(0) + " ", clean_html(html))
    text = Markup(spaced).striptags()
    return re.sub(r"\s+", " ", text).strip()


def looks_like_html(value) -> bool:
    return bool(re.search(r"<[a-zA-Z/][^>]*>", value or ""))


def rich_text(value) -> Markup:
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
