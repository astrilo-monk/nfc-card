"""Customer QR flow: stars -> (4-5) suggestions + Google, (1-3) ticked problems -> owner. Stored as "Customer N"."""

from app.services import ai
from app.services.ai import LLMResult
from tests.conftest import make_client, system_session


def _sugg(c, slug, **body):
    return c.post(f"/api/v1/public/links/{slug}/suggestions", json={"rating": 5, **body})


def _submit(c, slug, **body):
    return c.post(f"/api/v1/public/links/{slug}/reviews", json=body)


def test_qr_link_resolves_to_business(owner):
    c, biz, link = owner
    r = make_client().get(f"/api/v1/public/links/{link['slug']}")
    assert r.status_code == 200
    body = r.json()
    assert body["business_name"] == "Sharma General Store"
    assert body["google_review_url"] == "https://g.page/r/sharma/review"
    assert "id" not in body and "plan" not in body  # nothing private leaks
    assert c.get(f"/api/v1/businesses/{biz['id']}/links").json()[0]["scan_count"] == 1


def test_unknown_and_disabled_links_404(owner):
    c, biz, link = owner
    anon = make_client()
    assert anon.get("/api/v1/public/links/doesnotexist").status_code == 404
    c.patch(f"/api/v1/businesses/{biz['id']}/links/{link['id']}", json={"is_active": False})
    assert anon.get(f"/api/v1/public/links/{link['slug']}").status_code == 404


def test_suggestions_use_only_ticked_points(owner):
    _, _, link = owner
    r = _sugg(make_client(), link["slug"], liked=["staff", "speed"], text="")
    options = r.json()["suggestions"]
    assert r.status_code == 200 and len(options) == 3
    assert len(set(options)) == 3
    for key in ("staff", "speed"):  # every option uses an approved phrasing of each ticked point
        assert all(any(p in o.lower() for p in ai.LIKE_PHRASES[key]) for o in options), key


def test_no_input_gives_rating_only_suggestions_without_ai(owner, monkeypatch):
    def no_ai():
        raise AssertionError("AI must not be called")

    monkeypatch.setattr(ai, "get_provider", no_ai)
    _, _, link = owner
    hi = _sugg(make_client(), link["slug"], language="hi").json()["suggestions"]
    assert len(set(hi)) == 3 and all(o in [g.format(name="Sharma General Store") for g in ai._GENERIC["hi"][5]] for o in hi)
    batches = {tuple(_sugg(make_client(), link["slug"]).json()["suggestions"]) for _ in range(4)}
    assert len(batches) > 1  # customers don't all get the same text


def test_suggestions_only_for_happy_customers_and_validated(owner):
    _, _, link = owner
    anon = make_client()
    url = f"/api/v1/public/links/{link['slug']}/suggestions"
    for bad in [{"rating": 3}, {"rating": 6}, {"rating": 5, "text": "x" * 501}, {"rating": 5, "language": "fr"}]:
        assert anon.post(url, json=bad).status_code == 422, bad


def test_invented_numbers_are_dropped_and_templates_used(owner, monkeypatch):
    class Inventor:
        name = "inventor"

        def complete_json(self, **kw):
            return LLMResult({"suggestions": ["Biryani for just 150 rupees!", "Served in 5 minutes.", "Lovely."]})

    monkeypatch.setattr(ai, "get_provider", lambda: Inventor())
    _, _, link = owner
    options = _sugg(make_client(), link["slug"], liked=["quality"]).json()["suggestions"]
    assert options == ["Lovely."]


def test_ai_failure_falls_back_to_honest_templates(owner, monkeypatch):
    class Down:
        name = "down"

        def complete_json(self, **kw):
            raise ai.AIError("Could not reach the AI service.")

    monkeypatch.setattr(ai, "get_provider", lambda: Down())
    c, biz, link = owner
    options = _sugg(make_client(), link["slug"], rating=4, liked=["clean"]).json()["suggestions"]
    assert options[0].lower().rstrip(".") in ai.LIKE_PHRASES["clean"]
    assert c.get(f"/api/v1/businesses/{biz['id']}/usage").json()["last_30_days"][0]["success"] is False


def test_suggestion_rate_limit_and_usage(owner):
    c, biz, link = owner
    anon = make_client()
    codes = [_sugg(anon, link["slug"], liked=["staff"]).status_code for _ in range(8)]
    assert codes[:6] == [200] * 6 and codes[-1] == 429
    assert c.get(f"/api/v1/businesses/{biz['id']}/usage").json()["today"] == 6


def test_daily_ai_quota_falls_back_to_templates(owner, monkeypatch):
    from app.plans import PLANS
    monkeypatch.setitem(PLANS, "pro", {**PLANS["pro"], "ai_requests_per_day": 0})
    _, _, link = owner
    assert _sugg(make_client(), link["slug"], liked=["price"]).json()["suggestions"][0].lower().rstrip(".") in ai.LIKE_PHRASES["price"]


def test_happy_review_is_saved_as_customer_n(owner):
    c, biz, link = owner
    anon = make_client()
    r = _submit(anon, link["slug"], rating=5, text="The staff were friendly.", chips=["staff"])
    assert r.status_code == 201 and r.json() == {"customer_label": "Customer 1"}
    assert _submit(make_client(), link["slug"], rating=4, chips=["clean"]).json()["customer_label"] == "Customer 2"
    reviews = c.get(f"/api/v1/businesses/{biz['id']}/reviews?source=qr&sort=oldest").json()["items"]
    assert [(x["author_name"], x["rating"]) for x in reviews] == [("Customer 1", 5), ("Customer 2", 4)]
    assert {"theme": "staff", "polarity": "positive"} in reviews[0]["themes"]


def test_unhappy_review_goes_to_owner_with_ticked_problems(owner):
    c, biz, link = owner
    r = _submit(make_client(), link["slug"], rating=2, text="", chips=["billing", "staff", "made-up-chip"])
    assert r.status_code == 201
    B = f"/api/v1/businesses/{biz['id']}"
    complaints = c.get(f"{B}/complaints?status=open").json()
    assert complaints["total"] == 1
    item = complaints["items"][0]
    assert item["issues"] == ["billing", "staff"]  # unknown chips are dropped
    assert {"theme": "payment", "polarity": "negative"} in item["themes"]
    assert c.get(f"{B}/analytics/overview").json()["unresolved_feedback"] == 1
    assert c.patch(f"{B}/complaints/{item['id']}", json={"resolved": True}).json()["resolved_at"]
    assert c.get(f"{B}/complaints?status=open").json()["total"] == 0
    # 4-5 star reviews are not complaints
    happy = _submit(make_client(), link["slug"], rating=5, chips=["staff"])
    happy_id = c.get(f"{B}/reviews?source=qr&rating=5").json()["items"][0]["id"]
    assert happy.status_code == 201 and c.patch(f"{B}/complaints/{happy_id}", json={"resolved": True}).status_code == 404


def test_submit_validation_and_rate_limit(owner):
    _, _, link = owner
    anon = make_client()
    for bad in [{"rating": 0}, {"rating": 6}, {"rating": 3, "text": "x" * 2001}, {"rating": 3, "chips": ["a"] * 11}]:
        assert _submit(anon, link["slug"], **bad).status_code == 422, bad
    codes = [_submit(anon, link["slug"], rating=3).status_code for _ in range(6)]
    assert codes[:5] == [201] * 5 and codes[-1] == 429


def test_google_click_event_counts(owner):
    c, biz, link = owner
    assert make_client().post(f"/api/v1/public/links/{link['slug']}/events", json={"type": "google_click"}).status_code == 204
    assert c.get(f"/api/v1/businesses/{biz['id']}/links").json()[0]["google_click_count"] == 1


def test_review_url_must_be_google(owner):
    c, biz, _ = owner
    loc = c.get(f"/api/v1/businesses/{biz['id']}/locations").json()[0]
    url = f"/api/v1/businesses/{biz['id']}/locations/{loc['id']}"
    assert c.patch(url, json={"google_review_url": "https://evil.example.com/review"}).status_code == 422
    assert c.patch(url, json={"google_review_url": "http://g.page/r/x/review"}).status_code == 422
    assert c.patch(url, json={"google_review_url": "https://search.google.com/local/writereview?placeid=abc"}).status_code == 200


def test_retention_purge_of_suggestion_logs(owner):
    from datetime import timedelta

    from app.db import utcnow
    from app.models import AIDraft
    from app.services.jobs import purge_expired

    _, _, link = owner
    _sugg(make_client(), link["slug"], liked=["staff"])
    with system_session() as db:
        for row in db.query(AIDraft).all():
            row.created_at = utcnow() - timedelta(days=400)
        db.commit()
    assert purge_expired()["drafts"] == 1


def test_built_frontend_is_compressed_and_cached(tmp_path, monkeypatch):
    """Slow connections: assets are gzipped and cached forever (hashed names); index.html is always revalidated."""
    import importlib

    import app.main as main
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><div id=root></div>")
    (tmp_path / "assets" / "index-abc123.js").write_text("console.log('x');" * 500)
    monkeypatch.setattr(main.get_settings(), "static_dir", str(tmp_path))
    try:
        from fastapi.testclient import TestClient
        c = TestClient(importlib.reload(main).app)
        r = c.get("/assets/index-abc123.js", headers={"Accept-Encoding": "gzip"})
        assert r.status_code == 200 and r.headers["content-encoding"] == "gzip"
        assert "immutable" in r.headers["cache-control"]
        assert c.get("/r/some-slug").headers["cache-control"] == "no-cache"
    finally:
        monkeypatch.undo()
        importlib.reload(main)
