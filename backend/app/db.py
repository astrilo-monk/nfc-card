import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy.types import TypeDecorator

from app.config import get_settings


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid.uuid4().hex


class UTCDateTime(TypeDecorator):
    """Always hands back timezone-aware UTC datetimes (SQLite drops tzinfo)."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            if value.tzinfo is None:
                value = value.replace(tzinfo=timezone.utc)
            value = value.astimezone(timezone.utc)
        return value

    def process_result_value(self, value, dialect):
        if value is not None and value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value


class Base(DeclarativeBase):
    pass


def make_engine(url: str):
    if url.startswith("sqlite"):
        kwargs = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url == "sqlite://":
            kwargs["poolclass"] = StaticPool
        eng = create_engine(url, **kwargs)

        @event.listens_for(eng, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        return eng
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


engine = make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)


# --- Postgres row-level security -------------------------------------------------
# Tenant tables carry RLS policies (see the initial migration) that only expose rows whose
# business_id matches the transaction-local setting app.business_id. The session remembers
# its tenant in session.info and re-applies it at the start of every transaction.

_RLS_SQL = text(
    "SELECT set_config('app.business_id', :b, true), set_config('app.bypass_rls', :x, true)"
)


def _rls_params(session: Session) -> dict:
    return {
        "b": session.info.get("business_id") or "",
        "x": "on" if session.info.get("bypass_rls") else "off",
    }


@event.listens_for(Session, "after_begin")
def _apply_rls(session, transaction, connection):
    if connection.dialect.name == "postgresql":
        connection.execute(_RLS_SQL, _rls_params(session))


def set_tenant(session: Session, business_id: str | None = None, *, bypass: bool = False) -> None:
    """Scope this session to one business (or, for system tasks, bypass RLS)."""
    session.info["business_id"] = business_id
    session.info["bypass_rls"] = bypass
    if session.in_transaction() and session.get_bind().dialect.name == "postgresql":
        session.execute(_RLS_SQL, _rls_params(session))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
