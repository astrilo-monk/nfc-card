"""Platform admin (you): create rented businesses with their client logins, pause them, manage AI keys."""

import secrets

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, set_tenant
from app.deps import audit, require_admin
from app.models import ADMIN_LOGIN, AIKey, Business, Location, Membership, Review, ReviewLink, User, UserSession
from app.plans import GOOGLE_REVIEWS, PLAN_ORDER, has_feature, plan_summary
from app.routers.businesses import new_slug
from app.schemas import (AdminBusinessIn, AdminBusinessOut, AdminBusinessUpdate, AIKeyIn, AIKeyOut, ClientIn, ClientOut,
                         PartnerOut, PartnerUpdate, PasswordIn, RotatedLogin)
from app.security import encrypt, hash_password
from app.services.jobs import queue_places_import

router = APIRouter(prefix="/admin", tags=["admin"])
_PASSWORD_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"  # no look-alike characters


def require_main_admin(admin: User = Depends(require_admin)) -> User:
    """You, not a partner: partner management, AI keys (engineering) and anything irreversible."""
    if not admin.is_main_admin:
        raise HTTPException(403, "Only the main admin can do this")
    return admin


def _clients(db: Session, business_id: str) -> list[ClientOut]:
    rows = db.execute(select(User).join(Membership, Membership.user_id == User.id)
                      .where(Membership.business_id == business_id).order_by(Membership.created_at)).scalars()
    return [ClientOut(user_id=u.id, username=u.email, name=u.name) for u in rows]


def _out(db: Session, b: Business) -> AdminBusinessOut:
    count = lambda *w: db.scalar(select(func.count()).select_from(Review).where(Review.business_id == b.id, *w)) or 0  # noqa: E731
    link = db.scalar(select(ReviewLink).where(ReviewLink.business_id == b.id).order_by(ReviewLink.created_at))
    return AdminBusinessOut(
        id=b.id, name=b.name, category=b.category, is_paused=b.is_paused, plan=b.plan, created_at=b.created_at,
        review_count=count(), open_complaints=count(Review.source == "qr", Review.rating <= 3, Review.resolved_at.is_(None)),
        clients=_clients(db, b.id),
        ai_keys=db.scalar(select(func.count()).select_from(AIKey).where(AIKey.business_id == b.id)) or 0,
        qr_url=f"{get_settings().public_app_url}/r/{link.slug}" if link else "",
    )


def _business(db: Session, business_id: str) -> Business:
    b = db.get(Business, business_id)
    if not b:
        raise HTTPException(404, "Business not found")
    return b


def _new_user(db: Session, username: str, password: str, name: str, by: User, is_admin: bool = False) -> User:
    if username.lower() in (ADMIN_LOGIN, get_settings().admin_username.lower()):
        raise HTTPException(409, "That username is reserved")
    if db.scalar(select(User).where(User.email == username)):
        raise HTTPException(409, f"The username “{username}” is already taken")
    user = User(email=username, name=name or username, password_hash=hash_password(password), is_admin=is_admin,
                credentials_by=by.id)
    db.add(user)
    db.flush()
    return user


def _new_client(db: Session, business_id: str, username: str, password: str, name: str, by: User) -> User:
    user = _new_user(db, username, password, name, by)
    db.add(Membership(business_id=business_id, user_id=user.id, role="viewer"))  # clients: read-only dashboard
    return user


@router.get("/businesses", response_model=list[AdminBusinessOut])
def list_businesses(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [_out(db, b) for b in db.scalars(select(Business).order_by(Business.created_at.desc()))]


@router.post("/businesses", response_model=AdminBusinessOut, status_code=201)
def create_business(body: AdminBusinessIn, background: BackgroundTasks, admin: User = Depends(require_admin),
                    db: Session = Depends(get_db)):
    b = Business(name=body.name, category=body.category, phone=body.phone, address=body.address,
                 default_language=body.default_language, plan=body.plan)
    db.add(b)
    db.flush()
    loc = Location(business_id=b.id, name=b.name, address=b.address, google_review_url=body.google_review_url)
    db.add(loc)
    db.flush()
    db.add(ReviewLink(business_id=b.id, location_id=loc.id, slug=new_slug(db), label="Counter QR"))
    _new_client(db, b.id, body.client_username, body.client_password, body.name, admin)
    queue_places_import(db, background, loc, admin.id)
    audit(db, "admin.business_created", business_id=b.id, user_id=admin.id)
    db.commit()
    return _out(db, b)


@router.get("/plans")
def list_plans(admin: User = Depends(require_admin)):
    return [plan_summary(p) for p in PLAN_ORDER]


@router.patch("/businesses/{business_id}", response_model=AdminBusinessOut)
def update_business(business_id: str, body: AdminBusinessUpdate, background: BackgroundTasks,
                    admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    """Pause/resume and plan changes. Both kinds of admin can do this; shop logins can't reach /admin at all."""
    b = _business(db, business_id)
    had_google = has_feature(b, GOOGLE_REVIEWS)
    changes = body.model_dump(exclude_none=True)
    if "plan" in changes and changes["plan"] != b.plan:
        changes["previous_plan"] = b.plan
    for k, v in body.model_dump(exclude_none=True).items():
        setattr(b, k, v)
    audit(db, "admin.business_updated", business_id=b.id, user_id=admin.id, **changes)
    if not had_google and has_feature(b, GOOGLE_REVIEWS):  # just upgraded: load existing Google reviews now
        set_tenant(db, b.id)
        for loc in db.scalars(select(Location).where(Location.business_id == b.id)):
            queue_places_import(db, background, loc, admin.id)
    db.commit()
    return _out(db, b)


# --- Client logins ----------------------------------------------------------------------------------------


@router.post("/businesses/{business_id}/clients", response_model=ClientOut, status_code=201)
def add_client(business_id: str, body: ClientIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    _business(db, business_id)
    user = _new_client(db, business_id, body.username, body.password, body.name, admin)
    db.commit()
    return ClientOut(user_id=user.id, username=user.email, name=user.name)


def _client(db: Session, business_id: str, user_id: str) -> User:
    user = db.get(User, user_id)
    # Admin logins are never shop logins, even if added as a member: no password reset or removal through here.
    if not user or user.is_admin or not db.scalar(select(Membership).where(Membership.business_id == business_id,
                                                                          Membership.user_id == user_id)):
        raise HTTPException(404, "Client not found")
    return user


@router.put("/businesses/{business_id}/clients/{user_id}/password", status_code=204)
def reset_password(business_id: str, user_id: str, body: PasswordIn, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    user = _client(db, business_id, user_id)
    user.password_hash, user.credentials_by = hash_password(body.password), admin.id
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # sign them out everywhere
    db.commit()


@router.delete("/businesses/{business_id}/clients/{user_id}", status_code=204)
def remove_client(business_id: str, user_id: str, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    db.delete(_client(db, business_id, user_id))  # cascades membership + sessions
    db.commit()


# --- Per-business AI keys (tried in order, then the server default) -------------------------------------------


@router.get("/businesses/{business_id}/ai-keys", response_model=list[AIKeyOut])
def list_keys(business_id: str, admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    return db.scalars(select(AIKey).where(AIKey.business_id == business_id).order_by(AIKey.priority, AIKey.created_at)).all()


@router.post("/businesses/{business_id}/ai-keys", response_model=AIKeyOut, status_code=201)
def add_key(business_id: str, body: AIKeyIn, admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    _business(db, business_id)
    if body.provider == "openai_compatible" and not body.base_url:
        raise HTTPException(422, "Base URL is required for an OpenAI-compatible provider")
    set_tenant(db, business_id)
    last = db.scalar(select(func.max(AIKey.priority)).where(AIKey.business_id == business_id))
    key = AIKey(business_id=business_id, provider=body.provider, model=body.model.strip(), base_url=body.base_url,
                label=body.label or body.provider, api_key_enc=encrypt(body.api_key.strip()),
                key_hint=body.api_key.strip()[-4:], priority=(last or 0) + 1)
    db.add(key)
    audit(db, "admin.ai_key_added", business_id=business_id, user_id=admin.id, provider=body.provider)
    db.commit()
    return key


@router.delete("/businesses/{business_id}/ai-keys/{key_id}", status_code=204)
def delete_key(business_id: str, key_id: str, admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    key = db.get(AIKey, key_id)
    if not key or key.business_id != business_id:
        raise HTTPException(404, "Key not found")
    db.delete(key)
    db.commit()


# --- Partner admins: full admin access, but only the main admin can add them or switch them off -----------------


def _partner(db: Session, user_id: str) -> User:
    user = db.get(User, user_id)
    if not user or not user.is_admin or user.is_main_admin:
        raise HTTPException(404, "Partner not found")
    return user


def _known_logins(db: Session, partner: User) -> list[User]:
    # No recorded setter (logins from before tracking): any partner may know it, so it shows for every partner.
    return db.scalars(select(User).where(or_(User.credentials_by == partner.id, User.credentials_by.is_(None)), ~User.is_admin)
                      .order_by(User.email)).all()


def _partner_out(db: Session, p: User) -> PartnerOut:
    out = PartnerOut.model_validate(p)
    out.blocked_by_setting = get_settings().partners_disabled
    out.known_logins = [u.email for u in _known_logins(db, p)]
    return out


@router.get("/partners", response_model=list[PartnerOut])
def list_partners(admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    partners = db.scalars(select(User).where(User.is_admin, User.email != ADMIN_LOGIN).order_by(User.created_at))
    return [_partner_out(db, p) for p in partners]


@router.post("/partners", response_model=PartnerOut, status_code=201)
def add_partner(body: ClientIn, admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    user = _new_user(db, body.username, body.password, body.name, admin, is_admin=True)
    audit(db, "admin.partner_added", user_id=admin.id, partner=user.email)
    db.commit()
    return _partner_out(db, user)


@router.patch("/partners/{user_id}", response_model=PartnerOut)
def switch_partner(user_id: str, body: PartnerUpdate, admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    """The kill switch: off blocks sign-in and ends every open session immediately."""
    user = _partner(db, user_id)
    user.is_active = body.is_active
    if not body.is_active:
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    audit(db, "admin.partner_enabled" if body.is_active else "admin.partner_disabled", user_id=admin.id, partner=user.email)
    db.commit()
    return _partner_out(db, user)


@router.put("/partners/{user_id}/password", status_code=204)
def reset_partner_password(user_id: str, body: PasswordIn, admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    user = _partner(db, user_id)
    user.password_hash, user.credentials_by = hash_password(body.password), admin.id
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    db.commit()


@router.post("/partners/{user_id}/logins/reset", response_model=list[RotatedLogin])
def rotate_known_logins(user_id: str, admin: User = Depends(require_main_admin), db: Session = Depends(get_db)):
    """New passwords for every shop login this partner knows the password of. Shown once: send them to the owners."""
    partner = _partner(db, user_id)
    out = []
    for user in _known_logins(db, partner):
        password = "".join(secrets.choice(_PASSWORD_ALPHABET) for _ in range(12))
        user.password_hash, user.credentials_by = hash_password(password), admin.id
        db.execute(delete(UserSession).where(UserSession.user_id == user.id))
        names = db.scalars(select(Business.name).join(Membership, Membership.business_id == Business.id)
                           .where(Membership.user_id == user.id).order_by(Business.name)).all()
        out.append(RotatedLogin(username=user.email, password=password, businesses=list(names)))
    audit(db, "admin.partner_logins_rotated", user_id=admin.id, partner=partner.email, count=len(out))
    db.commit()
    return out
