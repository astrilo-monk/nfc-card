"""Unauthenticated endpoints used by the customer QR review page.

Flow: stars -> 4-5: pick a suggestion (or write) -> copy -> Google.  1-3: tick problems -> sent to the owner.
Every submission is stored as a review with source "qr" and the author "Customer N" (customers never log in).
"""

from functools import lru_cache

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app import db as dbmod
from app.db import get_db, new_id, set_tenant, utcnow
from app.deps import client_ip, rate_limit
from app.models import AIDraft, Business, Review, ReviewLink
from app.schemas import EventIn, PublicLinkOut, QrReviewIn, QrReviewOut, SuggestIn, SuggestOut
from app.services.ai import generate_suggestions
from app.services.analysis import ISSUE_CHIPS, LIKE_CHIPS, analyze_review, chip_themes

router = APIRouter(prefix="/public", tags=["public"])


def _active_link(db: Session, slug: str) -> ReviewLink:
    set_tenant(db, bypass=True)  # slug lookup spans tenants; re-scoped right below
    link = db.scalar(select(ReviewLink).where(ReviewLink.slug == slug))
    set_tenant(db, link.business_id if link else None)
    if not link or not link.is_active:
        raise HTTPException(404, "This review link is not active")
    return link


def _bump(db: Session, link: ReviewLink, column) -> None:
    db.execute(update(ReviewLink).where(ReviewLink.id == link.id).values({column: column + 1}))


@router.get("/links/{slug}", response_model=PublicLinkOut)
def get_link(slug: str, request: Request, db: Session = Depends(get_db)):
    rate_limit(f"pub-get:{client_ip(request)}", 60, 60)
    link = _active_link(db, slug)
    b: Business = db.get(Business, link.business_id)
    _bump(db, link, ReviewLink.scan_count)  # ponytail: counts page loads, not unique scans
    db.commit()
    return PublicLinkOut(
        business_name=b.name, category=b.category, location_name=link.location.name,
        address=link.location.address or b.address, brand_color=b.brand_color, welcome_message=b.welcome_message,
        logo_url=f"/api/v1/public/businesses/{b.id}/logo?v={int(b.logo_updated_at.timestamp())}" if b.logo_updated_at else None,
        google_review_url=link.location.google_review_url, default_language=b.default_language,
        default_tone=b.default_tone,
    )


@router.post("/links/{slug}/suggestions", response_model=SuggestOut)
def suggestions(slug: str, body: SuggestIn, request: Request, db: Session = Depends(get_db)):
    ip = client_ip(request)
    rate_limit(f"draft-ip:{ip}", 6, 60, "Please wait a minute before asking for more suggestions.")
    rate_limit(f"draft-ip-day:{ip}", 40, 86400, "Suggestion limit reached for today. You can still write your own review.")
    rate_limit(f"draft-link:{slug}", 120, 3600, "Suggestions are busy right now. Please write your own review.")
    link = _active_link(db, slug)
    business = db.get(Business, link.business_id)
    options = generate_suggestions(db, business, body.rating, body.liked, body.text, body.language)
    db.add(AIDraft(business_id=business.id, link_id=link.id, rating=body.rating, language=body.language, tone="suggestions",
                   input_text=body.text.strip(), output_text="\n---\n".join(options), generic=not (body.liked or body.text.strip())))
    _bump(db, link, ReviewLink.draft_count)
    db.commit()
    return SuggestOut(suggestions=options)


@router.post("/links/{slug}/reviews", response_model=QrReviewOut, status_code=201)
def submit_review(slug: str, body: QrReviewIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(f"qr-review:{client_ip(request)}", 5, 600, "Thanks! You've already sent a review. Please wait a few minutes.")
    link = _active_link(db, slug)
    allowed = LIKE_CHIPS if body.rating >= 4 else ISSUE_CHIPS
    chips = [c for c in dict.fromkeys(body.chips) if c in allowed]
    text = body.text.strip()
    # ponytail: count+1 can race under heavy concurrent submits for one shop (two "Customer 7"s); harmless label.
    n = 1 + (db.scalar(select(func.count()).select_from(Review).where(
        Review.business_id == link.business_id, Review.source == "qr")) or 0)
    a = analyze_review(text, body.rating)
    now = utcnow()
    review = Review(business_id=link.business_id, location_id=link.location_id, source="qr", external_id=new_id(),
                    author_name=f"Customer {n}", rating=body.rating, text=text, review_created_at=now,
                    sentiment=a.sentiment, sentiment_score=a.score, themes=chip_themes(chips, body.rating, a.themes),
                    issues=chips)
    db.add(review)
    db.commit()
    return QrReviewOut(customer_label=review.author_name)


@router.post("/links/{slug}/events", status_code=204)
def link_event(slug: str, body: EventIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(f"event:{client_ip(request)}", 30, 60)
    link = _active_link(db, slug)
    _bump(db, link, ReviewLink.google_click_count)
    db.commit()


@lru_cache(maxsize=32)
def _logo(business_id: str, version: int) -> tuple[bytes, str] | None:
    """Every customer's phone asks for the logo (up to 512 KB). Keep it in memory, keyed by upload version, so the
    database sends it once per upload instead of once per scan.
    ponytail: per-process cache of up to 32 logos (at most 16 MB)."""
    db = dbmod.SessionLocal()
    try:
        b = db.get(Business, business_id)
        return (b.logo, b.logo_content_type) if b and b.logo else None
    finally:
        db.close()


@router.get("/businesses/{business_id}/logo")
def logo(business_id: str, v: str = "", db: Session = Depends(get_db)):
    # The current version comes from the database (a timestamp, not the image), so a removed or replaced logo
    # stops being served at once instead of lingering in the cache.
    updated = db.scalar(select(Business.logo_updated_at).where(Business.id == business_id))
    found = _logo(business_id, int(updated.timestamp())) if updated else None
    if not found:
        raise HTTPException(404, "No logo")
    # The URL changes with every upload (?v=), so a versioned URL never needs re-checking.
    cache = "public, max-age=31536000, immutable" if v else "public, max-age=86400"
    return Response(found[0], media_type=found[1], headers={"Cache-Control": cache, "X-Content-Type-Options": "nosniff"})
