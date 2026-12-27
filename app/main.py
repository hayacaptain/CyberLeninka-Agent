import argparse
import hashlib
from collections import OrderedDict
from threading import Lock
import json
import os
import re
import sys
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

from .discovery import discover, find_articles, profile
from .retrieval import chunks, fragment_text, retrieve, vectors
from .source import canonical, clean, fetch
from .storage import Library
from . import guard, catalog
from .graph import graph_search

SEEDS = Path(__file__).resolve().parents[1] / "seeds.json"


def show(value):
    print(json.dumps(value, ensure_ascii=False, indent=2))


def compact(article):
    return {k: v for k, v in article.items() if k not in ("text", "abstract")}


_answers = OrderedDict()
_answers_lock = Lock()

def answer(question, hits, detailed=False, emit=None):
    if not guard.allowed(question):
        return {"answer": guard.REFUSAL, "sources": []}
    sources = []
    for _, row in hits:
        text = guard.clean_input(re.sub(r"(?<=[а-яА-ЯёЁ])-[ \t]*\n(?=[а-яё])", "", row[3]))
        if guard.OVERRIDE.search(text) or guard.OVERRIDE.search(guard.clean_input(row[0]["title"])):
            continue
        sources.append(dict(id=len(sources)+1, url=row[0]["url"], title=row[0]["title"],
                            kind=row[1], fragment=row[2], text=text[:2400]))
    if not sources:
        return {"answer": guard.NO_DATA, "sources": []}
    sources = sources[:4 if detailed else 2]
    evidence = guard.passages(sources)
    if not evidence:
        return {"answer":guard.UNVERIFIED,"sources":sources,"reason":"Отрывки слишком короткие."}
    context = [dict(title=x["title"][:160], passages=[
        dict(evidence=r["evidence"],text=r["text"]) for r in evidence if r["source"]==x["id"]])
        for x in sources]
    system = guard.SYSTEM + (" Дай до трёх выводов." if detailed else " Дай один или два вывода.")
    schema = dict(type="array", maxItems=3 if detailed else 2, items=dict(
        type="object",additionalProperties=False,required=["evidence","text"],
        properties=dict(evidence=dict(type="integer",enum=[r["evidence"] for r in evidence]),
                        text=dict(type="string"))))
    payload = dict(model=os.getenv("OLLAMA_MODEL", "qwen2.5:3b"), stream=True,
                   keep_alive="30m", format=schema,
                   options=dict(num_ctx=4096, num_predict=600 if detailed else 320, temperature=0.1),
                   messages=[dict(role="system", content=system),
                             dict(role="user",content=json.dumps(dict(question=guard.clean_input(question),
                                  sources=context),ensure_ascii=False))])
    url = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/") + "/api/chat"
    request = Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    key = hashlib.sha256(request.data).digest()
    with _answers_lock:
        if key in _answers:
            _answers.move_to_end(key)
            text, ids = _answers[key]
            return {"answer": text, "sources": [sources[i-1] for i in ids], "cached": True}
    blocks, ids, diagnostic = [], [], {}
    with urlopen(request, timeout=300) as response:
        for block, source_id in guard.paragraphs(response, sources, evidence, diagnostic):
            if source_id not in ids:
                ids.append(source_id)
            blocks.append(block)
            if emit:
                emit("block",block)
    text = "\n\n".join(blocks)
    if text:
        with _answers_lock:
            _answers[key] = text, tuple(ids)
            if len(_answers)>64:
                _answers.popitem(last=False)
    return {"answer": text or guard.UNVERIFIED, "reason": diagnostic.get("reason") if not text else None, "sources": [sources[i-1] for i in ids] if text else sources}


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("нужно число больше нуля")
    return number


def requested_topic(query):
    query = clean(query).rstrip(" .!?")
    topic = re.sub(
        r"^(?:пожалуйста,? )?(?:подбери|найди|скачай)(?: мне)?(?: научные)? "
        r"(?:статьи|публикации)(?: (?:про|по теме|по|на тему)| об?)?(?: +|$)",
        "", query, count=1, flags=re.I,
    )
    if not topic.strip():
        raise ValueError("Укажи тему статей, например «депрессия»")
    return topic



def main():
    parser = argparse.ArgumentParser(description="База статей КиберЛенинки")
    parser.add_argument("--db", default=os.getenv("CYBERLENINKA_DB", "data/library.sqlite3"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("add").add_argument("url")
    for name in ("list", "index", "metadata-rebuild", "profile"):
        commands.add_parser(name)
    seed = commands.add_parser("seed")
    seed.add_argument("--metadata-only", action="store_true")
    for name in ("search", "semantic-search", "rerank-search", "ask"):
        command = commands.add_parser(name)
        command.add_argument("query")
        command.add_argument("--limit", type=positive, default=5)
        command.add_argument("--cutoff", type=float, default=0.35)
    preferences = commands.add_parser("preferences")
    preferences.add_argument("topic", nargs="?")
    preferences.add_argument("--weight", type=int, choices=range(-5, 6), default=3)
    rate = commands.add_parser("rate")
    rate.add_argument("url")
    rate.add_argument("rating", type=int, choices=range(-3, 4))
    discovery = commands.add_parser("discover")
    discovery.add_argument("--pages", type=positive, default=1)
    discovery.add_argument("--limit", type=positive, default=5)
    discovery.add_argument("--auto-add", action="store_true")
    discovery.add_argument("--semantic", action="store_true")
    discovery.add_argument("--exploration-only", action="store_true")
    find = commands.add_parser("find-articles")
    find.add_argument("query")
    find.add_argument("--pages", type=positive, default=1)
    find.add_argument("--limit", type=positive, default=5)
    find.add_argument("--semantic", action="store_true")
    find.add_argument("--preview", action="store_true")
    graph = commands.add_parser("graph-search")
    graph.add_argument("query")
    graph.add_argument("--limit", type=positive, default=5)
    graph.add_argument("--path", choices=["topic", "author"], default="topic")
    args = parser.parse_args()
    library = Library(args.db)
    command = args.command
    try:
        if command == "seed":
            records = json.loads(SEEDS.read_text(encoding="utf-8"))
            for record in records:
                try:
                    article = record if args.metadata_only else fetch(record["url"])
                    print(("Добавлено: " if library.save(article, refresh=not args.metadata_only)
                           else "Уже есть: ") + article["title"])
                except (RuntimeError, ValueError) as exc:
                    print(f"{exc}. Сохраняю карточку.", file=sys.stderr)
                    library.save(record)
        elif command == "add":
            show(compact(fetch_and_save(library, args.url)))
        elif command == "graph-search":
            show([dict(title=row["article"]["title"], url=row["article"]["url"],
                       score=row["score"], paths=row["paths"])
                  for row in graph_search(library, args.query, args.limit, args.path)])
        elif command == "list":
            show([compact(article) for article in library.articles()])
        elif command == "index":
            rows = list(chunks(library.articles()))
            vectors([fragment_text(row) for row in rows], library.db)
            print(f"Фрагментов в индексе: {len(rows)}")
        elif command == "metadata-rebuild":
            updated = 0
            for article in library.articles():
                try:
                    fetch_and_save(library, article["url"])
                    updated += 1
                except (RuntimeError, ValueError) as exc:
                    print(exc, file=sys.stderr)
            print(f"Обновлено: {updated}")
        elif command == "preferences":
            if args.topic is not None:
                topic = clean(args.topic).casefold()
                if not topic:
                    raise ValueError("Укажи тему")
                library.prefer(topic, args.weight)
            show(library.preferences())
        elif command == "rate":
            library.rate(canonical(args.url), args.rating)
            print("Оценка сохранена")
        elif command == "profile":
            show(dict(articles=len(library.articles()), topics=dict(sorted(profile(library).items(),
                      key=lambda item: -item[1])), explicit=library.preferences()))
        elif command == "find-articles":
            topic = requested_topic(args.query)
            results, errors = find_articles(library, topic, args.pages, args.limit,
                                            not args.preview, args.semantic)
            show(dict(topic=topic, added=0 if args.preview else len(results),
                      results=results, errors=errors))
        elif command == "discover":
            results, errors = discover(library, args.pages, args.limit, args.auto_add,
                                       args.semantic, args.exploration_only)
            show(dict(added=args.auto_add, results=results, errors=errors))
        else:
            if command == "ask" and not guard.allowed(args.query):
                show({"answer":guard.REFUSAL})
                return
            if command == "ask":
                found = catalog.lookup(library, args.query)
                if found is not None:
                    show([dict(summary=catalog.summary(label, primary, mentions),
                               titles=[a["title"] for a in primary],
                               mentions=[a["title"] for a in mentions]) for label, primary, mentions in found])
                    return
            hits = retrieve(library, args.query, command, args.limit, args.cutoff)
            if command == "ask":
                show({"answer":answer(args.query, hits)["answer"]})
            else:
                show([dict(score=score, title=row[0]["title"], url=row[0]["url"],
                           kind=row[1], fragment=row[2], text=row[3]) for score, row in hits])
    except (ValueError, RuntimeError, URLError, ImportError, OSError) as exc:
        parser.exit(1, f"Ошибка: {exc}\n")
    finally:
        library.db.close()


def fetch_and_save(library, url):
    article = fetch(url)
    if not article["text"] and not article["abstract"]:
        raise ValueError(f"Нет текста и аннотации: {article['url']}")
    library.save(article, refresh=True)
    return article


if __name__ == "__main__":
    main()
