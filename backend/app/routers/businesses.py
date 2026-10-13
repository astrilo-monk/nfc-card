import secrets
import string
from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, set_tenant, utcnow
from app.deps import Tenant, audit, current_user, get_owned, member
from app.models import AIUsage, Business, Location, Membership, ReviewLink, User
from app.schemas import (BusinessCreate, BusinessOut, BusinessUpdate, LinkIn, LinkOut, LinkUpdate, LocationIn,
                         LocationOut, LocationUpdate, MemberIn, MemberOut)
from app.plans import plan_of, plan_summary, require_room
from app.services.ai import usage_today
from app.services.jobs import queue_places_import
from app.services.reports import qr_png, qr_poster_pdf, qr_svg

router = APIRouter(tags=["businesses"])

MAX_LOGO_BYTES = 512 * 1024
_SLUG_ALPHABET = string.ascii_lowercase + string.digits


def business_out(b: Business, role: str | None = None) -> BusinessOut:
    out = BusinessOut.model_validate(b)
    out.role = role
    plan = plan_summary(b.plan if b.plan in ("starter", "growth", "pro") else "starter")
    out.features = plan["features"]
    out.limits = {k: plan[k] for k in ("max_locations", "max_qr_codes", "ai_requests_per_day")}
    if b.logo_updated_at:
        out.logo_url = f"/api/v1/public/businesses/{b.id}/logo?v={int(b.logo_updated_at.timestamp())}"
    return out


def new_slug(db: Session) -> str:
    while True:
        slug = "".join(secrets.choice(_SLUG_ALPHABET) for _ in range(8))
        if not db.scalar(select(ReviewLink.id).where(ReviewLink.slug == slug)):
            return slug


def link_out(link: ReviewLink) -> LinkOut:
    out = LinkOut.model_validate(link)
    out.url = f"{get_settings().public_app_url.rstrip('/')}/r/{link.slug}"
    out.location_name = link.location.name
    out.google_review_url = link.location.google_review_url
    return out


def _not_partner(t: Tenant, message: str) -> None:
    """Partner admins act as owner of every shop; some powers stay with the main admin. Membership changes are among
    them: otherwise a partner could raise a login they control to owner and keep it after a switch-off."""
    if t.user.is_admin and not t.user.is_main_admin:
        raise HTTPException(403, message)


# --- Businesses ------------------------------------------------------------------------------------


@router.get("/businesses", response_model=list[BusinessOut])
def my_businesses(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.is_admin:
        return [business_out(b, "owner") for b in db.scalars(select(Business).order_by(Business.name))]
    rows = db.execute(select(Business, Membership.role).join(Membership, Membership.business_id == Business.id)
                      .where(Membership.user_id == user.id).order_by(Business.created_at)).all()
    return [business_out(b, role) for b, role in rows]


@router.post("/businesses", response_model=BusinessOut, status_code=201)
def create_business(body: BusinessCreate, background: BackgroundTasks, user: User = Depends(current_user),
                    db: Session = Depends(get_db)):
    if not (user.is_admin or get_settings().allow_signup):
        raise HTTPException(403, "Only the administrator can add businesses")
    owned = db.scalar(select(func.count()).select_from(Membership).where(Membership.user_id == user.id, Membership.role == "owner"))
    if owned >= 20:
        raise HTTPException(400, "You can own at most 20 businesses on this plan")
    data = body.model_dump(exclude={"google_review_url"})
    b = Business(**data)
    db.add(b)
    db.flush()
    set_tenant(db, b.id)
    if not (user.is_admin and not user.is_main_admin):  # partners manage every shop as admins, never as owner members
        db.add(Membership(business_id=b.id, user_id=user.id, role="owner"))
    loc = Location(business_id=b.id, name=b.name, address=b.address, google_review_url=body.google_review_url)
    db.add(loc)
    db.flush()
    db.add(ReviewLink(business_id=b.id, location_id=loc.id, slug=new_slug(db), label="Counter QR"))
    queue_places_import(db, background, loc, user.id)
    audit(db, "business.created", business_id=b.id, user_id=user.id)
    db.commit()
    return business_out(b, "owner")


@router.get("/businesses/{business_id}", response_model=BusinessOut)
def get_business(t: Tenant = Depends(member())):
    return business_out(t.business, t.role)


@router.patch("/businesses/{business_id}", response_model=BusinessOut)
def update_business(body: BusinessUpdate, t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    for k, v in changes.items():
        setattr(t.business, k, v)
    audit(db, "business.updated", business_id=t.id, user_id=t.user.id, fields=sorted(changes))
    db.commit()
    return business_out(t.business, t.role)


@router.delete("/businesses/{business_id}", status_code=204)
def delete_business(t: Tenant = Depends(member("owner")), db: Session = Depends(get_db)):
    _not_partner(t, "Only the main admin can delete a business. Pause it instead.")
    db.delete(t.business)
    db.commit()


@router.put("/businesses/{business_id}/logo", response_model=BusinessOut)
async def upload_logo(file: UploadFile = File(...), t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    data = await file.read(MAX_LOGO_BYTES + 1)
    if len(data) > MAX_LOGO_BYTES:
        raise HTTPException(413, "Logo must be 512 KB or smaller")
    # Trust the bytes, not the filename or declared type. SVG is rejected (can carry scripts).
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        ctype = "image/png"
    elif data.startswith(b"\xff\xd8\xff"):
        ctype = "image/jpeg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ctype = "image/webp"
    else:
        raise HTTPException(415, "Logo must be a PNG, JPEG or WebP image")
    t.business.logo, t.business.logo_content_type, t.business.logo_updated_at = data, ctype, utcnow()
    db.commit()
    return business_out(t.business, t.role)


@router.delete("/businesses/{business_id}/logo", response_model=BusinessOut)
def delete_logo(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    t.business.logo = t.business.logo_content_type = t.business.logo_updated_at = None
    db.commit()
    return business_out(t.business, t.role)


@router.get("/businesses/{business_id}/usage")
def ai_usage(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    since = utcnow() - timedelta(days=30)
    rows = db.execute(select(AIUsage.kind, AIUsage.success, func.count(), func.sum(AIUsage.input_tokens), func.sum(AIUsage.output_tokens))
                      .where(AIUsage.business_id == t.id, AIUsage.created_at >= since)
                      .group_by(AIUsage.kind, AIUsage.success)).all()
    return {
        "plan": t.business.plan,
        "today": usage_today(db, t.id),
        "daily_limit": plan_of(t.business)["ai_requests_per_day"],
        "last_30_days": [{"kind": k, "success": s, "requests": n, "input_tokens": i or 0, "output_tokens": o or 0}
                         for k, s, n, i, o in rows],
    }


# --- Team -----------------------------------------------------------------------------------------------


@router.get("/businesses/{business_id}/members", response_model=list[MemberOut])
def list_members(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    ms = db.scalars(select(Membership).where(Membership.business_id == t.id).order_by(Membership.created_at)).all()
    return [MemberOut(user_id=m.user_id, email=m.user.email, name=m.user.name, role=m.role) for m in ms]


@router.post("/businesses/{business_id}/members", response_model=MemberOut, status_code=201)
def add_member(body: MemberIn, t: Tenant = Depends(member("owner")), db: Session = Depends(get_db)):
    _not_partner(t, "Only the main admin can change who has access to a business.")
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if not user:
        raise HTTPException(404, "No account uses that email. Ask them to sign up first, then add them here.")
    m = db.scalar(select(Membership).where(Membership.business_id == t.id, Membership.user_id == user.id))
    if m:
        raise HTTPException(409, "That person is already a member")
    db.add(Membership(business_id=t.id, user_id=user.id, role=body.role))
    audit(db, "member.added", business_id=t.id, user_id=t.user.id, member=user.id, role=body.role)
    db.commit()
    return MemberOut(user_id=user.id, email=user.email, name=user.name, role=body.role)


def _membership(db: Session, t: Tenant, user_id: str) -> Membership:
    m = db.scalar(select(Membership).where(Membership.business_id == t.id, Membership.user_id == user_id))
    if not m:
        raise HTTPException(404, "Member not found")
    return m


def _ensure_other_owner(db: Session, t: Tenant, m: Membership):
    if m.role == "owner":
        owners = db.scalar(select(func.count()).select_from(Membership).where(Membership.business_id == t.id, Membership.role == "owner"))
        if owners <= 1:
            raise HTTPException(400, "A business must keep at least one owner")


@router.patch("/businesses/{business_id}/members/{user_id}", response_model=MemberOut)
def change_role(user_id: str, body: MemberIn, t: Tenant = Depends(member("owner")), db: Session = Depends(get_db)):
    _not_partner(t, "Only the main admin can change who has access to a business.")
    m = _membership(db, t, user_id)
    if body.role != "owner":
        _ensure_other_owner(db, t, m)
    m.role = body.role
    audit(db, "member.role_changed", business_id=t.id, user_id=t.user.id, member=user_id, role=body.role)
    db.commit()
    return MemberOut(user_id=m.user_id, email=m.user.email, name=m.user.name, role=m.role)


@router.delete("/businesses/{business_id}/members/{user_id}", status_code=204)
def remove_member(user_id: str, t: Tenant = Depends(member("owner")), db: Session = Depends(get_db)):
    _not_partner(t, "Only the main admin can change who has access to a business.")
    m = _membership(db, t, user_id)
    _ensure_other_owner(db, t, m)
    db.delete(m)
    audit(db, "member.removed", business_id=t.id, user_id=t.user.id, member=user_id)
    db.commit()


def _count(db: Session, model, business_id: str) -> int:
    return db.scalar(select(func.count()).select_from(model).where(model.business_id == business_id)) or 0


# --- Locations ---------------------------------------------------------------------------------------------


@router.get("/businesses/{business_id}/locations", response_model=list[LocationOut])
def list_locations(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    return db.scalars(select(Location).where(Location.business_id == t.id).order_by(Location.created_at)).all()


@router.post("/businesses/{business_id}/locations", response_model=LocationOut, status_code=201)
def create_location(body: LocationIn, background: BackgroundTasks, t: Tenant = Depends(member("manager")),
                    db: Session = Depends(get_db)):
    require_room(t.business, "max_locations", _count(db, Location, t.id))
    require_room(t.business, "max_qr_codes", _count(db, ReviewLink, t.id))  # a new branch comes with its own QR code
    loc = Location(business_id=t.id, **body.model_dump())
    db.add(loc)
    db.flush()
    db.add(ReviewLink(business_id=t.id, location_id=loc.id, slug=new_slug(db), label=f"{loc.name} QR"))
    queue_places_import(db, background, loc, t.user.id)
    db.commit()
    return loc


@router.patch("/businesses/{business_id}/locations/{location_id}", response_model=LocationOut)
def update_location(location_id: str, body: LocationUpdate, background: BackgroundTasks,
                    t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    loc = get_owned(db, Location, location_id, t)
    old_url = loc.google_review_url
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(loc, k, v)
    if loc.google_review_url != old_url:
        queue_places_import(db, background, loc, t.user.id)
    db.commit()
    return loc


# --- Review links / QR codes ----------------------------------------------------------------------------------


@router.get("/businesses/{business_id}/links", response_model=list[LinkOut])
def list_links(t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    links = db.scalars(select(ReviewLink).where(ReviewLink.business_id == t.id).order_by(ReviewLink.created_at)).all()
    return [link_out(x) for x in links]


@router.post("/businesses/{business_id}/links", response_model=LinkOut, status_code=201)
def create_link(body: LinkIn, t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    get_owned(db, Location, body.location_id, t)
    require_room(t.business, "max_qr_codes", _count(db, ReviewLink, t.id))
    link = ReviewLink(business_id=t.id, location_id=body.location_id, slug=new_slug(db), label=body.label)
    db.add(link)
    db.commit()
    return link_out(link)


@router.patch("/businesses/{business_id}/links/{link_id}", response_model=LinkOut)
def update_link(link_id: str, body: LinkUpdate, t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    link = get_owned(db, ReviewLink, link_id, t)
    for k, v in body.model_dump(exclude_unset=True, exclude_none=True).items():
        setattr(link, k, v)
    db.commit()
    return link_out(link)


@router.get("/businesses/{business_id}/links/{link_id}/qr")
def link_qr(link_id: str, format: str = Query("png", pattern="^(png|svg|pdf)$"),
            t: Tenant = Depends(member("manager")), db: Session = Depends(get_db)):
    link = link_out(get_owned(db, ReviewLink, link_id, t))
    name = f"review-qr-{link.slug}"
    if format == "svg":
        return Response(qr_svg(link.url), media_type="image/svg+xml",
                        headers={"Content-Disposition": f'attachment; filename="{name}.svg"'})
    if format == "pdf":
        return Response(qr_poster_pdf(t.business, link.location_name, link.url), media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}-poster.pdf"'})
    return Response(qr_png(link.url), media_type="image/png",
                    headers={"Content-Disposition": f'inline; filename="{name}.png"'})
