import json
import os
from contextlib import contextmanager
import re
import subprocess
from urllib.parse import urljoin, urlsplit

from lxml import html

BASE = "https://cyberleninka.ru"


def clean(text):
    return " ".join(text.replace("\ufeff", "").split())


def canonical(url):
    parsed = urlsplit(urljoin(BASE, url))
    match = re.fullmatch(r"/article/n/([a-z0-9-]+)(?:/pdf|\.pdf)?/?", parsed.path)
    if parsed.netloc not in {"cyberleninka.ru", "www.cyberleninka.ru"} or not match:
        raise ValueError("Нужна ссылка на статью КиберЛенинки")
    return f"{BASE}/article/n/{match[1]}"


class AccessDenied(RuntimeError):
    pass


def request(path, payload=None):
    args = ["curl", "--silent", "--show-error", "--fail", "--max-time", "25",
            "--retry", "1", "--retry-max-time", "30", BASE + path]
    if payload is not None:
        args.extend(["-H", "Content-Type: application/json", "--data", json.dumps(payload, ensure_ascii=False, separators=(",", ":"))])
    result = subprocess.run(args, capture_output=True)
    if result.returncode:
        if result.returncode == 22 and b"403" in result.stderr:
            raise AccessDenied(f"КиберЛенинка отказала в доступе (HTTP 403) — {path}")
        raise RuntimeError(f"КиберЛенинка {path}: {result.stderr.decode(errors='replace').strip()}")
    return result.stdout


def parse_article(data, url):
    tree = html.fromstring(data, parser=html.HTMLParser(encoding="utf-8"))

    def meta(key):
        return [clean(v) for v in tree.xpath("//meta[@name=$key]/@content", key=key) if v.strip()]

    def field(name):
        return [clean(node.text_content()) for node in tree.xpath("//*[@itemprop=$name]", name=name)]

    title = meta("citation_title")
    if not title:
        raise ValueError(f"Страница без метаданных статьи: {url}")
    paragraphs = []
    for body in tree.xpath("//*[@itemprop='articleBody']"):
        for node in body.xpath(".//script|.//style|.//noscript"):
            node.drop_tree()
        nodes = body.xpath(".//p|.//h2|.//h3|.//h4|.//li[not(ancestor::li)]")
        paragraphs.extend(clean(node.text_content()) for node in (nodes or [body]))
    keywords = [v for v in re.split(r"[,;/]", ", ".join(meta("citation_keywords"))) if v.strip()]
    russian = [v for v in keywords if re.search("[а-яё]", v, re.I)]
    tags = list(dict.fromkeys(clean(v).casefold() for v in (russian or keywords)))
    return dict(url=canonical(url), title=title[0], authors=meta("citation_author"),
                year=next(iter(meta("citation_publication_date")), ""),
                journal=next(iter(meta("citation_journal_title")), ""),
                discipline=next(iter(field("articleSection")), ""),
                abstract=next((v for v in field("description") if v), ""),
                tags=tags, text="\n\n".join(p for p in paragraphs if p))


def _read_page(page, url):
    url = canonical(url)
    response = page.goto(url, wait_until="domcontentloaded", timeout=25000)
    if response is None or response.status in (401, 403, 429):
        code = f"HTTP {response.status}" if response else "нет ответа"
        raise AccessDenied(f"Firefox — доступ ограничен ({code})")
    if not response.ok:
        raise RuntimeError(f"Firefox — HTTP {response.status} — {url}")
    if page.url.rstrip("/") != url:
        raise AccessDenied("Сайт перенаправил Firefox на другую страницу")
    page.wait_for_function(
        """() => document.querySelector('meta[name=citation_title]') &&
           !!document.querySelector('[itemprop=articleBody]')?.innerText.trim()""",
        timeout=10000)
    return parse_article(page.content().encode("utf-8"), url)


@contextmanager
def article_reader():
    if os.getenv("CYBERLENINKA_READER", "curl") != "firefox":
        yield _curl_fetch
        return
    try:
        from playwright.sync_api import sync_playwright, Error, TimeoutError
    except ImportError as exc:
        raise RuntimeError("Для Firefox установи Playwright и пересобери контейнер app") from exc
    try:
        with sync_playwright() as driver:
            browser = driver.firefox.launch(headless=True)
            try:
                page = browser.new_page(accept_downloads=False)
                def read(url):
                    try:
                        return _read_page(page, url)
                    except TimeoutError as exc:
                        raise AccessDenied("Firefox не дождался загрузки текста статьи") from exc
                    except Error as exc:
                        raise AccessDenied(f"Ошибка Firefox — {str(exc).splitlines()[0]}") from exc
                yield read
            finally:
                browser.close()
    except Error as exc:
        raise RuntimeError(f"Ошибка запуска или закрытия Firefox — {str(exc).splitlines()[0]}") from exc


def fetch(url):
    with article_reader() as read:
        return read(url)


def _curl_fetch(url):
    url = canonical(url)
    return parse_article(request(urlsplit(url).path), url)


def candidates(query, pages):
    for page in range(pages):
        data = json.loads(request("/api/search", dict(mode="articles", q=query, size=10, **{"from": page * 10})))
        rows = data.get("articles", [])
        for row in rows:
            try:
                url = canonical(row.get("link", ""))
            except ValueError:
                continue
            yield dict(url=url, title=clean(html.fragment_fromstring(row["name"], create_parent=True).text_content()),
                       abstract=clean(html.fragment_fromstring(row.get("annotation") or "", create_parent=True).text_content()))
        if len(rows) < 10:
            break
