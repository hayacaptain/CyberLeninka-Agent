"""Typed article-topic-article and article-author-article metapaths."""
import re
from collections import defaultdict


from .terminology import normalized_terms as terms, article_aliases


def metadata(article):
    return " ".join([article["title"], article.get("abstract", ""),
                     *article.get("tags", []), *article.get("authors", [])])


def entities(article):
    return {(kind, " ".join(value.casefold().split()))
            for kind, values in (("тема", article.get("tags", [])),
                                 ("автор", article.get("authors", [])))
            for value in values if value.strip()}


def graph_search(library, query, limit=5, path="topic"):
    articles = library.articles()
    query_terms = terms(query)
    if not query_terms:
        return []
    links = defaultdict(set)
    for article in articles:
        for entity in entities(article):
            links[entity].add(article["url"])
    # Every substantive query term must be supported by article metadata.
    eligible = {article["url"] for article in articles
                if terms(query, article_aliases(article)) <= terms(metadata(article), article_aliases(article))}
    seeds = {url: 1.0 for url in eligible}
    kind = {"topic": "тема", "author": "автор"}.get(path)
    if kind is None:
        raise ValueError("Неизвестный тип связи")
    results = {}
    by_url = {article["url"]: article for article in articles}
    for url, relevance in seeds.items():
        result = results.setdefault(url, dict(article=by_url[url], score=relevance, paths=[]))
        result["score"] = max(result["score"], relevance)
        for entity in sorted(entities(by_url[url])):
            if entity[0] != kind:
                continue
            for related in sorted((links[entity] & eligible) - {url}):
                result = results.setdefault(related, dict(article=by_url[related], score=0, paths=[]))
                result["score"] = max(result["score"], relevance * 0.7)
                result["paths"].append(dict(source=by_url[url]["title"], kind=kind, value=entity[1]))
    return sorted(results.values(), key=lambda row: (-row["score"], row["article"]["title"]))[:limit]
