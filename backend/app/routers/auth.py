import logging
import smtplib
import hmac
from datetime import timedelta
from email.message import EmailMessage

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db, utcnow
from app.deps import SESSION_COOKIE, audit, can_sign_in, client_ip, current_user, rate_limit
from app.models import ADMIN_LOGIN, PasswordResetToken, User, UserSession
from app.schemas import ChangePasswordIn, LoginIn, RegisterIn, ResetConfirmIn, ResetRequestIn, UpdateMeIn, UserOut
from app.security import hash_password, hash_token, new_token, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger(__name__)
_DUMMY_HASH = hash_password("timing-equaliser")


def _start_session(db: Session, response: Response, user: User) -> None:
    s = get_settings()
    raw, hashed = new_token()
    db.add(UserSession(user_id=user.id, token_hash=hashed, expires_at=utcnow() + timedelta(days=s.session_days)))
    response.set_cookie(SESSION_COOKIE, raw, max_age=s.session_days * 86400, httponly=True,
                        secure=s.cookie_secure, samesite="lax", path="/")


def _bootstrap_admin(db: Session, username: str, password: str) -> User | None:
    """The platform admin's credentials live in ADMIN_USERNAME / ADMIN_PASSWORD (env), the source of truth."""
    settings = get_settings()
    if not settings.admin_username or not settings.admin_password:
        return None
    if settings.is_production and (settings.admin_password == "admin" or len(settings.admin_password) < 12):
        log.warning("ADMIN_PASSWORD ignored: in production it must be 12+ characters and not 'admin'")
        return None
    if not hmac.compare_digest(username.lower().encode(), settings.admin_username.lower().encode()):
        return None
    if not hmac.compare_digest(password.encode(), settings.admin_password.encode()):
        log.warning("Admin login refused: password does not match ADMIN_PASSWORD")
        return None
    user = db.scalar(select(User).where(User.email == ADMIN_LOGIN))
    if user is None:
        user = User(email=ADMIN_LOGIN, name="Admin", password_hash=hash_password(password))
        db.add(user)
    elif not verify_password(password, user.password_hash):
        user.password_hash = hash_password(password)  # env password was changed
    user.is_admin, user.is_active = True, True
    db.flush()
    return user


@router.post("/register", response_model=UserOut, status_code=201)
def register(body: RegisterIn, request: Request, response: Response, db: Session = Depends(get_db)):
    if not get_settings().allow_signup:
        raise HTTPException(403, "Sign-up is closed. Ask your provider for a login.")
    rate_limit(f"register:{client_ip(request)}", 10, 3600)
    email = body.email.lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists. Try signing in.")
    user = User(email=email, name=body.name.strip(), password_hash=hash_password(body.password))
    db.add(user)
    db.flush()
    _start_session(db, response, user)
    audit(db, "user.registered", user_id=user.id)
    db.commit()
    return user


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    identifier = (body.username or str(body.email)).strip()
    email = identifier.lower()
    rate_limit(f"login:{client_ip(request)}", 20, 900, "Too many sign-in attempts. Please wait 15 minutes.")
    rate_limit(f"login:{identifier.lower()}", 10, 900, "Too many sign-in attempts. Please wait 15 minutes.")
    user = _bootstrap_admin(db, identifier, body.password) or db.scalar(select(User).where(User.email == email))
    if not user:
        verify_password(body.password, _DUMMY_HASH)  # same work either way: no account enumeration by timing
        raise HTTPException(401, "Incorrect email or password")
    if not verify_password(body.password, user.password_hash) or not can_sign_in(user):
        raise HTTPException(401, "Incorrect email or password")
    if user.is_main_admin and not hmac.compare_digest(identifier.lower().encode(), get_settings().admin_username.lower().encode()):
        raise HTTPException(401, "Incorrect email or password")  # main admin: env username/password only
    _start_session(db, response, user)
    audit(db, "user.login", user_id=user.id)
    db.commit()
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = request.cookies.get(SESSION_COOKIE)
    if raw:
        db.execute(delete(UserSession).where(UserSession.token_hash == hash_token(raw)))
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.patch("/me", response_model=UserOut)
def update_me(body: UpdateMeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.name = body.name.strip()
    db.commit()
    return user


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, request: Request, response: Response,
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    # credentials_by stays: whoever knew the old password could be the one changing it.
    user.password_hash = hash_password(body.new_password)
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))  # sign out other devices
    _start_session(db, response, user)
    audit(db, "user.password_changed", user_id=user.id)
    db.commit()


@router.post("/password-reset/request", status_code=202)
def request_reset(body: ResetRequestIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(f"reset:{client_ip(request)}", 5, 3600)
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    if user and user.is_active:
        raw, hashed = new_token()
        db.add(PasswordResetToken(user_id=user.id, token_hash=hashed, expires_at=utcnow() + timedelta(hours=1)))
        db.commit()
        _send_reset_email(user.email, f"{get_settings().public_app_url}/reset-password?token={raw}")
    # Same response whether or not the account exists.
    return {"message": "If an account exists for that email, a reset link has been sent."}


@router.post("/password-reset/confirm", status_code=204)
def confirm_reset(body: ResetConfirmIn, request: Request, db: Session = Depends(get_db)):
    rate_limit(f"reset-confirm:{client_ip(request)}", 10, 3600)
    tok = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(body.token)))
    if not tok or tok.used_at or tok.expires_at < utcnow():
        raise HTTPException(400, "This reset link is invalid or has expired. Please request a new one.")
    user = db.get(User, tok.user_id)
    user.password_hash = hash_password(body.password)
    tok.used_at = utcnow()
    db.execute(delete(UserSession).where(UserSession.user_id == user.id))
    audit(db, "user.password_reset", user_id=user.id)
    db.commit()


def _send_reset_email(to: str, link: str) -> None:
    s = get_settings()
    if not s.smtp_host:
        if s.is_production:
            log.error("SMTP is not configured; password reset email to a user was not sent")
        else:
            log.warning("DEV ONLY - password reset link: %s", link)
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = "Reset your password", s.smtp_from, to
    msg.set_content(f"Use this link to reset your password (valid for 1 hour):\n\n{link}\n\n"
                    "If you didn't request this, you can ignore this email.")
    try:
        with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            if s.smtp_user:
                smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError):
        log.exception("Failed to send password reset email")
