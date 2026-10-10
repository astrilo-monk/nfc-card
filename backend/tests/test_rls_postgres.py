"""Database-layer tenant isolation (Postgres row-level security). Runs only with TEST_DATABASE_URL."""

import pytest
from sqlalchemy import func, select, text

from app.db import SessionLocal, set_tenant
from app.models import Review
from tests.conftest import PG_URL, create_business, make_client, register

pytestmark = pytest.mark.skipif(not PG_URL, reason="needs TEST_DATABASE_URL (Postgres)")


def _two_businesses():
    a, b = make_client(), make_client()
    register(a, "a@example.com")
    register(b, "b@example.com")
    ba, bb = create_business(a, "Shop A"), create_business(b, "Shop B")
    a.post(f"/api/v1/businesses/{ba['id']}/reviews/sample")
    b.post(f"/api/v1/businesses/{bb['id']}/reviews/sample")
    return ba["id"], bb["id"]


def test_app_role_is_not_superuser():
    with SessionLocal() as db:
        row = db.execute(text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")).one()
    assert row == (False, False), "connect as a non-superuser without BYPASSRLS or RLS is not enforced"


def test_unscoped_session_sees_no_tenant_rows():
    _two_businesses()
    with SessionLocal() as db:
        assert db.scalar(select(func.count()).select_from(Review)) == 0


def test_scoped_session_only_sees_own_rows_even_without_where_clause():
    a, b = _two_businesses()
    with SessionLocal() as db:
        set_tenant(db, a)
        owners = {r.business_id for r in db.scalars(select(Review))}  # deliberately no business filter
        assert owners == {a}


def test_cannot_insert_rows_for_another_tenant():
    a, b = _two_businesses()
    with SessionLocal() as db:
        set_tenant(db, a)
        with pytest.raises(Exception, match="row-level security"):
            db.execute(text(
                "INSERT INTO ai_usage (id, business_id, kind, provider, model, input_tokens, output_tokens, success, created_at) "
                "VALUES ('x', :b, 'k', 'p', '', 0, 0, true, now())"), {"b": b})


def test_cannot_move_rows_to_another_tenant():
    a, b = _two_businesses()
    with SessionLocal() as db:
        set_tenant(db, a)
        with pytest.raises(Exception, match="row-level security"):
            db.execute(text("UPDATE reviews SET business_id = :b"), {"b": b})
