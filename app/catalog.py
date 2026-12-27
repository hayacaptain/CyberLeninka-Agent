"""Deterministic local availability queries. No document text goes into HTML."""
import re
from .terminology import tokens, stem, STOP, normalized_terms
from .guard import clean_input

LOOKUP = re.compile(
    r"^(?:скажи(?:те)?[ ,]+)?(?:у (?:нас|тебя) |в (?:базе|библиотеке) )?"
    r"(?:есть(?: ли)?|имеются(?: ли)?|имеется(?: ли)?|какие|покажи|найди|подбери)"
    r"(?: (?:в (?:моей )?(?:базе|библиотеке)|у (?:нас|тебя|меня)|мне|какие-нибудь|какая-нибудь|какие|ли))?"
    r"\s+(?:стать[яию]|публикаци[яию]|работ[аыу]|исследовани[ея]|материал(?:ы)?|что-нибудь|что-то)"
    r"(?: в (?:базе|библиотеке))?\s+(?:(?:на тему|по теме|про|по|о|об)\s+)?(.+)$",re.I)

def lookup(library,query):
    match=LOOKUP.match(clean_input(query))
    if not match:
        return None
    labels=[]
    for part in re.split(r"\s+(?:или|либо)\s+",match[1],flags=re.I):
        label=re.sub(r"^(?:(?:про|об?|по|другие|других|иные|иных)\s+)+","",part,flags=re.I).strip(' ?!.,«»"')
        if label and normalized_terms(label):
            labels.append(label)
    if not labels or len(labels)>8:
        return None
    articles=library.articles()
    results=[]
    for label in labels:
        target=normalized_terms(label)
        stems={stem(t) for t in tokens(label) if t not in STOP}
        prefixes=tuple(s[:3] for s in stems)
        main,mentions=[],[]
        for article in articles:
            meta=" ".join([article["title"],*article.get("tags",[])])
            if target <= normalized_terms(meta):
                main.append(article)
                continue
            body=article.get("abstract","")+" "+article.get("text","")
            if stems and stems <= {stem(w) for w in tokens(body) if w.startswith(prefixes)}:
                mentions.append(article)
        results.append((label,main,mentions))
    return results

def summary(label,main,mentions):
    if not main and not mentions:
        return f'«{label}» — совпадений в сохранённых материалах нет.'
    return f'«{label}» — в названии или тегах: {len(main)}. Только в тексте или аннотации: {len(mentions)}.'
