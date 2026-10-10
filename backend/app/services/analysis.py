"""Deterministic, explainable review analysis.

Everything here is *observed*: keyword matches, counts and averages computed from the review text
and ratings. AI-generated interpretation lives in services/ai.py and is labelled separately.
ponytail: lexicon-based sentiment; swap analyze_review() for a model if accuracy becomes the bottleneck.
"""

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field

# Theme -> trigger words/phrases (lowercase). Includes common Indian-English / romanized Hindi.
THEMES: dict[str, tuple[str, ...]] = {
    "staff": ("staff", "owner", "employee", "salesman", "salesperson", "cashier", "waiter", "behaviour",
              "behavior", "attitude", "polite", "rude", "friendly", "courteous", "helpful", "bhaiya", "uncle", "sir"),
    "service": ("service", "served", "serving", "support", "assistance", "assisted", "guided", "explained"),
    "pricing": ("price", "prices", "pricing", "cost", "costly", "expensive", "cheap", "affordable", "overpriced",
                "reasonable", "value for money", "mrp", "discount", "overcharged", "charged", "rate", "rates", "bill"),
    "waiting_time": ("wait", "waiting", "waited", "queue", "slow", "delay", "delayed", "late", "quick", "quickly",
                     "fast", "minutes", "hours", "on time", "rush"),
    "quality": ("quality", "fresh", "stale", "taste", "tasty", "delicious", "genuine", "original", "fake",
                "defective", "broken", "damaged", "durable", "authentic"),
    "cleanliness": ("clean", "dirty", "hygiene", "hygienic", "neat", "smell", "smelly", "messy", "tidy"),
    "availability": ("stock", "available", "availability", "unavailable", "variety", "collection", "options", "range"),
    "payment": ("upi", "gpay", "paytm", "phonepe", "card payment", "cash only", "payment", "change"),
    "ambience": ("ambience", "ambiance", "atmosphere", "parking", "crowded", "spacious", "seating", "music"),
}

# Chips on the customer page -> analytics theme. Likes are shown for 4-5 stars, issues for 1-3 stars.
LIKE_CHIPS = {"staff": "staff", "service": "service", "quality": "quality", "price": "pricing", "speed": "waiting_time",
              "clean": "cleanliness"}
ISSUE_CHIPS = {"staff": "staff", "management": "service", "billing": "payment", "owner": "staff", "food": "quality",
               "waiting": "waiting_time", "cleanliness": "cleanliness", "price": "pricing"}


def chip_themes(chips: list[str], rating: int, text_themes: list[dict]) -> list[dict]:
    """Merge themes from ticked chips (they state polarity explicitly) with themes found in the text."""
    table, polarity = (LIKE_CHIPS, "positive") if rating >= 4 else (ISSUE_CHIPS, "negative")
    merged = {t["theme"]: t["polarity"] for t in text_themes}
    merged.update({table[c]: polarity for c in chips if c in table})
    return [{"theme": k, "polarity": v} for k, v in sorted(merged.items())]


THEME_LABELS = {
    "staff": "Staff behaviour",
    "service": "Service",
    "pricing": "Pricing & value",
    "waiting_time": "Waiting time & speed",
    "quality": "Product quality",
    "cleanliness": "Cleanliness",
    "availability": "Stock & variety",
    "payment": "Payment options",
    "ambience": "Ambience & space",
}

POSITIVE = set("""good great excellent amazing awesome nice best love loved lovely friendly polite helpful
courteous quick fast fresh tasty delicious clean neat reasonable affordable recommend recommended happy
satisfied perfect wonderful fantastic superb genuine authentic smooth professional patient quality worth
spacious tidy prompt efficient accha achha badhiya badiya mast""".split())

NEGATIVE = set("""bad poor worst terrible horrible awful rude slow late delay delayed dirty stale expensive
costly overpriced overcharged unhappy disappointed disappointing never fake defective broken damaged
smelly messy rude unprofessional waste wasted wrong cheated problem issue issues complaint careless
ignored useless pathetic crowded unavailable bura bekar ganda""".split())

NEGATORS = {"not", "no", "never", "dont", "don't", "didnt", "didn't", "wasnt", "wasn't", "isnt", "isn't", "nahi", "nahin"}

STOPWORDS = set("""a an the and or but if so to of in on at for with from by is are was were be been being it its
this that these those i me my we our you your he she they them their his her very really too also just
here there what which who when where why how all any some more most much many can could would should
will shall do does did done have has had not no nor only own same than then once again ever every
shop store place visit visited went go got get came come one two time times day today yesterday
experience overall thanks thank always about asked ask item items product products thing things like
well still even other others next week sunday made make little bit need area people
bhi hai tha ki ka ke ko se mein me aur""".split())

_WORD = re.compile(r"[a-zऀ-ॿঀ-৿']+")
_SENTENCE = re.compile(r"(?<=[.!?।\n])\s+|\s+but\s+|\s+however\s+|,\s*(?=but\b)", re.IGNORECASE)


def _words(text: str) -> list[str]:
    return _WORD.findall(text.lower())


def _polarity(words: list[str]) -> int:
    score = 0
    for i, w in enumerate(words):
        p = 1 if w in POSITIVE else -1 if w in NEGATIVE else 0
        if p and any(x in NEGATORS for x in words[max(0, i - 3):i]):
            p = -p
        score += p
    return score


def _theme_hits(sentence_lower: str, words: set[str]) -> list[str]:
    hits = []
    for theme, triggers in THEMES.items():
        if any((t in sentence_lower) if " " in t else (t in words) for t in triggers):
            hits.append(theme)
    return hits


@dataclass
class ReviewAnalysis:
    sentiment: str
    score: float
    themes: list[dict] = field(default_factory=list)  # [{"theme": "staff", "polarity": "positive"}]


def analyze_review(text: str, rating: int) -> ReviewAnalysis:
    rating_component = (rating - 3) / 2  # -1..1
    text = (text or "").strip()
    pos = neg = 0
    theme_scores: dict[str, int] = defaultdict(int)
    for sentence in filter(None, (s.strip() for s in _SENTENCE.split(text))):
        words = _words(sentence)
        pol = _polarity(words)
        pos += sum(1 for w in words if w in POSITIVE)
        neg += sum(1 for w in words if w in NEGATIVE)
        for theme in _theme_hits(sentence.lower(), set(words)):
            # A neutral sentence about a theme inherits the star rating's direction.
            theme_scores[theme] += pol if pol else (1 if rating >= 4 else -1 if rating <= 2 else 0)
    if pos + neg:
        score = 0.6 * rating_component + 0.4 * ((pos - neg) / (pos + neg))
    else:
        score = rating_component
    label = "positive" if score > 0.25 else "negative" if score < -0.25 else "neutral"
    themes = [
        {"theme": t, "polarity": "positive" if s > 0 else "negative" if s < 0 else "neutral"}
        for t, s in sorted(theme_scores.items())
    ]
    return ReviewAnalysis(sentiment=label, score=round(score, 3), themes=themes)


# --- Aggregates over many reviews -------------------------------------------------------------


def excerpt(text: str, theme: str | None = None, max_len: int = 180) -> str:
    """Return the sentence that mentions the theme (or the opening), trimmed."""
    text = (text or "").strip()
    chosen = text
    if theme:
        for s in _SENTENCE.split(text):
            if theme in _theme_hits(s.lower(), set(_words(s))):
                chosen = s.strip()
                break
    return chosen if len(chosen) <= max_len else chosen[: max_len - 1].rsplit(" ", 1)[0] + "…"


def theme_summary(reviews: list, excerpts_per_theme: int = 2) -> list[dict]:
    """Per-theme mention counts with representative excerpts, most-mentioned first."""
    stats: dict[str, dict] = {}
    for r in reviews:
        for t in r.themes or []:
            s = stats.setdefault(t["theme"], {"theme": t["theme"], "label": THEME_LABELS.get(t["theme"], t["theme"]),
                                              "positive": 0, "negative": 0, "neutral": 0,
                                              "positive_examples": [], "negative_examples": []})
            s[t["polarity"]] += 1
            bucket = s.get(f"{t['polarity']}_examples")
            if bucket is not None and len(bucket) < excerpts_per_theme and r.text:
                bucket.append({"review_id": r.id, "rating": r.rating, "text": excerpt(r.text, t["theme"])})
    out = list(stats.values())
    for s in out:
        s["mentions"] = s["positive"] + s["negative"] + s["neutral"]
    return sorted(out, key=lambda s: -s["mentions"])


def top_terms(reviews: list, limit: int = 15) -> list[dict]:
    """Most frequently mentioned words/phrases (document frequency, min 2 reviews)."""
    theme_words = {w for triggers in THEMES.values() for w in triggers}
    skip = STOPWORDS | POSITIVE | NEGATIVE | NEGATORS | theme_words
    df: Counter = Counter()
    for r in reviews:
        words = [w for w in _words(r.text or "") if len(w) > 2]
        terms = {w for w in words if w not in skip}
        terms |= {f"{a} {b}" for a, b in zip(words, words[1:]) if a not in skip and b not in skip}
        df.update(terms)
    common = [(t, c) for t, c in df.most_common(limit * 3) if c >= 2]
    # Drop single words already covered by a bigram with the same count.
    bigrams = {t: c for t, c in common if " " in t}
    result = [(t, c) for t, c in common if " " in t or not any(t in b.split() and c == bc for b, bc in bigrams.items())]
    return [{"term": t, "reviews": c} for t, c in result[:limit]]
