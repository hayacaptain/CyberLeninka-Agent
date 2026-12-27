import re
from collections import Counter

from .retrieval import dot, vectors, words
from .source import candidates, article_reader, AccessDenied

DEFAULT_TOPICS = ("социальная психология", "социальное неравенство", "цифровая грамотность")


def profile(library):
    learned = Counter()
    for article in library.articles():
        weight = article["rating"]
        if weight is None:
            weight = 0 if article["auto"] else 1
        if article["tags"] and weight:
            for tag in article["tags"]:
                learned[tag] += weight / len(article["tags"])
    scale = max(1, max(map(abs, learned.values()), default=0))
    return {topic: learned[topic] / scale
            for topic in learned} | {
                topic: learned[topic] / scale + weight
                for topic, weight in library.preferences().items()
            }


from .terminology import normalized_terms as topic_terms, expand_query, article_aliases


def verify_articles(articles, topics, weights, primary_topics, semantic):
    similarities = {}
    if semantic and articles:
        descriptions = [" ".join([article["abstract"], *article["tags"]])
                        for article, _ in articles]
        embedded = vectors(topics + descriptions)
        for (article, _), description_vector in zip(articles, embedded[len(topics):]):
            similarities[article["url"]] = {
                topic: dot(topic_vector, description_vector)
                for topic, topic_vector in zip(topics, embedded[:len(topics)])
            }

    ranked = []
    for article, hits in articles:
        aliases = article_aliases(article)
        title = topic_terms(article["title"], aliases)
        description = topic_terms(" ".join([article["abstract"], *article["tags"]]), aliases)
        reasons = {}
        for topic in topics:
            terms = topic_terms(topic, aliases)
            if not terms:
                continue
            required_concepts = {term for term in terms if term.startswith(("concept", "local:"))}
            if not required_concepts <= (title | description):
                continue
            authors = topic_terms(" ".join(article.get("authors", [])), aliases)
            covered = terms <= (title | description | authors)
            similarity = similarities.get(article["url"], {}).get(topic, 0)
            evidence = max(float(covered), similarity if similarity >= 0.50 else 0)
            if evidence:
                reasons[topic] = weights.get(topic, 0.25) * evidence

        if not any(reasons.get(topic, 0) > 0 for topic in primary_topics):
            continue
        score = sum(reasons.values())
        if score > 0:
            ranked.append((score, article, hits, reasons))
    return sorted(ranked, key=lambda item: item[0], reverse=True)


def find_articles(library, topic, pages, limit, auto_add, semantic=False, unavailable=None):
    search_topic = topic = expand_query(topic, library.articles())
    return collect_articles(library, [search_topic], [topic], {topic: 1}, [topic],
                            pages, limit, auto_add, semantic, unavailable=unavailable)


def discover(library, pages, limit, auto_add, semantic=False, exploration_only=False, exclude_urls=(), unavailable=None):
    weights = profile(library)
    positive = sorted((t for t in weights if weights[t] > 0), key=lambda t: -weights[t])
    interests = positive or list(DEFAULT_TOPICS)
    exploration = next((topic for topic in DEFAULT_TOPICS if topic not in interests[:3]), None)
    queries = list(dict.fromkeys(interests[:3] + ([exploration] if exploration else [])))
    if exploration_only:
        queries = [exploration or DEFAULT_TOPICS[-1]]
    explicit = library.preferences()
    primary_topics = [topic for topic in explicit if weights.get(topic, 0) > 0]
    if exploration_only or not primary_topics:
        primary_topics = queries
    topics = list(dict.fromkeys(interests[:8] + list(explicit) + queries + primary_topics))
    return collect_articles(library, queries, topics, weights, primary_topics,
                            pages, limit, auto_add, semantic, exclude_urls, unavailable)


def collect_articles(library, queries, topics, weights, primary_topics, pages, limit,
                     auto_add, semantic, exclude_urls=(), unavailable=None):
    known = {article["url"] for article in library.articles()}
    known.update(exclude_urls)
    rows = {}
    errors = []
    successful = 0
    for query in queries:
        try:
            for position, article in enumerate(candidates(query, pages)):
                if article["url"] not in known:
                    candidate = rows.setdefault(article["url"], dict(article, hits={}))
                    candidate["hits"][query] = 1 / (position + 1)
            successful += 1
        except (RuntimeError, ValueError) as exc:
            errors.append(str(exc))
    if not successful and errors and not rows:
        raise RuntimeError("\n".join(errors))

    ranked = []
    for row in rows.values():
        article_words = topic_terms(row["title"] + " " + row["abstract"])
        matched = {}
        for topic in topics:
            topic_words = topic_terms(topic)
            lexical = len(topic_words & article_words) / max(1, len(topic_words))
            query_rank = max(row["hits"].values()) if len(topics) == 1 else row["hits"].get(topic, 0)
            evidence = max(lexical, 0.35 * query_rank)
            if evidence:
                matched[topic] = weights.get(topic, 0.25) * evidence
        ranked.append(dict(row, score=sum(matched.values()), reasons=matched))
    ranked.sort(key=lambda row: row["score"], reverse=True)

    if unavailable is not None and not auto_add:
        if semantic and ranked:
            embedded = vectors([topics[0]] + [r["title"] + " " + r["abstract"] for r in ranked])
            similarities = {r["url"]: dot(embedded[0], v) for r, v in zip(ranked, embedded[1:])}
            ranked.sort(key=lambda r: r["score"] + similarities[r["url"]], reverse=True)
        if len(topics) > 1:
            ranked = [r for r in ranked if r["score"] > 0 and
                      any(r["reasons"].get(t, 0) > 0 for t in primary_topics)]
        return ranked[:limit], errors

    # Bound page requests even when every candidate is rejected.
    articles = []
    if not ranked:
        return [], errors
    with article_reader() as fetch:
        for index, row in enumerate(ranked[:max(8, limit * 3)]):
            try:
                article = fetch(row["url"])
                if not article["text"]:
                    raise ValueError(f"Нет полного текста: {row['url']}")
            except AccessDenied as exc:
                errors.append(str(exc))
                if unavailable is not None:
                    unavailable.append(dict(row, _failure=str(exc)))
                    unavailable.extend(ranked[index+1:index + limit])
                break
            except (RuntimeError, ValueError) as exc:
                errors.append(str(exc))
                continue
            articles.append((article, row["hits"]))
    
    verified = verify_articles(articles, topics, weights, primary_topics, semantic)

    results = []
    for score, article, hits, reasons in verified:
        if auto_add and not library.save(article, auto=True):
            continue
        results.append(dict(url=article["url"], title=article["title"],
                            abstract=article["abstract"], tags=article["tags"],
                            discipline=article["discipline"], hits=hits, score=score,
                            reasons=reasons))
        if len(results) >= limit:
            break
    return results, errors
