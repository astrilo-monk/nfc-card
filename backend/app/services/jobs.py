"""Background work (PDF reports, Google sync) and retention cleanup.

ponytail: jobs run in-process via FastAPI BackgroundTasks and are recorded in the jobs table;
move to a real queue (arq/RQ + Redis) when syncs get long or you run several API instances.
"""

import logging
from datetime import datetime, timedelta

from sqlalchemy import delete, exists, select, update
from sqlalchemy.orm import aliased

from app import db as dbmod
from app.config import get_settings
from app.db import set_tenant, utcnow
from app.models import (AIDraft, AIUsage, AuditEvent, Business, GoogleConnection, InsightSnapshot, Job, Location,
                        PasswordResetToken, UserSession)
from app.plans import GOOGLE_REVIEWS, has_feature
from app.services import google_api
from app.services.reports import build_report_pdf
from app.services.stats import reviews_in_range

log = logging.getLogger(__name__)


def _parse(v: str | None) -> datetime | None:
    return datetime.fromisoformat(v) if v else None


def run_job(job_id: str, business_id: str) -> None:
    db = dbmod.SessionLocal()
    set_tenant(db, business_id)
    try:
        job = db.get(Job, job_id)
        if job is None or job.business_id != business_id:
            return
        job.status = "running"
        db.commit()
        try:
            if job.kind == "report_pdf":
                _report(db, job)
            elif job.kind == "google_sync":
                _sync(db, job)
            elif job.kind == "places_import":
                loc = db.get(Location, job.params["location_id"])
                if loc is None or loc.business_id != business_id:
                    raise google_api.GoogleError("Location not found.")
                job.result = google_api.import_place_reviews(db, loc)
            job.status = "done"
        except google_api.GoogleError as e:
            db.rollback()
            job.status, job.error = "failed", str(e)[:500]
        except Exception:
            db.rollback()
            log.exception("Job %s (%s) failed", job_id, job.kind)
            job.status, job.error = "failed", "Unexpected error while processing. Please try again."
        job.finished_at = utcnow()
        db.commit()
    finally:
        db.close()


def queue_places_import(db, background, loc: Location, user_id: str | None) -> None:
    """Pull existing Google reviews for a just-saved review link. Commit before the response is sent."""
    if not (get_settings().google_places_api_key and loc.google_review_url) or loc.google_location_name:
        return  # off, no link, or Business Profile sync already brings the full history
    if not has_feature(db.get(Business, loc.business_id), GOOGLE_REVIEWS):
        return  # Google reviews in the dashboard are a Growth feature
    job = Job(business_id=loc.business_id, kind="places_import", params={"location_id": loc.id}, created_by=user_id)
    db.add(job)
    db.flush()
    background.add_task(run_job, job.id, loc.business_id)


def _report(db, job: Job) -> None:
    p = job.params
    date_from, date_to = _parse(p.get("date_from")), _parse(p.get("date_to"))
    business = db.get(Business, job.business_id)
    reviews = reviews_in_range(db, job.business_id, date_from, date_to, p.get("location_id"))
    snap = db.scalar(select(InsightSnapshot).where(
        InsightSnapshot.business_id == job.business_id,
        InsightSnapshot.date_from.is_not_distinct_from(date_from),
        InsightSnapshot.date_to.is_not_distinct_from(date_to),
    ).order_by(InsightSnapshot.created_at.desc()))
    insight = dict(snap.data["ai"], generated_at=snap.created_at.isoformat()) if snap and snap.data.get("ai") else None
    conn = db.scalar(select(GoogleConnection).where(GoogleConnection.business_id == job.business_id))
    pdf = build_report_pdf(business, reviews, date_from, date_to, insight, bool(conn and conn.status == "active"))
    job.file_data = pdf
    job.file_name = f"review-report-{utcnow():%Y%m%d-%H%M}.pdf"
    job.result = {"review_count": len(reviews), "bytes": len(pdf)}


def _sync(db, job: Job) -> None:
    conn = db.scalar(select(GoogleConnection).where(GoogleConnection.business_id == job.business_id))
    if conn is None:
        raise google_api.GoogleError("Google Business Profile is not connected.")
    locations = db.scalars(select(Location).where(
        Location.business_id == job.business_id, Location.google_location_name.is_not(None))).all()
    if not locations:
        raise google_api.GoogleError("No location is linked to a Google Business Profile location yet.")
    totals = {"created": 0, "updated": 0, "unchanged": 0, "locations": 0}
    for loc in locations:
        for k, v in google_api.sync_location(db, conn, loc).items():
            totals[k] += v
        totals["locations"] += 1
    job.result = totals


def mark_interrupted_jobs() -> None:
    """On startup, jobs left 'running' by a previous process can never finish."""
    db = dbmod.SessionLocal()
    set_tenant(db, bypass=True)
    try:
        db.execute(update(Job).where(Job.status.in_(("pending", "running")))
                   .values(status="failed", error="Interrupted by a server restart. Please try again.", finished_at=utcnow()))
        db.commit()
    finally:
        db.close()


def purge_expired() -> dict:
    """Apply retention rules. Safe to run repeatedly (startup + daily cron: python -m app.tasks purge)."""
    s = get_settings()
    now = utcnow()
    newer = aliased(InsightSnapshot)  # the Insights page shows each shop's latest snapshot, however old
    db = dbmod.SessionLocal()
    set_tenant(db, bypass=True)
    try:
        out = {
            "drafts": db.execute(delete(AIDraft).where(AIDraft.created_at < now - timedelta(days=s.draft_retention_days))).rowcount,
            "reports": db.execute(delete(Job).where(Job.created_at < now - timedelta(days=s.report_retention_days))).rowcount,
            "sessions": db.execute(delete(UserSession).where(UserSession.expires_at < now)).rowcount,
            "reset_tokens": db.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at < now)).rowcount,
            "ai_usage": db.execute(delete(AIUsage).where(AIUsage.created_at < now - timedelta(days=s.usage_retention_days))).rowcount,
            "audit": db.execute(delete(AuditEvent).where(AuditEvent.created_at < now - timedelta(days=s.audit_retention_days))).rowcount,
            "insights": db.execute(delete(InsightSnapshot).where(
                InsightSnapshot.created_at < now - timedelta(days=s.usage_retention_days),
                exists().where(newer.business_id == InsightSnapshot.business_id, newer.created_at > InsightSnapshot.created_at),
            )).rowcount,
        }
        db.commit()
        return out
    finally:
        db.close()
