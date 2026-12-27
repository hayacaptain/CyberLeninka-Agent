"""Local browser interface for the CyberLeninka agent."""

import argparse
import hashlib
from collections import OrderedDict
import json
from threading import Lock
from . import guard, background, catalog
ASK_LOCK = Lock()
import random
import os
import secrets
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from .discovery import collect_articles, discover, find_articles, profile
from .main import answer, requested_topic
from .retrieval import retrieve, concepts, metadata_terms
from .source import canonical, clean, fetch
from .storage import Library
from .terminology import resolve, expand_query, normalized_terms, article_aliases

TABS = {"find": "Подбор статей", "ask": "Вопрос к базе", "library": "Библиотека",
        "profile": "Интересы", "recommendations": "Рекомендации"}
TOKEN = secrets.token_urlsafe(32)


def form(action, fields, button):
    return (f'<form method="post" action="/{action}"><input type="hidden" name="token" '
            f'value="{TOKEN}">{fields}<button>{button}</button></form>')


def folded(text):
    return " ".join(text.casefold().replace("ё", "е").replace(".", " ").split())


def matches(value, query, field, aliases):
    if not query:
        return False
    if field == "authors":
        return folded(query) in folded(value)
    required = normalized_terms(query, aliases)
    return bool(required) and required <= normalized_terms(value, aliases)


def library_panel(articles, field, query):
    choices = []
    lists = []
    for key, label in (("authors", "Автор"), ("tags", "Тема")):
        checked = "checked" if field == key else ""
        choices.append(f'<label><input type="radio" name="field" value="{key}" {checked}>'
                       f'<span>{label}</span></label>')
        values = sorted({v for a in articles for v in a.get(key, []) if v}, key=folded)
        options = "".join(f'<option value="{escape(v)}"></option>' for v in values)
        lists.append(f'<datalist id="{key}">{options}</datalist>')
    placeholder = "Введите автора" if field == "authors" else "Введите тему"
    return f"""<form id="filters" action="/library" method="get" {'' if query else 'hidden'}>
        <div class="switches">{''.join(choices)}</div>
        <input type="search" aria-label="Фильтр библиотеки" name="q" value="{escape(query)}"
               list="{field}" placeholder="{placeholder}">
        {''.join(lists)}<button>Применить</button></form>"""


SAVED = '<span class="saved" role="status">✓ Добавлено в библиотеку</span>'


def controls(article, recommendation=False, failure="", saved=False):
    url = escape(canonical(article["url"]))
    title = escape(article["title"])
    fields = (f'<input type="hidden" name="url" value="{url}">'
              f'<input type="hidden" name="title" value="{title}">')
    if recommendation:
        fields += '<input type="hidden" name="origin" value="recommendations">'
    actions = SAVED if saved else form("retry", fields, "Повторить попытку" if failure else "Добавить в библиотеку")
    if failure:
        actions = ('<div class="notice" role="status">Полный текст временно недоступен '
                   f'<details><summary>Подробнее</summary>{escape(failure)}</details></div>'
                   + actions + f'<a href="{url}" target="_blank" rel="noopener">Открыть оригинал ↗</a>')
    if recommendation:
        actions += form("recommend", fields, "Следующая статья →")
    if failure:
        actions += ('<details class="paste"><summary>Добавить текст вручную</summary>' +
                    form("paste", fields + '<label>Скопируй основной текст из открытой статьи.'
                         '<textarea name="text" required minlength="100" maxlength="500000"></textarea></label>',
                         "Сохранить в библиотеку") + '</details>')
    return actions


def cards(articles, rate=False, field="tags", query="", tools=False, recommendation=False, saved=False):
    items = []
    if query and field == "tags":
        articles = list(articles)
        query = expand_query(query, articles)
    for article in articles:
        url = escape(canonical(article["url"]))
        title = escape(article["title"])
        aliases = article_aliases(article) if query else {}
        authors = article.get("authors", [])
        tags = article.get("tags", [])
        def highlighted(value, key):
            if key == field and matches(value, query, field, aliases):
                return f'<mark>{escape(value)}</mark>'
            return escape(value)

        if query:
            if field == "authors":
                if not any(matches(v, query, field, aliases) for v in authors):
                    continue
            else:
                required = concepts(query) or normalized_terms(query)
                if not required or not (required <= metadata_terms(article) or
                                        any(matches(v, query, field, aliases) for v in tags)):
                    continue
                title = highlighted(article["title"],"tags")
        byline = ", ".join(highlighted(v, "authors") for v in authors)
        meta = " · ".join(v for v in (byline, escape(str(article.get("year", ""))),
                                     escape(article.get("discipline", ""))) if v)
        chips = "".join(f'<span class="chip">{highlighted(v, "tags")}</span>' for v in tags)
        rating = controls(article, recommendation, article.get("_failure", ""), saved) if tools else ""
        intro = '<p class="intro">Рекомендовано на основе ваших интересов</p>' if recommendation else ""
        if rate:
            state = (f'<input type="hidden" name="field" value="{field}">'
                     f'<input type="hidden" name="q" value="{escape(query)}">')
            options = "".join(
                f'<option value="{n}" {"selected" if n == article.get("rating") else ""}>{n:+}</option>'
                for n in range(-3, 4)
            )
            rating = form("rate", state + f'<input type="hidden" name="url" value="{url}">'
                          f'<label>Оценка <select name="rating"><option value="" disabled '
                          f'{"selected" if article.get("rating") is None else ""}>Выбери оценку</option>'
                          f'{options}</select></label>', "Сохранить")
            rating += form("delete", state + f'<input type="hidden" name="url" value="{url}">',
                           "Удалить из базы")
        abstract = escape(article.get("abstract", ""))
        details = f'<details><summary>Аннотация</summary><p>{abstract}</p></details>' if abstract else ""
        if recommendation and article.get("_topic"):
            intro = f'<p class="intro">По теме «{escape(article["_topic"])}»</p>'
        tag = '<article class="recommendation">' if recommendation else '<article>'
        items.append(f'{tag}{intro}<h3><a target="_blank" rel="noopener" href="{url}">{title}</a></h3>'
                     f'<p class="meta">{meta}</p><div class="tags">{chips}</div>'
                     f'{details}<div class="card-actions">{rating}</div></article>')
    return "".join(items)


STARS = """<svg class="stars" viewBox="0 0 84 78" aria-hidden="true">
<defs><filter id="dust" x="-25%" y="-25%" width="150%" height="150%">
<feTurbulence baseFrequency=".67" numOctaves="3" seed="12" result="grain"/>
<feDisplacementMap in="SourceGraphic" in2="grain" scale="4" xChannelSelector="R" yChannelSelector="G"/>
</filter></defs>
<g fill="currentColor" filter="url(#dust)">
<path transform="rotate(-16 31 30)" d="M31 2 39 21 60 22 44 36 49 56 31 45 13 56 18 36 2 22 23 21Z"/>
<path d="M68 33 71 42 81 44 73 50 74 60 66 54 57 58 60 48 53 41 63 41Z"/>
<path d="M45 55 48 62 56 63 50 68 51 76 44 72 37 75 39 68 34 62 42 62Z"/>
</g></svg>"""


def topic_panel(library, choose=False, selected=""):
    topics = sorted(profile(library).items(), key=lambda pair: -pair[1])
    if choose:
        label = "Выбрать тему из профиля"
        options = "".join(
            f'<label><input type="radio" name="topic" value="{escape(t)}" required '
            f'{"checked" if t == selected else ""}>{escape(t)}</label>' for t, _ in topics)
        content = form("recommend", '<div class="options">'+options+'</div>', "Показать рекомендацию") if options else '<p>Добавь тему во вкладке «Интересы».</p>'
    else:
        label = f"Темы профиля · {len(topics)}"
        content = "".join(f'<div class="topic-row"><span>{escape(t)}</span><b>{w:+.2f}</b></div>'
                          for t,w in topics) or '<p>Тем пока нет.</p>'
    return (f'<details class="topics {"choose" if choose else "centered"}">'
            f'<summary><span class="orbit">{STARS}</span><span>{label}</span></summary>'
            f'<div class="topic-body">{content}</div></details>')


def render(tab, library, result="", filters=None):
    filters = filters or {}
    heading = f'<h1>{TABS[tab]}</h1>' 
    nav = "".join(f'<a href="/{key}" {"aria-current=page" if tab == key else ""}>{label}</a>'
                  for key, label in TABS.items())
    if tab == "find":
        body = form("find", '<label for="query">Тема или запрос</label>'
                    '<input id="query" name="query" required placeholder="Введите ваш запрос">'
                    '<label>До <input name="limit" type="number" min="1" max="20" value="5" required> статей</label>'
                    '<label><input name="semantic" type="checkbox"> Учитывать смысл запроса</label>'
                    '<label><input name="preview" type="checkbox"> Только предпросмотр</label>', "Подобрать статьи")
    elif tab == "ask":
        body = form("ask", '<label for="question">Вопрос</label>'
                    '<textarea id="question" maxlength="1500" name="query" rows="3" required '
                    'placeholder="Введите ваш запрос"></textarea>'
                    '<label>Режим <select name="mode"><option value="fast">Быстрый</option>'
                    '<option value="detail">Подробный</option></select></label> ', "Спросить")
    elif tab == "library":
        articles = library.articles()
        field = "authors" if filters.get("field") == "authors" else "tags"
        query = clean(filters.get("q", ""))
        heading = (f'<div class="library-title">{heading}<button id="toggle-filter" '
                   f'aria-controls="filters" aria-expanded="{str(bool(query)).lower()}">Фильтр</button></div>')
        body = library_panel(articles, field, query)
        listing = cards(reversed(articles), rate=True, field=field, query=query)
        count = listing.count("<article>")
        status = f"Найдено {count} из {len(articles)}" if query else f"Статей в базе: {len(articles)}"
        reset = '<a href="/library">Сбросить фильтр</a>' if query else ""
        body += f'<div class="stats"><span>{status}</span>{reset}</div>'
        body += listing or ("По этому запросу ничего не найдено." if query else "База пока пуста.")
    elif tab == "recommendations":
        article = library.recommendation()
        if article:
            saved = bool(library.db.execute("SELECT 1 FROM articles WHERE url=?", (article["url"],)).fetchone())
            if filters.get("origin") == "recommendations" and filters.get("url") == article["url"] and result.startswith("<article"):
                body, result = result, ""
            else:
                body = cards([article], tools=True, recommendation=True, saved=saved)
        else:
            body = ""
        selected = (article or {}).get("_topic", "")
        body = (form("recommend", '<input type="hidden" name="mode" value="random">', "Случайная рекомендация")
                + topic_panel(library, True, selected) + body)
    else:
        body = form("prefer", '<label for="topic">Тема</label><input id="topic" name="query" placeholder="Введите вашу тему" required>'
                    '<label>Вес <input name="weight" type="number" min="-5" max="5" value="3" required></label>'
                    '<p class="meta">Положительный вес повышает приоритет темы. Ноль удаляет настройку.</p>',
                    "Сохранить тему")
        body += topic_panel(library)
    if tab == "library":
        body = result + body
        result = ""
    return f"""<!doctype html>
<html lang="ru"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{TABS[tab]} · КиберЛенинка Агент</title><link rel="stylesheet" href="/style.css">
<script src="/theme.js"></script>
<script defer src="/motion.js"></script><script defer src="/busy.js"></script></head>
<body><header><div class="frame"><div class="masthead"><a class="brand" href="/"><span class="logo" aria-hidden="true"></span>КиберЛенинка Агент</a><span class="motto">Через тернии к звёздам</span><button type="button" class="theme-switch" id="theme-switch">Тёмная тема</button></div><nav>{nav}</nav></div></header>
<main class="frame">{heading}{body}{result}</main></body></html>"""


def selection(results, errors, preview=False):
    status = "Найдено" if preview else "Добавлено в библиотеку"
    output = f'<section><h2>{status}: {len(results)}</h2>{cards(results)}'
    if results and not preview:
        output = output.replace("<h2>", '<h2 class="saved">✓ ', 1)
    if errors:
        output += '<details><summary>Пропущенные страницы и ошибки</summary><ul>'
        output += "".join(f'<li>{escape(error)}</li>' for error in errors) + '</ul></details>'
    return output + '</section>'


_recent = OrderedDict()
_recent_lock = Lock()


def response_key(library, query, detailed):
    if not isinstance(library, Library):
        return None
    digest = hashlib.sha256()
    for (record,) in library.db.execute("SELECT record FROM articles ORDER BY rowid"):
        digest.update(record.encode())
        digest.update(b"\0")
    return digest.digest(), query, detailed


def source_links(rows, heading="Статьи по ответу"):
    links = {}
    for row in rows:
        try:
            url = canonical(row["url"])
        except ValueError:
            continue
        links[url] = escape(row["title"])
    if not links:
        return ""
    items = "".join(f'<li><a href="{escape(url)}" target="_blank" rel="noopener noreferrer">{title} ↗</a></li>'
                    for url, title in links.items())
    return f'<div class="answer-links"><h3>{escape(heading)}</h3><ul>{items}</ul></div>'


def perform(action, library, fields, emit=None):
    query = fields.get("query", "")
    semantic = "semantic" in fields
    if action in ("paste", "retry"):
        url = canonical(fields.get("url", ""))
        title = clean(fields.get("title", ""))
        if not title:
            raise ValueError("Нет названия статьи")
        current = library.recommendation() if fields.get("origin") == "recommendations" else None
        rec = bool(current and current["url"] == url)
        if action == "paste":
            text = fields.get("text", "").strip()
            if len(text) < 100:
                raise ValueError("Вставь основной текст статьи")
            article = dict(url=url, title=title, text=text, abstract="", tags=[], authors=[],
                           year="", journal="", discipline="")
        else:
            try:
                article = fetch(url)
                if not article["text"]:
                    raise ValueError("Полный текст не получен")
            except (RuntimeError, ValueError) as exc:
                row = dict(current) if rec else dict(url=url, title=title)
                row["_failure"] = str(exc)
                return cards([row], tools=True, recommendation=rec)
        library.save(article)
        return cards([current if rec else article], tools=True, recommendation=rec, saved=True)
    if action == "recommend":
        url = fields.get("url")
        current = library.recommendation()
        if url and (not current or canonical(url) != current["url"]):
            return '<p role="status">Рекомендация уже сменилась.</p>'
        topic = current.get("_topic", "") if url else fields.get("topic", "")
        known = library.recommended_urls()
        if topic:
            if topic not in profile(library):
                return '<p>Темы больше нет в профиле. Выбери другую тему.</p>'
            resolved = expand_query(topic, library.articles())
            results, errors = collect_articles(library, [resolved], [resolved],
                {resolved: 1}, [resolved], 2, 20, False, False, known, [])
            results = [r for r in results if normalized_terms(resolved) <=
                       normalized_terms(r["title"] + " " + r["abstract"])]
        else:
            results, errors = discover(library, pages=2, limit=20, auto_add=False,
                                       exclude_urls=known, unavailable=[])
        if results:
            picked = results[0] if topic else random.choices(results, weights=[max(.01,r["score"]) for r in results])[0]
            picked["_topic"] = topic
            if current:
                library.finish_recommendation(current["url"])
            library.save_recommendation(picked)
            return ""
        message = '<p role="status">Подходящих новых статей пока не найдено.</p>'
        if errors:
            message += '<ul>' + ''.join(f'<li>{escape(error)}</li>' for error in errors) + '</ul>'
        return message
    if action == "find":
        limit = int(fields.get("limit", "5"))
        if not 1 <= limit <= 20:
            raise ValueError("Укажи лимит от 1 до 20")
        preview = "preview" in fields
        unavailable = []
        topic = expand_query(requested_topic(query), library.articles())
        terms = concepts(topic)
        local = [a for a in library.articles() if terms and terms <= metadata_terms(a)]
        existing = (f'<section><h2>Уже в библиотеке · {len(local)}</h2>{cards(local[:limit])}</section>' if local else "")
        try:
            results, errors = find_articles(library, topic, 1, limit, not preview, semantic,
                                            unavailable=unavailable)
        except (RuntimeError, ValueError, OSError) as exc:
            if not local:
                raise
            return existing + f'<details><summary>Поиск на сайте недоступен</summary>{escape(str(exc))}</details>' 
        output = selection(results, errors[:-1] if unavailable else errors, preview) if results or not unavailable else ""
        if unavailable:
            output += ('<section><h2>Найдено на сайте, но не сохранено</h2>'
                       '<p>Загрузка приостановлена. Остальные статьи можно добавить по одной.</p>'
                       + cards(unavailable[:limit - len(results)], tools=True) + '</section>')
        elif not results and not errors:
            output += '<p>Новых подходящих статей нет. Уже сохранённые статьи исключены из подбора.</p>'
        return existing + output
    if action == "ask":
        if not query.strip():
            raise ValueError("Введи вопрос")
        start = perf_counter()
        if not guard.allowed(query):
            return f'<p role="status">{escape(guard.REFUSAL)}</p>'
        query, uncertain = resolve(query, library.articles() if library is not None else ())
        if not guard.allowed(query):
            return f'<p role="status">{escape(guard.REFUSAL)}</p>'
        if uncertain:
            key, options = next(iter(uncertain.items()))
            return f'<p>Уточни, что означает «{escape(key.upper())}» в этом вопросе. Возможные значения из библиотеки и словаря — {escape(", ".join(options))}. Или напиши свой вариант полностью.</p>'
        found = catalog.lookup(library, query)
        if found is not None:
            output = ['<h2>В библиотеке</h2>']
            for label, primary, mentions in found:
                output.append(f'<p>{escape(catalog.summary(label,primary,mentions))}</p>')
                for group, rows in (("По теме",primary), ("Упоминания",mentions)):
                    if rows:
                        links = "".join(f'<li><a target="_blank" rel="noopener" href="{escape(canonical(a["url"]))}">{escape(a["title"])}</a></li>' for a in rows)
                        output.append(f'<details {"open" if group=="По теме" else ""}><summary>{group}</summary><ul>{links}</ul></details>')
            output.append(f'<details><summary>Время обработки</summary>Поиск в библиотеке · {perf_counter()-start:.2f} с</details>')
            return "".join(output)
        detailed = fields.get("mode") == "detail"
        key = response_key(library, query, detailed)
        with _recent_lock:
            if key is not None and key in _recent:
                _recent.move_to_end(key)
                return _recent[key] + f'<details><summary>Время обработки</summary>Из памяти · {perf_counter()-start:.3f} с</details>'
        if emit:
            emit("stage", "Ищу фрагменты в библиотеке…")
        hits = retrieve(library, query, "ask", 5 if detailed else 3, 0.35,
                        pool_size=12 if detailed else 8, emit=emit)
        search_time = perf_counter() - start
        start = perf_counter()
        candidates_html = source_links([row[0] for _,row in hits], "Найденные статьи")
        if hits and emit:
            emit("links", candidates_html)
            emit("stage", "Готовлю ответ по найденным фрагментам…")
        try:
            data = answer(query, hits, detailed, emit)
        except (RuntimeError, ValueError, OSError) as exc:
            if not hits:
                raise
            return (f'<p>Найдены фрагменты · {len(hits)}. Не удалось получить ответ от Ollama.</p>'
                    f'<details><summary>Подробнее</summary>{escape(str(exc))}</details>' + candidates_html)
        valid = bool(data.get("sources")) and data["answer"] != guard.UNVERIFIED
        if data.get("sources") and not valid:
            data["answer"] = "Не удалось подтвердить вывод по выбранным фрагментам. Ниже можно открыть найденные статьи."
        timing = f'Поиск и реранкинг: {search_time:.1f} с'
        if not valid and data.get("reason"):
            timing += " · " + escape(data["reason"])
            if "пустой список" in data["reason"]:
                data["answer"]="Qwen не сформулировала ответ по этим отрывкам. Найденные статьи доступны ниже."
        if data.get("cached"):
            timing += " · Ответ из памяти"
        elif hits:
            timing += f' · Ollama: {perf_counter() - start:.1f} с'
        html = f'<h2>Ответ</h2><p class="answer">{escape(data["answer"])}</p>'
        if valid:
            html += source_links(data["sources"])
            if key is not None:
                with _recent_lock:
                    _recent[key] = html
                    if len(_recent)>64:
                        _recent.popitem(last=False)
        elif data.get('sources'):
            html += candidates_html
        return html + f'<details><summary>Время обработки</summary><p>{timing}</p></details>'
    if action == "delete":
        library.delete(canonical(fields.get("url", "")))
        return '<p role="status">Статья удалена из базы.</p>'
    if action == "rate":
        rating = int(fields.get("rating", ""))
        if not -3 <= rating <= 3:
            raise ValueError("Укажи оценку от −3 до +3")
        library.rate(canonical(fields.get("url", "")), rating)
        return '<p role="status">Оценка сохранена.</p>'
    if action == "prefer":
        topic = clean(query).casefold()
        weight = int(fields.get("weight", ""))
        if not topic or not -5 <= weight <= 5:
            raise ValueError("Укажи тему и вес от −5 до +5")
        library.prefer(topic, weight)
        return '<p role="status">Настройка сохранена.</p>'
    missing = []
    results, errors = discover(library, 1, 5, True, semantic, unavailable=missing)
    return selection(results, errors) + cards(missing[:5-len(results)], tools=True)


class Handler(BaseHTTPRequestHandler):
    def send_content(self, content, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob:; frame-ancestors 'none'; form-action 'self'")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def allowed_host(self):
        if self.headers.get("Host") not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
            self.send_error(403)
            return False
        return True

    def do_GET(self):
        if not self.allowed_host():
            return
        path = urlsplit(self.path).path
        if path in {"/sky.jpg", "/nebula.jpg", "/book.png", "/opening.jpg"}:
            data = Path(__file__).with_name(path[1:]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png" if path.endswith(".png") else "image/jpeg")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "public, max-age=86400")
            self.end_headers()
            self.wfile.write(data)
            return
        if path == "/style.css":
            self.send_content(Path(__file__).with_name("web.css").read_text(encoding="utf-8"), "text/css")
            return
        if path in ("/pages.json", "/motion.js"):
            self.send_content(Path(__file__).with_name(path[1:]).read_text(),
                              "application/json" if path.endswith("json") else "text/javascript")
            return
        if path == "/theme.js":
            self.send_content(Path(__file__).with_name("theme.js").read_text(encoding="utf-8"), "text/javascript")
            return
        if path == "/busy.js":
            self.send_content("""document.addEventListener('submit', (event) => {
                if (event.target.getAttribute('action') === '/delete'
                    && !window.confirm('Удалить статью из базы?')) {
                    event.preventDefault();
                    return;
                }
                if (event.target.id === 'filters' || event.defaultPrevented) return;
                const button = event.submitter;
                if (button) { button.textContent = 'Выполняется…'; button.disabled = true; }
            });""", "text/javascript")
            return
        tab = path.strip("/") or "find"
        if tab == "graph":
            tab = "library"
        if tab not in TABS:
            self.send_error(404)
            return
        library = Library(self.server.database)
        try:
            filters = {k: v[-1] for k, v in parse_qs(urlsplit(self.path).query).items()}
            self.send_content(render(tab, library, filters=filters), "text/html")
        finally:
            library.db.close()

    def do_POST(self):
        if not self.allowed_host():
            return
        action = self.path.strip("/")
        target = {"retry": "find", "paste": "find", "find": "find", "ask": "ask", "rate": "library", "delete": "library",
                  "prefer": "profile", "discover": "profile", "recommend": "recommendations"}.get(action)
        if not target:
            self.send_error(404)
            return
        size = self.headers.get("Content-Length", "")
        if not size.isdecimal() or not 0 < int(size) <= (6000000 if action == "paste" else 16384):
            self.send_error(400)
            return
        fields = {k: v[-1] for k, v in parse_qs(
            self.rfile.read(int(size)).decode("utf-8", errors="replace"), max_num_fields=32
        ).items()}
        if not secrets.compare_digest(fields.get("token", "").encode(), TOKEN.encode()):
            self.send_error(403)
            return
        if action == "ask" and self.headers.get("Accept") == "application/x-ndjson":
            self.send_response(200)
            self.send_header("Content-Type","application/x-ndjson; charset=utf-8")
            self.send_header("Cache-Control","no-store")
            self.end_headers()
            def emit(kind, value):
                self.wfile.write((json.dumps([kind,value],ensure_ascii=False)+"\n").encode())
            if not ASK_LOCK.acquire(blocking=False):
                emit("error","Предыдущий вопрос ещё обрабатывается.")
                return
            try:
                library = Library(self.server.database)
                try:
                    emit("html",perform(action,library,fields,emit))
                finally:
                    library.db.close()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except (ValueError,RuntimeError,ImportError,OSError) as exc:
                emit("error",str(exc))
            finally:
                ASK_LOCK.release()
            return
        if action in ("retry", "paste") and fields.get("origin") == "recommendations":
            target = "recommendations"
        library = Library(self.server.database)
        try:
            try:
                result = perform(action, library, fields)
                if action in ("paste","retry","find","discover") and library.db.total_changes:
                    background.pending.set()
            except (ValueError, RuntimeError, ImportError, OSError) as exc:
                result = f'<p class="error" role="alert">{escape(str(exc))}</p>'
            if action == "recommend" and not result:
                self.send_response(303)
                self.send_header("Location", "/recommendations")
                self.end_headers()
                return
            self.send_content(render(target, library, result, fields), "text/html")
        finally:
            library.db.close()


def main():
    parser = argparse.ArgumentParser(description="Локальная оболочка КиберЛенинка Агент")
    parser.add_argument("--db", default=os.getenv("CYBERLENINKA_DB", "data/library.sqlite3"))
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1", "0.0.0.0"])
    args = parser.parse_args()
    with ThreadingHTTPServer((args.host, args.port), Handler) as server:
        server.database = args.db
        if os.getenv("AGENT_WARMUP") == "1":
            background.start(args.db)
        print(f"Открой http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
