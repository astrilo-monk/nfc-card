"""Plans: only admins (main or partner) set a shop's plan, and every gated feature follows it."""

import sqlite3

from alembic import command
from alembic.config import Config
from sqlalchemy import select

from app import config as app_config
from app.config import get_settings
from app.models import Job
from app.services import jobs
from tests.conftest import make_client, system_session
from tests.test_admin import admin_client, client_login, new_business


def _shop(admin, plan="starter", **kw):
    biz = new_business(admin, plan=plan, **kw)
    admin.post(f"/api/v1/businesses/{biz['id']}/reviews/sample")
    return biz, f"/api/v1/businesses/{biz['id']}"


def _status(c, method, url, body=None):
    return c.request(method, url, json=body if body is not None else {}).status_code


def test_new_admin_shop_starts_on_starter_with_the_basics_only(monkeypatch):
    monkeypatch.setattr(get_settings(), "allow_signup", False)
    admin = admin_client()
    biz, B = _shop(admin)
    assert biz["plan"] == "starter"
    client = client_login()
    me = client.get(B).json()
    assert me["plan"] == "starter" and me["features"] == [] and me["limits"]["max_locations"] == 1
    # In Starter: reviews, complaints, overview, Excel export.
    for url in (f"{B}/reviews", f"{B}/complaints", f"{B}/analytics/overview", f"{B}/reviews/export.csv"):
        assert _status(client, "GET", url) == 200, url
    assert client.get(f"{B}/analytics/overview").json()["qr_funnel"] is None
    # Not in Starter: insights, PDF reports.
    for method, url in [("GET", f"{B}/analytics/themes"), ("POST", f"{B}/insights"), ("GET", f"{B}/insights/latest"),
                        ("POST", f"{B}/reports"), ("GET", f"{B}/reports")]:
        r = client.request(method, url, json={})
        assert r.status_code == 403 and "Growth plan" in r.json()["detail"], (method, url)


def test_growth_unlocks_insights_reports_and_funnel_but_not_replies():
    admin = admin_client()
    biz, B = _shop(admin, plan="growth")
    client = client_login()
    assert sorted(client.get(B).json()["features"]) == ["google_reviews", "insights", "pdf_reports", "scan_funnel"]
    for method, url in [("GET", f"{B}/analytics/themes"), ("POST", f"{B}/insights"), ("POST", f"{B}/reports")]:
        assert _status(client, method, url) < 300, (method, url)
    assert client.get(f"{B}/analytics/overview").json()["qr_funnel"] == {"page_views": 0, "drafts": 0, "google_clicks": 0}
    review_id = admin.get(f"{B}/reviews").json()["items"][0]["id"]
    r = admin.post(f"{B}/reviews/{review_id}/responses/generate", json={})
    assert r.status_code == 403 and "Pro plan" in r.json()["detail"]
    assert _status(admin, "POST", f"{B}/reviews/{review_id}/responses", {"text": "Thank you!"}) == 403


def test_pro_unlocks_reply_drafting():
    admin = admin_client()
    _, B = _shop(admin, plan="pro")
    review_id = admin.get(f"{B}/reviews").json()["items"][0]["id"]
    assert _status(admin, "POST", f"{B}/reviews/{review_id}/responses/generate") == 201


def test_branch_and_qr_code_limits_follow_the_plan():
    admin = admin_client()
    biz, B = _shop(admin)
    loc_id = admin.get(f"{B}/locations").json()[0]["id"]
    # Starter: one branch, one QR code. Admins are held to the plan too, so the shop gets exactly what it pays for.
    r = admin.post(f"{B}/links", json={"location_id": loc_id, "label": "Bill folder"})
    assert r.status_code == 403 and "Growth plan" in r.json()["detail"]
    r = admin.post(f"{B}/locations", json={"name": "Second branch"})
    assert r.status_code == 403 and "Pro plan" in r.json()["detail"]

    admin.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"plan": "growth"})
    assert _status(admin, "POST", f"{B}/links", {"location_id": loc_id, "label": "Bill folder"}) == 201
    assert _status(admin, "POST", f"{B}/locations", {"name": "Second branch"}) == 403

    admin.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"plan": "pro"})
    assert _status(admin, "POST", f"{B}/locations", {"name": "Second branch"}) == 201
    assert _status(admin, "POST", f"{B}/locations", {"name": "Third branch"}) == 201
    r = admin.post(f"{B}/locations", json={"name": "Fourth branch"})
    assert r.status_code == 403 and "every plan" in r.json()["detail"]


def test_google_sync_is_growth_and_up(google_configured):
    admin = admin_client()
    biz, B = _shop(admin)
    for method, url in [("POST", f"{B}/google/connect"), ("GET", f"{B}/google/locations"), ("POST", f"{B}/google/sync")]:
        assert _status(admin, method, url) == 403, (method, url)
    assert _status(admin, "GET", f"{B}/google") == 200  # status and disconnect stay open, so a downgraded shop can revoke
    admin.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"plan": "growth"})
    assert admin.post(f"{B}/google/connect").json()["auth_url"].startswith("https://accounts.google.com/")


def test_only_admins_can_change_the_plan(monkeypatch):
    monkeypatch.setattr(get_settings(), "allow_signup", False)
    admin = admin_client()
    biz, B = _shop(admin)
    client = client_login()
    # Shop logins can't reach the admin API at all, and their own settings endpoint ignores a plan field.
    assert _status(client, "PATCH", f"/api/v1/admin/businesses/{biz['id']}", {"plan": "pro"}) == 404
    assert _status(client, "GET", "/api/v1/admin/plans") == 404
    client.patch(B, json={"plan": "pro"})
    assert client.get(B).json()["plan"] == "starter"
    # Partner admins can, like the main admin.
    admin.post("/api/v1/admin/partners", json={"username": "partner", "password": "partner-pass-1", "name": "Rahul"})
    partner = client_login("partner", "partner-pass-1")
    assert [p["id"] for p in partner.get("/api/v1/admin/plans").json()] == ["starter", "growth", "pro"]
    r = partner.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"plan": "growth"})
    assert r.status_code == 200 and r.json()["plan"] == "growth"
    assert client.get(B).json()["plan"] == "growth"
    assert _status(admin, "PATCH", f"/api/v1/admin/businesses/{biz['id']}", {"plan": "gold"}) == 422


def test_owner_who_signed_up_cannot_upgrade_themselves(client):
    from tests.conftest import create_business, register

    register(client)
    biz = create_business(client, plan="starter")
    assert biz["plan"] == "starter"
    assert client.patch(f"/api/v1/businesses/{biz['id']}", json={"plan": "pro"}).status_code == 200
    assert client.get(f"/api/v1/businesses/{biz['id']}").json()["plan"] == "starter"
    assert _status(client, "GET", f"/api/v1/businesses/{biz['id']}/analytics/themes") == 403


def test_upgrade_loads_existing_google_reviews(monkeypatch):
    monkeypatch.setattr(get_settings(), "google_places_api_key", "test-places-key")
    ran = []
    monkeypatch.setattr(jobs, "run_job", lambda job_id, business_id: ran.append(job_id))
    admin = admin_client()
    biz, _ = _shop(admin)
    assert ran == []  # Starter: no Google preview on creation
    admin.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"plan": "growth"})
    db = system_session()
    try:
        kinds = db.scalars(select(Job.kind).where(Job.business_id == biz["id"])).all()
    finally:
        db.close()
    assert kinds == ["places_import"] and len(ran) == 1
    admin.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"plan": "pro"})  # already had it: nothing new
    assert len(ran) == 1


def test_public_qr_page_works_on_every_plan():
    admin = admin_client()
    biz, _ = _shop(admin)
    slug = biz["qr_url"].rsplit("/", 1)[-1]
    anon = make_client()
    assert anon.get(f"/api/v1/public/links/{slug}").status_code == 200


def test_migration_moves_free_shops_to_starter(tmp_path, monkeypatch):
    path = tmp_path / "m.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path.as_posix()}")
    app_config.get_settings.cache_clear()
    try:
        cfg = Config("alembic.ini")
        command.upgrade(cfg, "0004")
        db = sqlite3.connect(path)
        for bid, plan in (("b1", "free"), ("b2", "pro")):
            db.execute("INSERT INTO businesses (id, name, category, phone, email, website, address, brand_color, "
                       "welcome_message, default_language, default_tone, reply_tone, plan, is_paused, created_at, updated_at) "
                       f"VALUES ('{bid}', 'Shop', '', '', '', '', '', '#000000', '', 'en', 'natural', 'natural', '{plan}', 0, "
                       "'2026-01-01', '2026-01-01')")
        db.commit()
        db.close()
        command.upgrade(cfg, "head")
        db = sqlite3.connect(path)
        assert dict(db.execute("SELECT id, plan FROM businesses").fetchall()) == {"b1": "starter", "b2": "pro"}
        db.close()
    finally:
        app_config.get_settings.cache_clear()
