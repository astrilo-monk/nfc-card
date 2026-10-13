from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile
from sqlalchemy import String, cast, delete, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.db import get_db, utcnow
from app.deps import Tenant, audit, feature, get_owned, member
from app.plans import REVIEW_REPLIES
from app.models import GoogleConnection, Location, Review, ReviewResponse
from app.schemas import GenerateReplyIn, Page, ResponseIn, ResponseOut, ReviewDetail, ReviewOut, day_range
from app.services import google_api
from app.services.ai import AIError, generate_owner_reply
from app.services.ingest import MAX_CSV_BYTES, import_csv, load_sample_reviews
from app.services.reports import reviews_csv

router = APIRouter(prefix="/businesses/{business_id}", tags=["reviews"])


def _filtered(t: Tenant, rating: list[int] | None, sentiment: str | None, date_from: date | None, date_to: date | None,
              responded: bool | None, q: str | None, location_id: str | None, source: str | None, theme: str | None):
    stmt = select(Review).where(Review.business_id == t.id)
    if rating:
        stmt = stmt.where(Review.rating.in_(rating))
    if sentiment:
        stmt = stmt.where(Review.sentiment == sentiment)
    start, end = day_range(date_from, date_to)
    if start:
        stmt = stmt.where(Review.review_created_at >= start)
    if end:
        stmt = stmt.where(Review.review_created_at < end)
    if responded is not None:
        stmt = stmt.where(Review.owner_reply_text.is_not(None) if responded else Review.owner_reply_text.is_(None))
    if q:
        # Bound parameter (no injection); escape LIKE wildcards so they match literally.
        like = "%" + q.strip()[:100].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        stmt = stmt.where(or_(Review.text.ilike(like, escape="\\"), Review.author_name.ilike(like, escape="\\")))
    if location_id:
        stmt = stmt.where(Review.location_id == location_id)
    if source:
        stmt = stmt.where(Review.source == source)
    if theme:
        # ponytail: JSON text match keeps it portable across SQLite/Postgres; use a jsonb index if this gets slow.
        stmt = stmt.where(cast(Review.themes, String).like(f'%"theme": "{theme}"%'))
    return stmt


class _Filters:
    def __init__(self,
                 rating: list[int] | None = Query(None),
                 sentiment: Literal["positive", "neutral", "negative"] | None = None,
                 date_from: date | None = None, date_to: date | None = None,
                 responded: bool | None = None, q: str | None = Query(None, max_length=100),
                 location_id: str | None = None, source: Literal["google", "csv", "sample", "qr", "places"] | None = None,
                 theme: str | None = Query(None, pattern=r"^[a-z_]{1,30}$")):
        self.args = (rating, sentiment, date_from, date_to, responded, q, location_id, source, theme)


@router.get("/reviews", response_model=Page[ReviewOut])
def list_reviews(f: _Filters = Depends(), page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100),
                 sort: Literal["newest", "oldest", "lowest", "highest"] = "newest",
                 t: Tenant = Depends(member()), db: Session = Depends(get_db)):
    stmt = _filtered(t, *f.args)
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    order = {"newest": Review.review_created_at.desc(), "oldest": Review.review_created_at.asc(),
             "lowest": Review.rating.asc(), "highest": Review.rating.desc()}[sort]
    items = db.scalars(stmt.order_by(order, Review.id).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.get("/reviews/export.csv")
def export_csv(f: _Filters = Depends(), t: Tenant = Depends(member()), db: Session = Depends(get_db)):
    stmt = _filtered(t, *f.args).options(selectinload(Review.location)).order_by(Review.review_created_at.desc())
    data = reviews_csv(db.scalars(stmt).all())
    audit(db, "reviews.exported", business_id=t.id, user_id=t.user.id)
    db.commit()
    return Response(data, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="reviews-{utcnow():%Y%m%d}.csv"'})


@router.get("/reviews/{review_id}", response_model=ReviewDetail)
def get_review(review_id: str, t: Tenant = Depends(member()), db: Session = Depends(get_db)):
    r = get_owned(db, Review, review_id, t)
    out = ReviewDetail.model_validate(r)
    out.location_name = r.location.name
    return out


# --- Owner responses -------------------------------------------------------------------------------


@router.post("/reviews/{review_id}/responses/generate", response_model=ResponseOut, status_code=201)
def generate_response(review_id: str, body: GenerateReplyIn, t: Tenant = Depends(feature(REVIEW_REPLIES, "manager")), db: Session = Depends(get_db)):
    r = get_owned(db, Review, review_id, t)
    try:
        text = generate_owner_reply(db, t.business, r, body.tone or t.business.reply_tone,
                                    body.language or t.business.default_language)
    except AIError as e:
        raise HTTPException(503, str(e)) from e
    resp = ReviewResponse(business_id=t.id, review_id=r.id, text=text, ai_generated=True, created_by=t.user.id)
    db.add(resp)
    db.commit()
    return resp


@router.post("/reviews/{review_id}/responses", response_model=ResponseOut, status_code=201)
def create_response(review_id: str, body: ResponseIn, t: Tenant = Depends(feature(REVIEW_REPLIES, "manager")), db: Session = Depends(get_db)):
    r = get_owned(db, Review, review_id, t)
    resp = ReviewResponse(business_id=t.id, review_id=r.id, text=body.text.strip(), ai_generated=False, created_by=t.user.id)
    db.add(resp)
    db.commit()
    return resp


@router.patch("/responses/{response_id}", response_model=ResponseOut)
def edit_response(response_id: str, body: ResponseIn, t: Tenant = Depends(feature(REVIEW_REPLIES, "manager")), db: Session = Depends(get_db)):
    resp = get_owned(db, ReviewResponse, response_id, t)
    if resp.status == "published":
        raise HTTPException(409, "This reply is already published. Create a new draft to change it.")
    resp.text, resp.status, resp.error = body.text.strip(), "draft", ""
    db.commit()
    return resp


@router.delete("/responses/{response_id}", status_code=204)
def delete_response(response_id: str, t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    resp = get_owned(db, ReviewResponse, response_id, t)
    if resp.status == "published":
        raise HTTPException(409, "Published replies can't be deleted here")
    db.delete(resp)
    db.commit()


@router.post("/responses/{response_id}/publish", response_model=ResponseOut)
def publish_response(response_id: str, t: Tenant = Depends(feature(REVIEW_REPLIES, "manager")), db: Session = Depends(get_db)):
    resp = get_owned(db, ReviewResponse, response_id, t)
    review = resp.review
    if review.source != "google":
        raise HTTPException(400, "Only reviews synced from Google can be replied to from here. Copy the reply and post it on Google instead.")
    conn = db.scalar(select(GoogleConnection).where(GoogleConnection.business_id == t.id))
    if not conn or conn.status != "active":
        raise HTTPException(409, "Connect your Google Business Profile in Settings to publish replies.")
    loc = review.location
    try:
        result = google_api.post_reply(db, conn, loc, review.external_id, resp.text)
    except google_api.GoogleError as e:
        resp.status, resp.error = "failed", str(e)[:500]
        db.commit()
        raise HTTPException(502, str(e)) from e
    now = utcnow()
    resp.status, resp.error, resp.published_at = "published", "", now
    review.owner_reply_text, review.owner_reply_at = result.get("comment", resp.text), now
    audit(db, "response.published", business_id=t.id, user_id=t.user.id, review_id=review.id)
    db.commit()
    return resp


# --- Import & sample data ----------------------------------------------------------------------------------


@router.post("/reviews/import")
async def import_reviews(file: UploadFile = File(...), location_id: str | None = Form(None),
                         t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    loc = get_owned(db, Location, location_id, t) if location_id else \
        db.scalar(select(Location).where(Location.business_id == t.id).order_by(Location.created_at))
    data = await file.read(MAX_CSV_BYTES + 1)
    try:
        result = import_csv(db, t.id, loc.id, data)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e)) from e
    audit(db, "reviews.imported", business_id=t.id, user_id=t.user.id, created=result.created, updated=result.updated)
    db.commit()
    return result.__dict__


@router.post("/reviews/sample", status_code=201)
def add_sample(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    loc = db.scalar(select(Location).where(Location.business_id == t.id).order_by(Location.created_at))
    n = load_sample_reviews(db, t.id, loc.id)
    db.commit()
    return {"loaded": n}


@router.delete("/reviews/sample", status_code=204)
def remove_sample(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    db.execute(delete(Review).where(Review.business_id == t.id, Review.source == "sample"))
    db.commit()
