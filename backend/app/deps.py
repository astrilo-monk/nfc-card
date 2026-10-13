"""Request dependencies: authentication, tenant authorization, rate limits."""

from dataclasses import dataclass
from typing import TypeVar

from fastapi import Depends, HTTPException, Path, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, set_tenant, utcnow
from app.models import AuditEvent, Business, Membership, User, UserSession
from app.plans import require_feature
from app.security import hash_token, limiter

SESSION_COOKIE = "session"
ROLE_RANK = {"viewer": 1, "manager": 2, "owner": 3}
T = TypeVar("T")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw:
        raise HTTPException(401, "Not signed in")
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == hash_token(raw)))
    if not sess or sess.expires_at < utcnow():
        raise HTTPException(401, "Session expired, please sign in again")
    user = db.get(User, sess.user_id)
    if not user or not can_sign_in(user):
        raise HTTPException(401, "Not signed in")
    return user


def can_sign_in(user: User) -> bool:
    if user.is_admin and not user.is_main_admin and get_settings().partners_disabled:
        return False
    return user.is_active


@dataclass
class Tenant:
    business: Business
    user: User
    role: str

    @property
    def id(self) -> str:
        return self.business.id


def member(min_role: str = "viewer"):
    """Resolve {business_id} from the path, verify the caller's membership and role, and scope
    the DB session (Postgres RLS) to that business. Non-members get 404, not 403, so business
    IDs cannot be probed."""

    def dep(
        business_id: str = Path(...),
        user: User = Depends(current_user),
        db: Session = Depends(get_db),
    ) -> Tenant:
        business = db.get(Business, business_id)
        if business is None:
            raise HTTPException(404, "Business not found")
        if user.is_admin:  # the platform admin manages every business
            set_tenant(db, business_id)
            return Tenant(business=business, user=user, role="owner")
        m = db.scalar(select(Membership).where(Membership.business_id == business_id, Membership.user_id == user.id))
        if not m:
            raise HTTPException(404, "Business not found")
        if business.is_paused:
            raise HTTPException(403, "This account is paused. Please contact your provider.")
        if ROLE_RANK[m.role] < ROLE_RANK[min_role]:
            raise HTTPException(403, f"This action needs the {min_role} role")
        set_tenant(db, business_id)
        return Tenant(business=business, user=user, role=m.role)

    return dep


def feature(name: str, min_role: str = "viewer"):
    """member(min_role), plus: the business's plan must include this feature (see app/plans.py)."""
    inner = member(min_role)

    def dep(t: Tenant = Depends(inner)) -> Tenant:
        require_feature(t.business, name)
        return t

    return dep


def require_admin(user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
    if not user.is_admin:
        raise HTTPException(404, "Not found")
    set_tenant(db, bypass=True)  # admin screens list across businesses
    return user


def get_owned(db: Session, model: type[T], obj_id: str, tenant: Tenant) -> T:
    """Fetch a tenant-owned row by id, 404 if it belongs to anyone else."""
    obj = db.get(model, obj_id)
    if obj is None or obj.business_id != tenant.id:
        raise HTTPException(404, f"{model.__name__} not found")
    return obj


def client_ip(request: Request) -> str:
    # Run uvicorn with --proxy-headers --forwarded-allow-ips=<proxy> behind a proxy so this is the real client.
    return request.client.host if request.client else "unknown"


def rate_limit(key: str, limit: int, window_seconds: int, message: str = "Too many requests, please wait a moment"):
    if not limiter.hit(key, limit, window_seconds):
        raise HTTPException(429, message)


def audit(db: Session, action: str, *, business_id: str | None = None, user_id: str | None = None, **details):
    db.add(AuditEvent(business_id=business_id, user_id=user_id, action=action, details=details))
