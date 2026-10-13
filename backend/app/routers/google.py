import logging
from urllib.parse import urlencode

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, set_tenant
from app.deps import Tenant, audit, current_user, feature, get_owned, member
from app.plans import GOOGLE_REVIEWS
from app.models import GoogleConnection, Job, Location, Membership, User
from app.schemas import GoogleLinkIn, JobOut, LocationOut
from app.security import sign_state, verify_state
from app.services import google_api
from app.services.jobs import run_job

router = APIRouter(tags=["google"])
log = logging.getLogger(__name__)


def _require_configured():
    if not get_settings().google_configured:
        raise HTTPException(503, "Google integration is not configured on this server (GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET). "
                                 "You can still add your Google review link manually and import reviews from CSV.")


def _connection(db: Session, t: Tenant) -> GoogleConnection:
    conn = db.scalar(select(GoogleConnection).where(GoogleConnection.business_id == t.id))
    if not conn:
        raise HTTPException(409, "Google Business Profile is not connected")
    return conn


@router.get("/businesses/{business_id}/google")
def google_status(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    conn = db.scalar(select(GoogleConnection).where(GoogleConnection.business_id == t.id))
    linked = db.scalars(select(Location).where(Location.business_id == t.id, Location.google_location_name.is_not(None))).all()
    return {
        "configured": get_settings().google_configured,
        "status": conn.status if conn else "not_connected",
        "google_email": conn.google_email if conn else None,
        "last_error": conn.last_error if conn else None,
        "linked_locations": [LocationOut.model_validate(x).model_dump(mode="json") for x in linked],
    }


@router.post("/businesses/{business_id}/google/connect")
def google_connect(t: Tenant = Depends(feature(GOOGLE_REVIEWS, "owner"))):
    _require_configured()
    state = sign_state({"b": t.id, "u": t.user.id})
    return {"auth_url": google_api.authorization_url(state)}


@router.get("/google/callback", include_in_schema=False)
def google_callback(request: Request, state: str = "", code: str = "", error: str = "",
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    app_url = get_settings().public_app_url.rstrip("/")
    payload = verify_state(state)
    if not payload or payload.get("u") != user.id:
        raise HTTPException(400, "Invalid or expired Google sign-in state. Please start the connection again.")
    business_id = payload["b"]
    back = f"{app_url}/app/b/{business_id}/settings?tab=google&"
    m = db.scalar(select(Membership).where(Membership.business_id == business_id, Membership.user_id == user.id))
    if not m or m.role != "owner":
        raise HTTPException(403, "Only the business owner can connect Google")
    if error or not code:
        return RedirectResponse(back + urlencode({"google": "cancelled"}), 303)
    set_tenant(db, business_id)
    try:
        google_api.exchange_code(db, business_id, user.id, code)
    except google_api.GoogleError as e:
        db.rollback()
        return RedirectResponse(back + urlencode({"google": "error", "message": str(e)}), 303)
    audit(db, "google.connected", business_id=business_id, user_id=user.id)
    db.commit()
    return RedirectResponse(back + urlencode({"google": "connected"}), 303)


@router.delete("/businesses/{business_id}/google", status_code=204)
def google_disconnect(t: Tenant = Depends(member("owner")), db: Session = Depends(get_db)):
    conn = _connection(db, t)
    google_api.revoke(conn)
    db.delete(conn)
    audit(db, "google.disconnected", business_id=t.id, user_id=t.user.id)
    db.commit()


@router.get("/businesses/{business_id}/google/locations")
def google_locations(t: Tenant = Depends(feature(GOOGLE_REVIEWS, "manager")), db: Session = Depends(get_db)):
    _require_configured()
    conn = _connection(db, t)
    try:
        return google_api.list_locations(db, conn)
    except google_api.GoogleAuthRevoked as e:
        raise HTTPException(409, str(e)) from e
    except google_api.GoogleError as e:
        raise HTTPException(502, str(e)) from e


@router.post("/businesses/{business_id}/locations/{location_id}/google", response_model=LocationOut)
def link_google_location(location_id: str, body: GoogleLinkIn, t: Tenant = Depends(feature(GOOGLE_REVIEWS, "manager")), db: Session = Depends(get_db)):
    loc = get_owned(db, Location, location_id, t)
    clash = db.scalar(select(Location).where(Location.business_id == t.id, Location.google_location_name == body.location_name,
                                             Location.id != loc.id))
    if clash:
        raise HTTPException(409, f"That Google location is already linked to “{clash.name}”")
    loc.google_account_name, loc.google_location_name = body.account_name, body.location_name
    if body.review_url and not loc.google_review_url:
        loc.google_review_url = body.review_url
    db.commit()
    return loc


@router.delete("/businesses/{business_id}/locations/{location_id}/google", response_model=LocationOut)
def unlink_google_location(location_id: str, t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    loc = get_owned(db, Location, location_id, t)
    loc.google_account_name = loc.google_location_name = None
    db.commit()
    return loc


@router.post("/businesses/{business_id}/google/sync", response_model=JobOut, status_code=202)
def google_sync(background: BackgroundTasks, t: Tenant = Depends(feature(GOOGLE_REVIEWS, "manager")), db: Session = Depends(get_db)):
    _require_configured()
    conn = _connection(db, t)
    if conn.status == "revoked":
        raise HTTPException(409, "Google access was revoked or expired. Please reconnect your Google account.")
    running = db.scalar(select(Job).where(Job.business_id == t.id, Job.kind == "google_sync", Job.status.in_(("pending", "running"))))
    if running:
        return running
    job = Job(business_id=t.id, kind="google_sync", created_by=t.user.id)
    db.add(job)
    db.commit()
    background.add_task(run_job, job.id, t.id)
    return job
