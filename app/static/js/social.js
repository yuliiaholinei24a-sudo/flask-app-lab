/* Асинхронна взаємодія з REST API (/api/v1): лайки, підписки, коментарі.
 * Увесь текст від користувачів вставляється через textContent — HTML ніколи
 * не інтерпретується (захист від XSS на клієнті).
 */
(function () {
    "use strict";

    const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";

    async function api(method, url, body) {
        const options = {
            method,
            credentials: "same-origin",
            headers: { "Accept": "application/json", "X-CSRFToken": csrfToken },
        };
        if (body !== undefined) {
            options.headers["Content-Type"] = "application/json";
            options.body = JSON.stringify(body);
        }

        const response = await fetch(url, options);
        if (response.status === 204) return null;

        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
            const message = data?.error?.message || "Щось пішло не так. Спробуйте ще раз.";
            throw new Error(message);
        }
        return data;
    }

    /* ---------- лайки ---------- */

    document.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-like-url]");
        if (!button || button.disabled) return;

        const liked = button.getAttribute("aria-pressed") === "true";
        button.disabled = true;
        try {
            const data = await api(liked ? "DELETE" : "POST", button.dataset.likeUrl);
            button.setAttribute("aria-pressed", String(data.liked));
            button.setAttribute("aria-label", data.liked ? "Прибрати вподобання" : "Вподобати");
            button.classList.toggle("is-liked", data.liked);
            button.querySelector("[data-like-count]").textContent = data.likes_count;
            if (data.liked) {
                button.classList.remove("pop");
                void button.offsetWidth;  // перезапуск анімації
                button.classList.add("pop");
            }
        } catch (error) {
            alert(error.message);
        } finally {
            button.disabled = false;
        }
    });

    /* ---------- підписки ---------- */

    document.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-follow-url]");
        if (!button || button.disabled) return;

        const following = button.getAttribute("aria-pressed") === "true";
        button.disabled = true;
        try {
            const data = await api(following ? "DELETE" : "POST", button.dataset.followUrl);
            document.querySelectorAll(`[data-follow-url="${button.dataset.followUrl}"]`).forEach((btn) => {
                btn.setAttribute("aria-pressed", String(data.following));
                btn.classList.toggle("is-following", data.following);
                btn.querySelector("[data-follow-label]").textContent =
                    data.following ? "Ви підписані" : "Підписатися";
            });
            document.querySelectorAll(`[data-followers-count="${data.username}"]`).forEach((el) => {
                el.textContent = data.followers_count;
            });
        } catch (error) {
            alert(error.message);
        } finally {
            button.disabled = false;
        }
    });

    /* ---------- книжкові полиці ---------- */

    document.addEventListener("click", async (event) => {
        const widget = event.target.closest("[data-shelf-url]");
        const button = event.target.closest("[data-shelf-status], [data-shelf-remove]");
        if (!widget || !button || button.disabled) return;

        const removing = button.hasAttribute("data-shelf-remove") || button.getAttribute("aria-pressed") === "true";
        const buttons = widget.querySelectorAll("button");
        buttons.forEach((b) => { b.disabled = true; });
        try {
            const data = removing
                ? await api("DELETE", widget.dataset.shelfUrl)
                : await api("PUT", widget.dataset.shelfUrl, { status: button.dataset.shelfStatus });

            widget.querySelectorAll("[data-shelf-status]").forEach((b) => {
                const active = b.dataset.shelfStatus === data.status;
                b.classList.toggle("is-active", active);
                b.setAttribute("aria-pressed", String(active));
            });
            widget.querySelector("[data-shelf-remove]").hidden = !data.status;
            Object.entries(data.counts).forEach(([status, count]) => {
                const el = widget.querySelector(`[data-shelf-count="${status}"]`);
                if (el) el.textContent = count;
            });
        } catch (error) {
            alert(error.message);
        } finally {
            buttons.forEach((b) => { b.disabled = false; });
        }
    });

    /* ---------- спойлери ---------- */

    document.querySelectorAll(".rich-text .spoiler").forEach((spoiler) => {
        spoiler.setAttribute("role", "button");
        spoiler.setAttribute("tabindex", "0");
        spoiler.setAttribute("aria-label", "Спойлер — натисніть, щоб показати");
        const reveal = () => {
            spoiler.classList.add("is-revealed");
            spoiler.removeAttribute("role");
            spoiler.removeAttribute("aria-label");
            spoiler.removeAttribute("tabindex");
        };
        spoiler.addEventListener("click", reveal, { once: true });
        spoiler.addEventListener("keydown", (e) => {
            if (e.key === "Enter" || e.key === " ") { e.preventDefault(); reveal(); }
        });
    });

    /* ---------- коментарі ---------- */

    const section = document.getElementById("comments");
    if (!section) return;

    const listUrl = section.dataset.commentsUrl;
    const commentBase = section.dataset.commentBase;
    const isAuthenticated = section.dataset.authenticated === "true";
    const list = section.querySelector("[data-comments-list]");
    const template = document.getElementById("comment-template");
    const timeFormat = new Intl.DateTimeFormat("uk-UA", {
        day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
    });

    function setCount(count) {
        document.querySelectorAll("[data-comments-count]").forEach((el) => { el.textContent = count; });
    }

    function avatarNode(author) {
        if (author?.avatar_url) {
            const img = document.createElement("img");
            img.src = author.avatar_url;
            img.alt = "";
            img.className = "avatar avatar-sm";
            return img;
        }
        const span = document.createElement("span");
        span.className = "avatar avatar-sm avatar-initials";
        span.textContent = author ? author.initials : "…";
        return span;
    }

    function renderComment(comment, isReply) {
        const node = template.content.firstElementChild.cloneNode(true);
        node.dataset.id = comment.id;
        node.dataset.rootId = isReply ? comment.parent_id : comment.id;
        if (isReply) node.classList.add("comment-reply");

        const avatarLink = node.querySelector("[data-author-link]");
        const nameLink = node.querySelector("[data-author-name]");
        const text = node.querySelector("[data-text]");

        if (comment.is_deleted) {
            node.classList.add("comment-deleted");
            avatarLink.replaceWith(avatarNode(null));
            nameLink.replaceWith(document.createTextNode(""));
            text.textContent = "Коментар видалено";
        } else {
            avatarLink.href = comment.author.profile_url;
            avatarLink.appendChild(avatarNode(comment.author));
            nameLink.href = comment.author.profile_url;
            nameLink.textContent = comment.author.display_name;
            text.textContent = comment.content;
        }

        const time = node.querySelector("[data-time]");
        time.dateTime = comment.created_at;
        time.textContent = timeFormat.format(new Date(comment.created_at));
        node.querySelector("[data-edited]").hidden = !comment.edited;

        const actions = node.querySelector("[data-actions]");
        actions.querySelector('[data-action="reply"]').hidden = !isAuthenticated || comment.is_deleted;
        actions.querySelector('[data-action="edit"]').hidden = !comment.can_edit;
        actions.querySelector('[data-action="delete"]').hidden = !comment.can_delete;
        if (comment.is_deleted || !isAuthenticated) actions.hidden = !comment.can_delete;

        node._comment = comment;

        const replies = node.querySelector("[data-replies]");
        (comment.replies || []).forEach((reply) => replies.appendChild(renderComment(reply, true)));
        return node;
    }

    async function loadComments() {
        try {
            const data = await api("GET", listUrl);
            list.replaceChildren();
            if (!data.comments.length) {
                const empty = document.createElement("p");
                empty.className = "text-muted mb-0";
                empty.textContent = "Ще ніхто не коментував. Будьте першими!";
                list.appendChild(empty);
            }
            data.comments.forEach((comment) => list.appendChild(renderComment(comment, false)));
            setCount(data.count);
        } catch (error) {
            list.replaceChildren();
            const message = document.createElement("p");
            message.className = "text-danger";
            message.textContent = error.message;
            list.appendChild(message);
        }
    }

    function showError(container, message) {
        const box = container.querySelector("[data-error]");
        box.textContent = message;
        box.hidden = !message;
    }

    /** Невелика форма (відповідь або редагування) усередині коментаря. */
    function inlineForm({ initial = "", placeholder = "", submitLabel, onSubmit }) {
        const form = document.createElement("form");
        form.className = "comment-inline-form";
        form.noValidate = true;

        const textarea = document.createElement("textarea");
        textarea.className = "form-control";
        textarea.rows = 2;
        textarea.maxLength = 2000;
        textarea.placeholder = placeholder;
        textarea.value = initial;
        textarea.setAttribute("aria-label", placeholder || "Текст коментаря");

        const error = document.createElement("div");
        error.className = "comment-error text-danger small mt-1";
        error.dataset.error = "";
        error.hidden = true;

        const buttons = document.createElement("div");
        buttons.className = "d-flex justify-content-end gap-2 mt-2";
        const cancel = document.createElement("button");
        cancel.type = "button";
        cancel.className = "btn btn-outline-secondary btn-sm-cozy";
        cancel.textContent = "Скасувати";
        cancel.addEventListener("click", () => form.remove());
        const submit = document.createElement("button");
        submit.type = "submit";
        submit.className = "btn book-btn btn-sm-cozy";
        submit.textContent = submitLabel;
        buttons.append(cancel, submit);

        form.append(textarea, error, buttons);
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            submit.disabled = true;
            try {
                await onSubmit(textarea.value);
                await loadComments();
            } catch (err) {
                showError(form, err.message);
            } finally {
                submit.disabled = false;
            }
        });

        setTimeout(() => {
            textarea.focus();
            textarea.setSelectionRange(textarea.value.length, textarea.value.length);
        }, 0);
        return form;
    }

    list.addEventListener("click", async (event) => {
        const button = event.target.closest("[data-action]");
        if (!button) return;

        const node = button.closest("[data-comment]");
        const comment = node._comment;
        const slot = node.querySelector(":scope > .comment-main > [data-slot]");

        if (button.dataset.action === "reply") {
            slot.replaceChildren(inlineForm({
                initial: node.classList.contains("comment-reply") ? `@${comment.author.username} ` : "",
                placeholder: `Відповідь для ${comment.author.display_name}`,
                submitLabel: "Відповісти",
                onSubmit: (content) => api("POST", listUrl, { content, parent_id: comment.id }),
            }));
        }

        if (button.dataset.action === "edit") {
            slot.replaceChildren(inlineForm({
                initial: comment.content,
                submitLabel: "Зберегти",
                onSubmit: (content) => api("PATCH", commentBase + comment.id, { content }),
            }));
        }

        if (button.dataset.action === "delete") {
            if (!confirm("Видалити коментар?")) return;
            try {
                await api("DELETE", commentBase + comment.id);
                await loadComments();
            } catch (error) {
                alert(error.message);
            }
        }
    });

    const mainForm = section.querySelector("[data-comment-form]");
    if (mainForm) {
        mainForm.addEventListener("submit", async (event) => {
            event.preventDefault();
            const textarea = mainForm.querySelector("textarea");
            const submit = mainForm.querySelector('[type="submit"]');
            showError(mainForm, "");
            submit.disabled = true;
            try {
                await api("POST", listUrl, { content: textarea.value });
                textarea.value = "";
                await loadComments();
            } catch (error) {
                showError(mainForm, error.message);
            } finally {
                submit.disabled = false;
            }
        });
    }

    loadComments();
})();
