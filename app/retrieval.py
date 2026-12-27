import hashlib
import json
import os
import re
from functools import lru_cache
from .terminology import normalized_terms, expand_query

EMBEDDING = os.getenv("EMBEDDING_MODEL", "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2")
RERANKER = os.getenv("RERANK_MODEL", "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1")


def words(text):
    return normalized_terms(text)


def chunks(articles):
    for article in articles:
        for kind, text in ((article.get("abstract_kind", "аннотация"), article["abstract"]), ("полный текст", article["text"])):
            tokens = text.split()
            for start in range(0, len(tokens), 85):
                body = " ".join(tokens[start:start + 110])
                yield article, kind, start // 85 + 1, body
                if start + 110 >= len(tokens):
                    break


@lru_cache(maxsize=1)
def encoder():
    from sentence_transformers import SentenceTransformer
    return SentenceTransformer(EMBEDDING)


@lru_cache(maxsize=1)
def reranker():
    from sentence_transformers import CrossEncoder
    return CrossEncoder(RERANKER)


from collections import OrderedDict
from threading import RLock
_cache = OrderedDict()
_cache_lock = RLock()


def remember(key, vector):
    with _cache_lock:
        _cache[key] = vector
        if len(_cache) > 4000:
            _cache.popitem(last=False)


_embedding_lock = RLock()

def vectors(texts, db=None):
    with _embedding_lock:
        return _vectors(texts, db)

def _vectors(texts, db=None):
    keys = [hashlib.sha256((EMBEDDING + "\0" + t).encode()).hexdigest() for t in texts]
    known = {}
    if db is not None:
        for key in set(keys):
            with _cache_lock:
                if key in _cache:
                    known[key] = _cache[key]
                    _cache.move_to_end(key)
                    continue
            row = db.execute("SELECT value FROM vectors WHERE key=?", (key,)).fetchone()
            if row:
                known[key] = json.loads(row[0])
                remember(key, known[key])
    missing = {key: value for key, value in zip(keys, texts) if key not in known}
    if missing:
        values = encoder().encode(list(missing.values()), normalize_embeddings=True).tolist()
        known.update(zip(missing, values))
        if db is not None:
            for key in missing:
                remember(key, known[key])
            with db:
                db.executemany("INSERT OR REPLACE INTO vectors VALUES (?, ?)",
                               ((k, json.dumps(known[k])) for k in missing))
    return [known[k] for k in keys]


def dot(left, right):
    return sum(a * b for a, b in zip(left, right))


def fragment_text(row):
    return f"{row[0]['title']}\n{row[3]}"


# Title and tag matches must survive a low embedding score.
from .terminology import tokens, stem, STOP
from .guard import OVERRIDE, clean_input

_FILLER = set("причина причины причинах причину причинами расскажи расскажите опиши опишите объясни объясните можешь можно пожалуйста что как где почему зачем есть ли говорится сказано пишут написано говорят говорится какие какая каких какой кто чем статье статьях статьям статей статью статьи исследовании исследованиях исследования авторы автора авторов публикациях публикации данным данных данным информации информация базе библиотеке работе работах подробнее кратко известно говорится дай покажи найти называется подробно были было это рассказывается".split())

def concepts(query):
    return words(" ".join(w for w in tokens(query) if w not in _FILLER and w not in STOP))

def metadata_terms(article):
    return words(" ".join([article["title"], *article.get("tags", [])]))

@lru_cache(maxsize=6000)
def _body_tokens(text):
    return frozenset(tokens(text))

def lexical(rows, query, limit):
    wanted = concepts(query)
    if not wanted:
        return []
    meta = {}
    ranked = []
    ordinary = {w for w in wanted if len(w)>=3 and not w.startswith(("concept","local:"))}
    prefixes = tuple(w[:3] for w in ordinary)
    for row in rows:
        a,kind,number,text = row
        key = a["url"]
        if key not in meta:
            meta[key] = (wanted & metadata_terms(a), wanted & words(a["title"]))
        matched, title = meta[key]
        body = {stem(w) for w in _body_tokens(text) if w.startswith(prefixes)} & ordinary
        coverage = len(body | matched) / len(wanted)
        if coverage < .5 or not (body or matched):
            continue
        if not body and number > 2:
            continue
        score = 4*coverage + 2*len(body)/len(wanted) + len(title)/len(wanted) + .5*len(matched)/len(wanted)
        score += .3 if kind=="аннотация" else .1/number
        ranked.append((score,row))
    ranked.sort(key=lambda hit:-hit[0])
    return ranked[:max(20,limit*4)]

def distinct(ranked,limit):
    selected,seen=[],set()
    for score,row in ranked:
        text=clean_input(row[3])
        if text.casefold() in seen or OVERRIDE.search(text) or OVERRIDE.search(clean_input(row[0]["title"])):
            continue
        seen.add(text.casefold())
        selected.append((score,row))
        if len(selected)>=limit:
            break
    return selected

def retrieve(library, query, mode, limit, cutoff, pool_size=25, emit=None):
    articles = library.articles()
    query = expand_query(query, articles)
    rows = list(chunks(articles))
    if not rows:
        return []
    if mode == "search":
        query_words = words(query)
        scored = [(len(query_words & words(fragment_text(row))) / max(1, len(query_words)), row) for row in rows]
        return sorted((item for item in scored if item[0] > 0), key=lambda x: x[0], reverse=True)[:limit]
    exact = lexical(rows,query,limit) if mode=="ask" else []
    # Detailed mode can skip both models when all subject terms occur
    # together in the passage itself. Keep semantic ranking for weak hits.
    if exact and pool_size>10:
        wanted = concepts(query)
        strong = [(score,row) for score,row in exact
                  if wanted and wanted <= words(row[3])]
        if strong:
            direct = distinct(strong + exact,limit)
            if direct:
                return direct
    if exact and pool_size<=10 and exact[0][0]>=4.8:
        direct = distinct(exact,limit)
        if direct:
            if emit:
                emit("stage","Нашла совпадения в библиотеке…")
            return direct
    query_vector = vectors([query])[0]
    scored = zip((dot(query_vector, v) for v in vectors([fragment_text(r) for r in rows], library.db)), rows)
    ranked = sorted((item for item in scored if item[0] >= cutoff), key=lambda x: x[0], reverse=True)
    if exact:
        # Keep lexical candidates even if no vector passed the cutoff.
        identities = {(r[0]["url"],r[1],r[2]) for _,r in exact[:limit]}
        ranked = exact[:limit]+[(s,r) for s,r in ranked if (r[0]["url"],r[1],r[2]) not in identities]
    if mode != "semantic-search" and ranked:
        if emit:
            emit("stage", "Проверяю релевантность источников…")
        pool = ranked[:max(pool_size, limit)]
        scores = reranker().predict([(query, fragment_text(row)) for _, row in pool])
        ranked = sorted(zip(map(float, scores), (row for _, row in pool)), key=lambda x: x[0], reverse=True)
    if mode == "ask":
        return distinct(ranked,limit)
    return ranked[:limit]
