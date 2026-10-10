"""Single entry point for writing reviews (Google sync, CSV import, sample data)."""

import csv
import hashlib
import io
import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import utcnow
from app.models import Review
from app.services.analysis import analyze_review

MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_CSV_ROWS = 20_000


def upsert_review(db: Session, *, business_id: str, location_id: str, source: str, external_id: str,
                  author_name: str, rating: int, text: str, created_at: datetime,
                  updated_at: datetime | None = None, reply_text: str | None = None,
                  reply_at: datetime | None = None) -> str:
    """Insert or update by (location, source, external_id). Returns 'created' | 'updated' | 'unchanged'."""
    review = db.scalar(select(Review).where(
        Review.location_id == location_id, Review.source == source, Review.external_id == external_id))
    a = analyze_review(text, rating)
    values = dict(author_name=author_name[:120], rating=rating, text=text, review_created_at=created_at,
                  review_updated_at=updated_at, owner_reply_text=reply_text, owner_reply_at=reply_at,
                  sentiment=a.sentiment, sentiment_score=a.score, themes=a.themes)
    if review is None:
        db.add(Review(business_id=business_id, location_id=location_id, source=source, external_id=external_id, **values))
        return "created"
    if all(getattr(review, k) == v for k, v in values.items()):
        return "unchanged"
    for k, v in values.items():
        setattr(review, k, v)
    return "updated"


# --- CSV import ------------------------------------------------------------------------------

_ALIASES = {
    "rating": ("rating", "stars", "star_rating", "score"),
    "text": ("text", "comment", "review", "review_text", "content"),
    "author": ("author", "author_name", "reviewer", "reviewer_name", "name"),
    "date": ("date", "created_at", "review_date", "time", "created", "createtime"),
    "id": ("review_id", "id", "external_id", "reviewid"),
    "reply": ("reply", "owner_reply", "response", "owner_response"),
}
_WORD_RATINGS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y/%m/%d", "%d/%m/%Y %H:%M", "%d %b %Y", "%d %B %Y")


def parse_rating(value: str) -> int:
    v = (value or "").strip().upper().split(" ")[0]
    rating = _WORD_RATINGS.get(v) or int(float(v))
    if not 1 <= rating <= 5:
        raise ValueError("rating must be between 1 and 5")
    return rating


def parse_date(value: str) -> datetime:
    """ISO 8601 or Indian day-first formats (dd/mm/yyyy). Naive values are treated as UTC."""
    v = (value or "").strip()
    if not v:
        raise ValueError("missing date")
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError:
        for fmt in _DATE_FORMATS:
            try:
                d = datetime.strptime(v, fmt)
                break
            except ValueError:
                continue
        else:
            raise ValueError(f"unrecognised date {v[:30]!r}")
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    if d > utcnow() + timedelta(days=1):
        raise ValueError("date is in the future")
    return d


@dataclass
class ImportResult:
    created: int = 0
    updated: int = 0
    unchanged: int = 0
    errors: list[str] = field(default_factory=list)
    error_count: int = 0


def import_csv(db: Session, business_id: str, location_id: str, data: bytes) -> ImportResult:
    if len(data) > MAX_CSV_BYTES:
        raise ValueError("CSV file is larger than 5 MB")
    try:
        content = data.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValueError("CSV must be UTF-8 encoded") from e
    reader = csv.DictReader(io.StringIO(content))
    if not reader.fieldnames:
        raise ValueError("CSV has no header row")
    headers = {h.strip().lower().replace(" ", "_").replace("-", "_"): h for h in reader.fieldnames if h}
    col = {k: next((headers[a] for a in aliases if a in headers), None) for k, aliases in _ALIASES.items()}
    missing = [k for k in ("rating", "date") if not col[k]]
    if missing:
        raise ValueError(f"CSV is missing required column(s): {', '.join(missing)}. "
                         f"Expected headers like: rating, date, text, author, review_id, reply")
    result = ImportResult()
    for line_no, row in enumerate(reader, start=2):
        if line_no - 1 > MAX_CSV_ROWS:
            raise ValueError(f"CSV has more than {MAX_CSV_ROWS} rows; split it into smaller files")
        get = lambda k: (row.get(col[k]) or "").strip() if col[k] else ""  # noqa: E731
        try:
            rating, created = parse_rating(get("rating")), parse_date(get("date"))
        except (ValueError, TypeError) as e:
            result.error_count += 1
            if len(result.errors) < 20:
                result.errors.append(f"Row {line_no}: {e}")
            continue
        text, author = get("text")[:10_000], get("author")
        ext = get("id") or hashlib.sha1(f"{author}|{created.isoformat()}|{rating}|{text}".encode()).hexdigest()
        reply = get("reply") or None
        outcome = upsert_review(db, business_id=business_id, location_id=location_id, source="csv",
                                external_id=ext[:200], author_name=author, rating=rating, text=text,
                                created_at=created, reply_text=reply)
        setattr(result, outcome, getattr(result, outcome) + 1)
    return result


# --- Sample data (always stored with source='sample' and labelled in the UI) ---------------------------

SAMPLE_REVIEWS = [
    (5, "Very polite staff and quick billing. Found everything I needed."),
    (5, "Fresh vegetables and fruits every time. Prices are reasonable."),
    (4, "Good collection of snacks and the owner is friendly. Parking is a bit difficult."),
    (2, "Had to wait almost 20 minutes in the queue on Sunday. Only one counter was open."),
    (1, "The salesman was rude when I asked about the price. Will not come back."),
    (5, "Bhaiya always helps to find items. Accha experience every time."),
    (3, "Okay shop. Some items were out of stock but staff said they would get them next week."),
    (4, "Clean shop and good quality products. A little expensive compared to others."),
    (2, "UPI payment was not working and they asked for cash only. Very inconvenient."),
    (5, "Best place for daily groceries in the area. Home delivery was on time."),
    (3, "Prices are slightly higher than MRP on some items. Otherwise fine."),
    (4, "Quick service and they accept all payment options."),
    (1, "Got a damaged packet of biscuits and they refused to exchange it."),
    (5, "Very clean and well organised. Staff explained the offers clearly."),
    (2, "Billing is very slow in the evening rush. Need more staff."),
    (4, "Good variety of dairy products. Paneer is always fresh."),
    (5, ""),
    (4, ""),
    (3, "Average experience. Nothing special."),
    (5, "Owner uncle is very helpful and patient with elderly customers."),
    (2, "Stale bread was sold to me. Please check expiry dates."),
    (4, "Reasonable prices and quick home delivery."),
    (5, "Paneer and curd are always fresh. Friendly staff."),
    (1, "Overcharged me on the bill and the cashier was rude about it."),
    (3, "Long queue at the counter but the products are genuine."),
]
SAMPLE_NAMES = ["Priya S.", "Rahul K.", "Ananya D.", "Vikram R.", "Sneha P.", "Arjun M.", "Fatima B.", "Rohan G.",
                "Meera N.", "Soumya C.", "Imran A.", "Kavita J."]


def load_sample_reviews(db: Session, business_id: str, location_id: str) -> int:
    rng = random.Random(42)
    now = utcnow()
    for i, (rating, text) in enumerate(SAMPLE_REVIEWS):
        created = now - timedelta(days=int(i * 7.3) + rng.randint(0, 5), hours=rng.randint(0, 12))
        reply = "Thank you for your feedback!" if i % 3 == 0 else None
        upsert_review(db, business_id=business_id, location_id=location_id, source="sample",
                      external_id=f"sample-{i}", author_name=SAMPLE_NAMES[i % len(SAMPLE_NAMES)],
                      rating=rating, text=text, created_at=created,
                      reply_text=reply, reply_at=created + timedelta(days=1) if reply else None)
    return len(SAMPLE_REVIEWS)
