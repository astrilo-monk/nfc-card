"""Observed statistics over a set of reviews. Shared by the dashboard API and PDF reports."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Review


def reviews_in_range(db: Session, business_id: str, date_from: datetime | None, date_to: datetime | None,
                     location_id: str | None = None) -> list[Review]:
    # ponytail: aggregates in Python over the period's rows; fine for shop-sized data, push into SQL past ~100k reviews.
    q = select(Review).where(Review.business_id == business_id)
    if date_from:
        q = q.where(Review.review_created_at >= date_from)
    if date_to:
        q = q.where(Review.review_created_at < date_to)
    if location_id:
        q = q.where(Review.location_id == location_id)
    return list(db.scalars(q.order_by(Review.review_created_at)))


def _avg(values) -> float | None:
    values = list(values)
    return round(sum(values) / len(values), 2) if values else None


def _bucket(d: datetime, weekly: bool) -> str:
    if weekly:
        monday = (d - timedelta(days=d.weekday())).date()
        return monday.isoformat()
    return d.strftime("%Y-%m")


def _all_buckets(first: datetime, last: datetime, weekly: bool) -> list[str]:
    """Every period from first to last, so quiet weeks/months show as zero instead of disappearing."""
    out, d = [], first
    while _bucket(d, weekly) <= _bucket(last, weekly):
        out.append(_bucket(d, weekly))
        d = d + timedelta(days=7) if weekly else (d.replace(day=1) + timedelta(days=32)).replace(day=1)
    return out


def overview(reviews: list[Review]) -> dict:
    n = len(reviews)
    dist = Counter(r.rating for r in reviews)
    sentiment = Counter(r.sentiment for r in reviews)
    google = [r for r in reviews if r.source == "google"]

    span_days = (reviews[-1].review_created_at - reviews[0].review_created_at).days if n > 1 else 0
    weekly = span_days <= 120
    buckets: dict[str, list[Review]] = defaultdict(list)
    for r in reviews:
        buckets[_bucket(r.review_created_at, weekly)].append(r)
    periods = _all_buckets(reviews[0].review_created_at, reviews[-1].review_created_at, weekly) if n else []
    series = [{"period": k, "count": len(buckets[k]), "avg_rating": _avg(r.rating for r in buckets[k]),
               "positive_pct": round(100 * sum(r.sentiment == "positive" for r in buckets[k]) / len(buckets[k])) if buckets[k] else None}
              for k in periods]

    change = None
    if n >= 8:
        first, second = reviews[: n // 2], reviews[n // 2:]
        change = {
            "earlier_avg_rating": _avg(r.rating for r in first),
            "recent_avg_rating": _avg(r.rating for r in second),
            "earlier_positive_pct": round(100 * sum(r.sentiment == "positive" for r in first) / len(first)),
            "recent_positive_pct": round(100 * sum(r.sentiment == "positive" for r in second) / len(second)),
            "split_at": second[0].review_created_at.isoformat(),
        }

    return {
        "total": n,
        "average_rating": _avg(r.rating for r in reviews),
        "with_text": sum(1 for r in reviews if r.text),
        "rating_distribution": {str(k): dist.get(k, 0) for k in range(1, 6)},
        "sentiment": {k: sentiment.get(k, 0) for k in ("positive", "neutral", "negative")},
        "sources": dict(Counter(r.source for r in reviews)),
        # Only Google-synced reviews have reliable reply data.
        "response_rate": round(100 * sum(1 for r in google if r.owner_reply_text) / len(google)) if google else None,
        "google_review_count": len(google),
        "series_granularity": "week" if weekly else "month",
        "series": series,
        "sentiment_change": change,
        "first_review_at": reviews[0].review_created_at.isoformat() if n else None,
        "last_review_at": reviews[-1].review_created_at.isoformat() if n else None,
    }
