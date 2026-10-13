from datetime import date

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session, undefer

from app.db import get_db, utcnow
from app.deps import Tenant, audit, feature, get_owned, member, rate_limit
from app.models import GoogleConnection, InsightSnapshot, Job, Review, ReviewLink
from app.plans import INSIGHTS, PDF_REPORTS, SCAN_FUNNEL, has_feature
from app.schemas import ComplaintUpdate, JobOut, Page, RangeIn, ReviewOut, day_range
from app.services.ai import AIError, generate_insights
from app.services.analysis import theme_summary, top_terms
from app.services.jobs import run_job
from app.services.stats import overview, reviews_in_range

router = APIRouter(prefix="/businesses/{business_id}", tags=["analytics"])


@router.get("/analytics/overview")
def analytics_overview(date_from: date | None = None, date_to: date | None = None, location_id: str | None = None,
                       t: Tenant = Depends(member()), db: Session = Depends(get_db)):
    start, end = day_range(date_from, date_to)
    reviews = reviews_in_range(db, t.id, start, end, location_id)
    recent = db.scalars(select(Review).where(Review.business_id == t.id)
                        .order_by(Review.review_created_at.desc()).limit(5)).all()
    funnel = db.execute(select(func.coalesce(func.sum(ReviewLink.scan_count), 0),
                               func.coalesce(func.sum(ReviewLink.draft_count), 0),
                               func.coalesce(func.sum(ReviewLink.google_click_count), 0))
                        .where(ReviewLink.business_id == t.id)).one()
    conn = db.scalar(select(GoogleConnection).where(GoogleConnection.business_id == t.id))
    has_sample = db.scalar(select(func.count()).select_from(Review).where(Review.business_id == t.id, Review.source == "sample"))
    return {
        **overview(reviews),
        "recent_reviews": [ReviewOut.model_validate(r).model_dump(mode="json") for r in recent],
        "unresolved_feedback": db.scalar(select(func.count()).select_from(Review).where(*_complaint_filter(t), Review.resolved_at.is_(None))),
        # Scan tracking is a Growth feature: null tells the dashboard to show it locked.
        "qr_funnel": ({"page_views": funnel[0], "drafts": funnel[1], "google_clicks": funnel[2]}
                      if has_feature(t.business, SCAN_FUNNEL) else None),
        "google_status": conn.status if conn else "not_connected",
        "has_sample_data": bool(has_sample),
    }


@router.get("/analytics/themes")
def analytics_themes(date_from: date | None = None, date_to: date | None = None, location_id: str | None = None,
                     t: Tenant = Depends(feature(INSIGHTS)), db: Session = Depends(get_db)):
    start, end = day_range(date_from, date_to)
    reviews = reviews_in_range(db, t.id, start, end, location_id)
    return {"review_count": len(reviews), "themes": theme_summary(reviews, 3), "terms": top_terms(reviews)}


# --- AI insights -----------------------------------------------------------------------------------------


def _snapshot_out(s: InsightSnapshot) -> dict:
    return {"id": s.id, "date_from": s.date_from, "date_to": s.date_to, "review_count": s.review_count,
            "provider": s.provider, "created_at": s.created_at, **s.data}


@router.post("/insights", status_code=201)
def create_insights(body: RangeIn, t: Tenant = Depends(feature(INSIGHTS)), db: Session = Depends(get_db)):
    rate_limit(f"insights:{t.id}", 10, 3600, "Insights can be generated up to 10 times per hour.")
    start, end = day_range(body.date_from, body.date_to)
    reviews = reviews_in_range(db, t.id, start, end, body.location_id)
    themes, terms = theme_summary(reviews, 3), top_terms(reviews)
    try:
        ai = generate_insights(db, t.business, reviews, themes, terms)
    except AIError as e:
        raise HTTPException(503 if reviews else 400, str(e)) from e
    stats = overview(reviews)
    snap = InsightSnapshot(
        business_id=t.id, date_from=start, date_to=end, review_count=len(reviews), provider=ai.pop("model") or "ai",
        created_by=t.user.id,
        data={"observed": {"average_rating": stats["average_rating"], "sentiment": stats["sentiment"],
                           "sentiment_change": stats["sentiment_change"], "sources": stats["sources"],
                           "themes": themes, "terms": terms},
              "ai": ai,
              "range": {"date_from": str(body.date_from or ""), "date_to": str(body.date_to or "")}})
    db.add(snap)
    db.commit()
    return _snapshot_out(snap)


@router.get("/insights/latest")
def latest_insights(t: Tenant = Depends(feature(INSIGHTS)), db: Session = Depends(get_db)):
    snap = db.scalar(select(InsightSnapshot).where(InsightSnapshot.business_id == t.id)
                     .order_by(InsightSnapshot.created_at.desc()))
    return _snapshot_out(snap) if snap else None


# --- Complaints: 1-3 star reviews customers sent from the QR page ---------------------------------------------


def _complaint_filter(t: Tenant):
    return (Review.business_id == t.id, Review.source == "qr", Review.rating <= 3)


@router.get("/complaints", response_model=Page[ReviewOut])
def list_complaints(status: str | None = Query(None, pattern="^(open|resolved)$"), page: int = Query(1, ge=1),
                    page_size: int = Query(20, ge=1, le=100), t: Tenant = Depends(member()), db: Session = Depends(get_db)):
    stmt = select(Review).where(*_complaint_filter(t))
    if status:
        stmt = stmt.where(Review.resolved_at.is_(None) if status == "open" else Review.resolved_at.is_not(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery()))
    items = db.scalars(stmt.order_by(Review.review_created_at.desc()).offset((page - 1) * page_size).limit(page_size)).all()
    return Page(items=items, total=total, page=page, page_size=page_size)


@router.patch("/complaints/{review_id}", response_model=ReviewOut)
def update_complaint(review_id: str, body: ComplaintUpdate, t: Tenant = Depends(member()), db: Session = Depends(get_db)):
    review = get_owned(db, Review, review_id, t)
    if review.source != "qr" or review.rating > 3:
        raise HTTPException(404, "Complaint not found")
    review.resolved_at = utcnow() if body.resolved else None
    db.commit()
    return review


# --- PDF reports (background jobs) ------------------------------------------------------------------------------


@router.post("/reports", response_model=JobOut, status_code=202)
def create_report(body: RangeIn, background: BackgroundTasks, t: Tenant = Depends(feature(PDF_REPORTS)), db: Session = Depends(get_db)):
    rate_limit(f"report:{t.id}", 20, 3600, "Too many reports requested. Please wait a little.")
    start, end = day_range(body.date_from, body.date_to)
    job = Job(business_id=t.id, kind="report_pdf", created_by=t.user.id, params={
        "date_from": start.isoformat() if start else None, "date_to": end.isoformat() if end else None,
        "location_id": body.location_id, "label_from": str(body.date_from or ""), "label_to": str(body.date_to or "")})
    db.add(job)
    audit(db, "report.requested", business_id=t.id, user_id=t.user.id)
    db.commit()
    background.add_task(run_job, job.id, t.id)
    return job


@router.get("/reports", response_model=list[JobOut])
def list_reports(t: Tenant = Depends(feature(PDF_REPORTS)), db: Session = Depends(get_db)):
    return db.scalars(select(Job).where(Job.business_id == t.id, Job.kind == "report_pdf")
                      .order_by(Job.created_at.desc()).limit(20)).all()


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, t: Tenant = Depends(member()), db: Session = Depends(get_db)):
    return get_owned(db, Job, job_id, t)


@router.get("/reports/{job_id}/download")
def download_report(job_id: str, t: Tenant = Depends(feature(PDF_REPORTS)), db: Session = Depends(get_db)):
    job = db.scalar(select(Job).options(undefer(Job.file_data)).where(Job.id == job_id, Job.business_id == t.id))
    if not job or job.kind != "report_pdf":
        raise HTTPException(404, "Report not found")
    if job.status != "done" or not job.file_data:
        raise HTTPException(409, "Report is not ready yet")
    return Response(job.file_data, media_type="application/pdf",
                    headers={"Content-Disposition": f'attachment; filename="{job.file_name}"'})
