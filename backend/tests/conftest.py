import os

# Must be set before the app (and its engine) is imported. No live Google or paid AI is ever used.
# Default: in-memory SQLite. Set TEST_DATABASE_URL to a Postgres DB owned by a NON-superuser role to run
# the whole suite through the real migrations with row-level security enforced.
PG_URL = os.environ.get("TEST_DATABASE_URL", "")
os.environ.update({
    "ENVIRONMENT": "test",
    "DATABASE_URL": PG_URL or "sqlite://",
    "AI_PROVIDER": "mock",
    "SECRET_KEY": "test-secret-key-test-secret-key-123",
    "GOOGLE_CLIENT_ID": "",
    "GOOGLE_CLIENT_SECRET": "",
    "GOOGLE_PLACES_API_KEY": "",
    "ALLOW_SIGNUP": "true",  # most tests create users via the public sign-up endpoint
})

import pytest  # noqa: E402
from sqlalchemy import text  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.security import limiter  # noqa: E402
from app.services import ai  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def pg_schema():
    if PG_URL:
        from alembic import command
        from alembic.config import Config

        cfg = Config("alembic.ini")
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
    yield


@pytest.fixture(autouse=True)
def fresh_state():
    if not PG_URL:
        Base.metadata.create_all(engine)
    limiter.reset()
    yield
    if PG_URL:
        with engine.begin() as conn:  # TRUNCATE is not subject to RLS (the app role owns the tables)
            conn.execute(text("TRUNCATE " + ", ".join(t.name for t in Base.metadata.sorted_tables) + " CASCADE"))
    else:
        Base.metadata.drop_all(engine)
    ai.get_provider.cache_clear()


def make_client() -> TestClient:
    return TestClient(app, headers={"X-Requested-With": "fetch"})


@pytest.fixture
def client():
    return make_client()


def register(c: TestClient, email="owner@example.com", password="correct-horse-1", name="Owner"):
    r = c.post("/api/v1/auth/register", json={"email": email, "password": password, "name": name})
    assert r.status_code == 201, r.text
    return r.json()


def create_business(c: TestClient, name="Sharma General Store", plan="pro", **extra):
    """Self-signup business. On Pro by default so feature tests see every feature; plan limits are tested in
    test_plans.py with plan="starter" / "growth"."""
    body = {"name": name, "category": "Grocery store", "google_review_url": "https://g.page/r/sharma/review", **extra}
    r = c.post("/api/v1/businesses", json=body)
    assert r.status_code == 201, r.text
    biz = r.json()
    if plan != "starter":
        set_plan(biz["id"], plan)
        biz = c.get(f"/api/v1/businesses/{biz['id']}").json()
    return biz


def set_plan(business_id: str, plan: str) -> None:
    from app.models import Business

    db = system_session()
    try:
        db.get(Business, business_id).plan = plan
        db.commit()
    finally:
        db.close()


@pytest.fixture
def owner(client):
    """Signed-in owner with one business. Returns (client, business, first_link)."""
    register(client)
    biz = create_business(client)
    link = client.get(f"/api/v1/businesses/{biz['id']}/links").json()[0]
    return client, biz, link


@pytest.fixture
def google_configured(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "test-client-id")
    monkeypatch.setattr(s, "google_client_secret", "test-client-secret")
    return s


def system_session():
    """DB session for test assertions, bypassing RLS the same way system tasks do."""
    from app.db import SessionLocal, set_tenant

    db = SessionLocal()
    set_tenant(db, bypass=True)
    return db
