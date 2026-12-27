"""Shared abbreviation and morphology handling without downloadable dictionaries."""
import re
import unicodedata
from functools import lru_cache

from nltk.stem.snowball import SnowballStemmer

RU = SnowballStemmer("russian")
EN = SnowballStemmer("english")
STOP = set("и в во на по о об от до из за с со к у а но или для при как что это про мне подбери найди статьи статью публикации тему теме".split())

# These equivalences are curated. Ambiguous abbreviations are preserved as words.
GROUPS = [
    ("искусственный интеллект", "ии", "ai", "artificial intelligence"),
    ("машинное обучение", "ml", "machine learning"),
    ("глубокое обучение", "dl", "deep learning"),
    ("большая языковая модель", "llm", "llms", "large language model", "large language models"),
    ("обработка естественного языка", "nlp", "natural language processing"),
    ("компьютерное зрение", "computer vision"),
    ("генеративный искусственный интеллект", "genai", "generative ai"),
    ("генерация с дополнением поиском", "rag", "retrieval augmented generation"),
    ("обучение с подкреплением", "reinforcement learning"),
    ("информационная безопасность", "кибербезопасность", "cybersecurity", "information security"),
    ("безопасность искусственного интеллекта", "ai safety", "ии безопасность"),
    ("персональные данные", "personal data"),
    ("интернет вещей", "iot", "internet of things"),
    ("виртуальная реальность", "vr", "virtual reality"),
    ("дополненная реальность", "ar", "augmented reality"),
    ("информационные технологии", "ит", "information technology"),
    ("программное обеспечение", "по", "software"),
    ("база данных", "бд", "database", "databases"),
    ("система управления базами данных", "субд", "dbms"),
    ("посттравматическое стрессовое расстройство", "птср", "ptsd", "post traumatic stress disorder"),
    ("синдром дефицита внимания и гиперактивности", "сдвг", "adhd"),
    ("обсессивно компульсивное расстройство", "окр", "ocd"),
    ("расстройство аутистического спектра", "рас", "autism spectrum disorder"),
    ("когнитивно поведенческая терапия", "кпт", "cognitive behavioral therapy", "cognitive behavioural therapy"),
    ("генерализованное тревожное расстройство", "гтр", "generalized anxiety disorder"),
    ("большое депрессивное расстройство", "major depressive disorder"),
    ("высшее учебное заведение", "вуз"),
    ("высшее образование", "higher education"),
    ("социально экономический статус", "socioeconomic status"),
    ("валовой внутренний продукт", "ввп", "gdp", "gross domestic product"),
    ("научно исследовательская работа", "нир"),
    ("научно исследовательские и опытно конструкторские работы", "ниокр"),
    ("рандомизированное контролируемое исследование", "рки", "randomized controlled trial"),
    ("полимеразная цепная реакция", "пцр", "pcr"),
    ("дезоксирибонуклеиновая кислота", "днк", "dna"),
    ("рибонуклеиновая кислота", "рнк", "rna"),
    ("вирус иммунодефицита человека", "вич", "hiv"),
    ("всемирная организация здравоохранения", "воз", "world health organization"),
    ("европейский союз", "ес", "european union"),
]
# Lowercase ПО is usually a preposition. Only uppercase ПО expands.
CASE_SENSITIVE = {"по": "ПО"}


def tokens(text):
    text = unicodedata.normalize("NFKC", text).casefold().replace("ё", "е")
    return re.findall(r"[^\W_]+", text)


@lru_cache(maxsize=32000)
def stem(word):
    return RU.stem(word) if re.search("[а-я]", word) else EN.stem(word)


@lru_cache(maxsize=2048)
def sequence(text):
    return tuple(stem(word) for word in tokens(text))


def article_aliases(article):
    """Learn only explicit, unambiguous initialisms from this article."""
    text = " ".join([article.get("title", ""), article.get("abstract", ""), *article.get("tags", [])])
    aliases = {}
    pattern = r"([A-Za-zА-Яа-яЁё -]{4,120})\s*\(([A-ZА-ЯЁ]{2,8})\)"
    for phrase, abbreviation in re.findall(pattern, text):
        words = re.findall(r"[A-Za-zА-Яа-яЁё]+", phrase)
        for size in range(len(abbreviation), len(words) + 1):
            suffix = words[-size:]
            initials = "".join(w[0] for w in suffix if w.casefold() not in STOP).upper()
            if initials == abbreviation:
                key = abbreviation.casefold()
                value = " ".join(suffix)
                if key in aliases and aliases[key] != value:
                    aliases[key] = ""
                else:
                    aliases[key] = value
                break
    return {key: value for key, value in aliases.items() if value}


def normalized_terms(text, aliases=None):
    raw = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text))
    pairs = [(word, stem(word.casefold().replace("ё", "е"))) for word in raw]
    patterns = []
    for index, group in enumerate(GROUPS):
        for alias in group:
            if alias in SHORT or (len(sequence(alias)) > 1 and set(tokens(alias)) & SHORT):
                continue
            patterns.append((sequence(alias), f"concept{index}", alias))
    for alias, expansion in (aliases or {}).items():
        if alias in SHORT or not any(alias in group for group in GROUPS):
            marker = next((f"concept{i}" for i,g in enumerate(GROUPS) if sequence(expansion) in map(sequence,g)), "local:" + " ".join(sequence(expansion)))
            patterns.extend([(sequence(alias), marker, alias), (sequence(expansion), marker, expansion)])
    patterns.sort(key=lambda item: -len(item[0]))
    result = set()
    index = 0
    while index < len(pairs):
        match = None
        for pattern, marker, alias in patterns:
            if alias in CASE_SENSITIVE and pairs[index][0] != CASE_SENSITIVE[alias]:
                continue
            if tuple(value for _, value in pairs[index:index + len(pattern)]) == pattern:
                match = (len(pattern), marker)
                break
        if match:
            size, marker = match
            result.add(marker)
            # Keep constituent concepts so AI safety also matches AI + safety queries.
            if marker == "concept10":
                result.update({"concept0", stem("безопасность")})
            index += size
        else:
            word, value = pairs[index]
            if word.casefold() not in STOP:
                result.add("local:abbr:" + word.casefold() if word.casefold() in SHORT else value)
            index += 1
    return result


SHORT = {a for g in GROUPS for a in g[1:] if a.isalpha() and len(a)<=6}
NOISE = STOP | set("есть ли какие статья причины чем почему расскажи объясни что говорится исследования роль влияние при такое как связаны".split())


@lru_cache(maxsize=512)
def _definitions(title, abstract, tags, excerpt):
    return article_aliases(dict(title=title, abstract=abstract+" "+excerpt, tags=tags))


def resolve(text, articles):
    """Match query neighbours to documents supporting each possible reading."""
    raw = re.findall(r"[^\W_]+", text)
    keys = {w.casefold() for w in raw if w.isalpha() and 2<=len(w)<=8
            and (w.isupper() or w.casefold() not in NOISE)
            and (w.isupper() or w.casefold() in SHORT or len(w)<=5)}
    if not keys:
        return text, {}
    candidates = {k:{} for k in keys}
    def add(k, phrase, evidence=()):
        bucket = candidates[k].setdefault(sequence(phrase), [phrase, set()])
        bucket[1].update(evidence)
    for group in GROUPS:
        for k in keys.intersection(group[1:]) & SHORT:
            add(k, group[0])
    docs = []
    for a in articles:
        title, abstract, tags = a.get("title",""), a.get("abstract",""), tuple(a.get("tags",()))
        excerpt = a.get("text","")[:3500]
        defs = _definitions(title, abstract, tags, excerpt)
        meta = " ".join([title,*tags,abstract,excerpt])
        docs.append((meta,defs))
        for k in keys.intersection(defs):
            add(k,defs[k])
        # Infer initials from title spans only when another query term
        # independently anchors the reading in the same document.
        tw = tokens(title)
        for i in range(len(tw)):
            for n in range(3,min(6,len(tw)-i)+1):
                span = tw[i:i+n]
                k = "".join(w[0] for w in span)
                if k in keys and k not in defs and not STOP.intersection(span):
                    if any(w != k and w not in NOISE and stem(w) in sequence(meta) for w in tokens(text)):
                        add(k," ".join(span))
        for phrase in (*tags,title):
            ws = [w for w in tokens(phrase) if w not in STOP]
            k = "".join(w[0] for w in ws)
            if k in keys and k not in defs and len(k)>=3 and len(ws)==len(tokens(phrase)):
                add(k,phrase)
    changes, unsure = {}, {}
    for k, options in candidates.items():
        if not options:
            continue
        cues = {stem(w) for w in tokens(text) if w!=k and w not in NOISE}
        # Multiword dictionary entries supply evidence from neighbouring words.
        for group in GROUPS:
            for alias in group[1:]:
                parts = tokens(alias)
                if len(parts)>1 and k in parts and set(sequence(alias)) <= set(sequence(text)):
                    for pattern, (_, evidence) in options.items():
                        if set(pattern) <= set(sequence(group[0])):
                            evidence.update(cues.intersection(sequence(alias)))
        explicit = article_aliases(dict(title=text)).get(k)
        if explicit:
            continue
        for meta, defs in docs:
            seq = sequence(meta)
            for pattern, (_, evidence) in options.items():
                if k in defs and sequence(defs[k]) != pattern:
                    continue
                if pattern[0] in seq and any(seq[i:i+len(pattern)]==pattern for i,x in enumerate(seq) if x==pattern[0]):
                    evidence.update(cues.intersection(seq))
        scores = sorted(((len(evidence | (cues & set(pattern))), phrase)
                         for pattern,(phrase,evidence) in options.items()), reverse=True)
        if scores[0][0] and (len(scores)==1 or scores[0][0]>scores[1][0]):
            changes[k] = scores[0][1]
        elif len(scores)>1:
            unsure[k] = [phrase for _,phrase in scores[:4]]
    def replace(m):
        word=m[0]
        if word.casefold() in STOP and not word.isupper():
            return word
        return changes.get(word.casefold(),word)
    return re.sub(r"[^\W_]+",replace,text), unsure


def expand_query(text, articles=()):
    return resolve(text, articles)[0]
