"""A user from Business A must never read or change Business B's data by swapping identifiers."""

import pytest

from tests.conftest import create_business, make_client, register, system_session


@pytest.fixture
def two_tenants():
    a, b = make_client(), make_client()
    register(a, "a@example.com")
    register(b, "b@example.com")
    biz_a = create_business(a, "Shop A")
    biz_b = create_business(b, "Shop B")
    a.post(f"/api/v1/businesses/{biz_a['id']}/reviews/sample")
    b.post(f"/api/v1/businesses/{biz_b['id']}/reviews/sample")
    return a, biz_a, b, biz_b


def _ids(c, biz):
    bid = biz["id"]
    review = c.get(f"/api/v1/businesses/{bid}/reviews").json()["items"][0]
    resp = c.post(f"/api/v1/businesses/{bid}/reviews/{review['id']}/responses", json={"text": "Thanks!"}).json()
    link = c.get(f"/api/v1/businesses/{bid}/links").json()[0]
    loc = c.get(f"/api/v1/businesses/{bid}/locations").json()[0]
    job = c.post(f"/api/v1/businesses/{bid}/reports", json={}).json()
    return {"review": review["id"], "response": resp["id"], "link": link["id"], "location": loc["id"], "job": job["id"]}


def test_outsider_gets_404_on_every_business_endpoint(two_tenants):
    a, biz_a, b, biz_b = two_tenants
    ids = _ids(a, biz_a)
    A = f"/api/v1/businesses/{biz_a['id']}"
    probes = [
        ("GET", A, None), ("PATCH", A, {"name": "pwned"}), ("DELETE", A, None),
        ("GET", f"{A}/reviews", None), ("GET", f"{A}/reviews/{ids['review']}", None),
        ("GET", f"{A}/reviews/export.csv", None),
        ("POST", f"{A}/reviews/{ids['review']}/responses", {"text": "x"}),
        ("POST", f"{A}/reviews/{ids['review']}/responses/generate", {}),
        ("PATCH", f"{A}/responses/{ids['response']}", {"text": "x"}),
        ("POST", f"{A}/responses/{ids['response']}/publish", None),
        ("GET", f"{A}/links", None), ("GET", f"{A}/links/{ids['link']}/qr", None),
        ("PATCH", f"{A}/links/{ids['link']}", {"is_active": False}),
        ("GET", f"{A}/locations", None), ("PATCH", f"{A}/locations/{ids['location']}", {"name": "x"}),
        ("GET", f"{A}/analytics/overview", None), ("GET", f"{A}/analytics/themes", None),
        ("POST", f"{A}/insights", {}), ("GET", f"{A}/insights/latest", None),
        ("GET", f"{A}/feedback", None), ("GET", f"{A}/reports", None), ("POST", f"{A}/reports", {}),
        ("GET", f"{A}/jobs/{ids['job']}", None), ("GET", f"{A}/reports/{ids['job']}/download", None),
        ("GET", f"{A}/members", None), ("POST", f"{A}/members", {"email": "b@example.com", "role": "owner"}),
        ("GET", f"{A}/usage", None), ("GET", f"{A}/google", None),
        ("POST", f"{A}/reviews/sample", None), ("DELETE", f"{A}/reviews/sample", None),
    ]
    for method, url, body in probes:
        r = b.request(method, url, json=body)
        assert r.status_code == 404, f"{method} {url} -> {r.status_code}"
    # A's data is untouched.
    assert a.get(A).json()["name"] == "Shop A"
    assert a.get(f"{A}/reviews").json()["total"] > 0


def test_cannot_reach_other_tenants_objects_through_own_business(two_tenants):
    """Using your own business id but another tenant's object ids must also fail."""
    a, biz_a, b, biz_b = two_tenants
    ids = _ids(a, biz_a)
    B = f"/api/v1/businesses/{biz_b['id']}"
    assert b.get(f"{B}/reviews/{ids['review']}").status_code == 404
    assert b.patch(f"{B}/responses/{ids['response']}", json={"text": "x"}).status_code == 404
    assert b.get(f"{B}/links/{ids['link']}/qr").status_code == 404
    assert b.patch(f"{B}/locations/{ids['location']}", json={"name": "x"}).status_code == 404
    assert b.post(f"{B}/links", json={"location_id": ids["location"], "label": "steal"}).status_code == 404
    assert b.get(f"{B}/jobs/{ids['job']}").status_code == 404
    assert b.get(f"{B}/reports/{ids['job']}/download").status_code == 404
    # Listing only ever shows own data.
    assert {r["id"] for r in b.get(f"{B}/reviews?page_size=100").json()["items"]}.isdisjoint({ids["review"]})
    assert [x["name"] for x in b.get("/api/v1/businesses").json()] == ["Shop B"]


def test_roles_are_enforced(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    viewer, manager = make_client(), make_client()
    register(viewer, "viewer@example.com")
    register(manager, "manager@example.com")
    assert c.post(f"{B}/members", json={"email": "viewer@example.com", "role": "viewer"}).status_code == 201
    assert c.post(f"{B}/members", json={"email": "manager@example.com", "role": "manager"}).status_code == 201
    c.post(f"{B}/reviews/sample")
    review_id = c.get(f"{B}/reviews").json()["items"][0]["id"]

    # Viewer: read-only
    assert viewer.get(f"{B}/reviews").status_code == 200
    assert viewer.patch(B, json={"name": "x"}).status_code == 403
    assert viewer.post(f"{B}/reviews/{review_id}/responses/generate", json={}).status_code == 403
    # Manager: operate, but not manage team / delete / connect Google
    assert manager.patch(B, json={"category": "Kirana"}).status_code == 200
    assert manager.post(f"{B}/reviews/{review_id}/responses/generate", json={}).status_code == 201
    assert manager.post(f"{B}/members", json={"email": "x@example.com", "role": "owner"}).status_code == 403
    assert manager.delete(B).status_code == 403
    assert manager.post(f"{B}/google/connect").status_code == 403


def test_last_owner_cannot_be_removed(owner):
    c, biz, _ = owner
    me = c.get("/api/v1/auth/me").json()
    B = f"/api/v1/businesses/{biz['id']}"
    assert c.delete(f"{B}/members/{me['id']}").status_code == 400
    assert c.patch(f"{B}/members/{me['id']}", json={"email": me["email"], "role": "viewer"}).status_code == 400


def test_unauthenticated_access_rejected(client, owner):
    _, biz, _ = owner
    anon = make_client()
    assert anon.get(f"/api/v1/businesses/{biz['id']}").status_code == 401
    assert anon.get("/api/v1/businesses").status_code == 401


def test_purge_trims_logs_but_keeps_each_shops_latest_insight(owner):
    """Supabase space: usage/audit logs and old insight snapshots are trimmed; the Insights page keeps its latest."""
    from datetime import timedelta

    from app.db import utcnow
    from app.models import AIUsage, AuditEvent, InsightSnapshot
    from app.services.jobs import purge_expired

    _, biz, _ = owner
    old, older = utcnow() - timedelta(days=400), utcnow() - timedelta(days=500)
    with system_session() as db:
        db.add_all([AIUsage(business_id=biz["id"], kind="reply", provider="mock", success=True, created_at=old),
                    AuditEvent(action="user.login", created_at=old),
                    InsightSnapshot(business_id=biz["id"], provider="mock", data={}, review_count=1, created_at=older),
                    InsightSnapshot(business_id=biz["id"], provider="mock", data={}, review_count=2, created_at=old)])
        db.commit()
    out = purge_expired()
    assert out["ai_usage"] == 1 and out["audit"] >= 1 and out["insights"] == 1
    with system_session() as db:
        assert [s.review_count for s in db.query(InsightSnapshot).all()] == [2]
