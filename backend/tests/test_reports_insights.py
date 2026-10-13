import json

from app.services import ai
from app.services.ai import LLMResult

CSV = "id,rating,text,date\nh1,4,दुकान का स्टाफ बहुत अच्छा है,2025-02-01\nh2,2,বিল করতে অনেক সময় লাগে,2025-02-02\n"


def test_overview_stats(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    empty = c.get(f"{B}/analytics/overview").json()
    assert empty["total"] == 0 and empty["average_rating"] is None and empty["response_rate"] is None
    c.post(f"{B}/reviews/sample")
    ov = c.get(f"{B}/analytics/overview").json()
    assert ov["total"] == 25
    assert sum(ov["rating_distribution"].values()) == 25
    assert sum(ov["sentiment"].values()) == 25
    assert ov["response_rate"] is None  # no Google-synced reviews -> no reliable reply data
    assert ov["series"] and ov["sentiment_change"]
    assert ov["google_status"] == "not_connected"


def test_date_range_filters(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    c.post(f"{B}/reviews/import", files={"file": ("r.csv", b"id,rating,date\na,5,2025-01-10\nb,1,2025-02-10\n", "text/csv")})
    assert c.get(f"{B}/analytics/overview?date_from=2025-02-01&date_to=2025-02-28").json()["total"] == 1
    assert c.get(f"{B}/reviews?date_to=2025-01-31").json()["total"] == 1


def test_themes_endpoint(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    c.post(f"{B}/reviews/sample")
    data = c.get(f"{B}/analytics/themes").json()
    themes = {t["theme"]: t for t in data["themes"]}
    assert themes["staff"]["negative"] >= 1 and themes["staff"]["positive"] >= 1
    assert any(t["term"] == "paneer" for t in data["terms"])


def test_insights_are_grounded_in_real_reviews(owner, monkeypatch):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    assert c.post(f"{B}/insights", json={}).status_code == 400  # no data -> no invented insights

    c.post(f"{B}/reviews/sample")

    class Hallucinating:
        name = "fake"

        def complete_json(self, **kw):
            return LLMResult({
                "summary": "s",
                "compliments": [{"title": "Real", "detail": "d", "evidence_review_ids": ["r1", "r999"]},
                                {"title": "Made up", "detail": "d", "evidence_review_ids": ["r999"]}],
                "complaints": [], "operational_issues": [], "products_services": [],
                "recommendations": [{"action": "a", "rationale": "b", "priority": "high", "evidence_review_ids": []}],
            }, model="fake-1")

    monkeypatch.setattr(ai, "get_provider", lambda: Hallucinating())
    snap = c.post(f"{B}/insights", json={}).json()
    assert [x["title"] for x in snap["ai"]["compliments"]] == ["Real"]
    assert len(snap["ai"]["compliments"][0]["evidence_review_ids"]) == 1
    assert snap["ai"]["recommendations"] == []
    assert snap["observed"]["themes"]  # observed facts stored separately from AI interpretation
    review_ids = {r["id"] for r in c.get(f"{B}/reviews?page_size=100").json()["items"]}
    assert set(snap["ai"]["compliments"][0]["evidence_review_ids"]) <= review_ids
    assert c.get(f"{B}/insights/latest").json()["id"] == snap["id"]


def test_mock_insights_end_to_end(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    c.post(f"{B}/reviews/sample")
    snap = c.post(f"{B}/insights", json={}).json()
    assert snap["provider"] == "mock"
    assert snap["ai"]["complaints"] and snap["ai"]["recommendations"]


def test_owner_reply_generation_and_editing(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    c.post(f"{B}/reviews/sample")
    review = c.get(f"{B}/reviews?rating=1").json()["items"][0]
    draft = c.post(f"{B}/reviews/{review['id']}/responses/generate", json={}).json()
    assert draft["ai_generated"] and draft["status"] == "draft"
    assert "sorry" in draft["text"].lower()
    edited = c.patch(f"{B}/responses/{draft['id']}", json={"text": "We apologise, please call us."}).json()
    assert edited["text"] == "We apologise, please call us."
    # Sample/CSV reviews can't be published to Google.
    assert c.post(f"{B}/responses/{draft['id']}/publish").status_code == 400
    detail = c.get(f"{B}/reviews/{review['id']}").json()
    assert detail["responses"][0]["id"] == draft["id"]


def test_pdf_report_job(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    c.post(f"{B}/reviews/sample")
    c.post(f"{B}/reviews/import", files={"file": ("r.csv", CSV.encode(), "text/csv")})
    c.post(f"{B}/insights", json={})
    job = c.post(f"{B}/reports", json={}).json()
    # TestClient runs background tasks before returning.
    job = c.get(f"{B}/jobs/{job['id']}").json()
    assert job["status"] == "done", job
    assert job["result"]["review_count"] == 27
    pdf = c.get(f"{B}/reports/{job['id']}/download")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_pdf_report_empty_period(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    job = c.post(f"{B}/reports", json={"date_from": "2020-01-01", "date_to": "2020-01-31"}).json()
    job = c.get(f"{B}/jobs/{job['id']}").json()
    assert job["status"] == "done" and job["result"]["review_count"] == 0
    assert c.get(f"{B}/reports/{job['id']}/download").content.startswith(b"%PDF")


def test_qr_downloads(owner):
    c, biz, link = owner
    base = f"/api/v1/businesses/{biz['id']}/links/{link['id']}/qr"
    assert c.get(base).content.startswith(b"\x89PNG")
    assert b"<svg" in c.get(f"{base}?format=svg").content
    assert c.get(f"{base}?format=pdf").content.startswith(b"%PDF")
    assert c.get(f"{base}?format=exe").status_code == 422
    assert link["url"].endswith(f"/r/{link['slug']}")


def test_logo_upload_validates_content(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    svg = b"<svg onload=alert(1)></svg>"
    assert c.put(f"{B}/logo", files={"file": ("logo.png", svg, "image/png")}).status_code == 415
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100
    out = c.put(f"{B}/logo", files={"file": ("logo.png", png, "image/png")}).json()
    r = c.get(out["logo_url"])
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert c.put(f"{B}/logo", files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * 600_000, "image/png")}).status_code == 413


def test_series_fills_quiet_periods_with_zero(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    c.post(f"{B}/reviews/import", files={"file": ("r.csv", b"id,rating,date\na,5,2025-01-06\nb,1,2025-01-27\n", "text/csv")})
    series = c.get(f"{B}/analytics/overview").json()["series"]
    assert [p["count"] for p in series] == [1, 0, 0, 1]
    assert series[1]["avg_rating"] is None


def test_logo_is_read_from_the_database_once_per_upload(owner):
    """Each customer's phone loads the logo; the database should send it once per upload, not once per scan."""
    from app.routers import public

    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    url = c.put(f"{B}/logo", files={"file": ("l.png", b"\x89PNG\r\n\x1a\n" + b"\x01" * 100, "image/png")}).json()["logo_url"]
    misses = public._logo.cache_info().misses
    for _ in range(5):
        r = c.get(url)
    assert public._logo.cache_info().misses == misses + 1
    assert "immutable" in r.headers["cache-control"]


def test_removed_or_replaced_logo_is_not_served_from_cache(owner):
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    first = c.put(f"{B}/logo", files={"file": ("l.png", b"\x89PNG\r\n\x1a\n" + b"\x01" * 100, "image/png")}).json()["logo_url"]
    assert c.get(first).status_code == 200
    c.delete(f"{B}/logo")
    assert c.get(first).status_code == 404
    import time
    time.sleep(1.1)  # versions are whole seconds
    c.put(f"{B}/logo", files={"file": ("l.png", b"\x89PNG\r\n\x1a\n" + b"\x02" * 100, "image/png")})
    assert c.get(first).content.endswith(b"\x02")  # an old URL gets the current logo, never the removed one


def test_insights_request_fits_groq_free_tier(owner, monkeypatch):
    """Prompt + reply budget must stay under Groq's 8K tokens/minute, however many long reviews a shop has."""
    c, biz, _ = owner
    B = f"/api/v1/businesses/{biz['id']}"
    rows = "".join(f"x{i},4,{'The staff were helpful and the place was clean. ' * 20},2025-02-01\n" for i in range(150))
    c.post(f"{B}/reviews/import", files={"file": ("r.csv", f"id,rating,text,date\n{rows}".encode(), "text/csv")})
    seen = {}

    class Capture:
        name = "fake"

        def complete_json(self, **kw):
            seen.update(kw)
            return LLMResult({"summary": "s", "compliments": [], "complaints": [], "operational_issues": [],
                              "products_services": [], "recommendations": []}, model="fake-1")

    monkeypatch.setattr(ai, "get_provider", lambda: Capture())
    assert c.post(f"{B}/insights", json={}).status_code == 201
    prompt_chars = len(seen["system"]) + len(seen["user"]) + len(json.dumps(seen["schema"]))
    assert prompt_chars / 4 + seen["max_tokens"] < 7000  # ~4 chars per English token, with headroom
    assert "[r1]" in seen["user"]
