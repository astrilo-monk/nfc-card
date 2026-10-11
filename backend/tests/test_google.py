"""Google Business Profile integration against a mocked Google (httpx.MockTransport)."""

import json
from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from app.config import get_settings
from app.db import utcnow
from app.models import GoogleConnection, Job
from app.security import decrypt
from app.services import google_api
from tests.conftest import make_client, register, system_session


class FakeGoogle:
    def __init__(self):
        self.refresh_result = "ok"  # ok | invalid_grant
        self.reviews_status = 200
        self.replies = []
        self.calls = []
        self.searches = []
        self.review_pages = [
            {"reviews": [
                {"reviewId": "rv1", "reviewer": {"displayName": "Asha"}, "starRating": "FIVE", "comment": "Friendly staff",
                 "createTime": "2025-05-01T10:00:00.123456789Z", "updateTime": "2025-05-01T10:00:00Z",
                 "reviewReply": {"comment": "Thank you!", "updateTime": "2025-05-02T08:00:00Z"}},
                {"reviewId": "rv2", "reviewer": {"displayName": "Ravi"}, "starRating": "TWO", "comment": "Long wait",
                 "createTime": "2025-05-03T10:00:00Z"},
            ], "nextPageToken": "p2"},
            {"reviews": [{"reviewId": "rv3", "reviewer": {"isAnonymous": True}, "starRating": "FOUR",
                          "createTime": "2025-05-04T10:00:00Z"}]},
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.calls.append((request.method, url.split("?")[0]))
        if url.startswith(google_api.TOKEN_URL):
            form = parse_qs(request.content.decode())
            if form["grant_type"] == ["refresh_token"] and self.refresh_result == "invalid_grant":
                return httpx.Response(400, json={"error": "invalid_grant"})
            return httpx.Response(200, json={"access_token": f"at-{len(self.calls)}", "expires_in": 3599,
                                             "refresh_token": "rt-1", "scope": google_api.SCOPES})
        if url.startswith(google_api.USERINFO_URL):
            return httpx.Response(200, json={"email": "owner@gmail.com"})
        if url.startswith(google_api.REVOKE_URL):
            return httpx.Response(200)
        if url.startswith(google_api.ACCOUNTS_URL):
            return httpx.Response(200, json={"accounts": [{"name": "accounts/1", "accountName": "Sharma"}]})
        if url.startswith(f"{google_api.INFO_BASE}/accounts/1/locations"):
            return httpx.Response(200, json={"locations": [{
                "name": "locations/9", "title": "Sharma General Store",
                "storefrontAddress": {"addressLines": ["12 MG Road"], "locality": "Kolkata"},
                "metadata": {"placeId": "PID", "newReviewUri": "https://g.page/r/xyz/review"}}]})
        if "/reviews/" in url and url.endswith("/reply") and request.method == "PUT":
            body = json.loads(request.content)
            self.replies.append(body["comment"])
            return httpx.Response(200, json={"comment": body["comment"], "updateTime": "2025-06-01T00:00:00Z"})
        # Review links redirect the way Google's do; then the Places API.
        if url == "https://g.page/r/xyz/review":
            return httpx.Response(302, headers={"location": "https://search.google.com/local/writereview?placeid=PID"})
        if url.startswith("https://search.google.com/local/writereview"):
            return httpx.Response(200, text="<html></html>")
        if url == "https://goo.gl/evil":
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})
        if url == "https://maps.app.goo.gl/abc":
            return httpx.Response(302, headers={"location": "https://www.google.com/maps/place/Sharma+General+Store/@22.57,88.36,17z/data=!3m1"})
        if url.startswith("https://www.google.com/maps/place/"):
            return httpx.Response(200, text="<html></html>")
        if url == f"{google_api.PLACES_BASE}/places:searchText":
            self.searches.append(json.loads(request.content))
            return httpx.Response(200, json={"places": [{"id": "PID"}]})
        if url == f"{google_api.PLACES_BASE}/places/PID":
            assert request.headers["X-Goog-Api-Key"] == "places-key" and request.headers["X-Goog-FieldMask"] == "reviews"
            return httpx.Response(200, json={"reviews": [
                {"name": "places/PID/reviews/a1", "rating": 5, "publishTime": "2024-01-02T03:04:05.123456789Z",
                 "text": {"text": "Great shop"}, "originalText": {"text": "बढ़िया दुकान"},
                 "authorAttribution": {"displayName": "Meena"}},
                {"name": "places/PID/reviews/a2", "rating": 3, "publishTime": "2024-02-02T03:04:05Z"},
            ]})
        if url.startswith(f"{google_api.V4_BASE}/accounts/1/locations/9/reviews"):
            if self.reviews_status != 200:
                return httpx.Response(self.reviews_status, json={"error": {"status": "PERMISSION_DENIED"}})
            page = 1 if "pageToken=p2" in url else 0
            return httpx.Response(200, json=self.review_pages[page])
        return httpx.Response(404)


@pytest.fixture
def fake_google(monkeypatch, google_configured):
    fake = FakeGoogle()
    monkeypatch.setattr(google_api, "transport", httpx.MockTransport(fake))
    monkeypatch.setattr(google_api.time, "sleep", lambda s: None)
    return fake


def _connect(c, biz):
    auth_url = c.post(f"/api/v1/businesses/{biz['id']}/google/connect").json()["auth_url"]
    qs = parse_qs(urlparse(auth_url).query)
    assert qs["access_type"] == ["offline"] and "business.manage" in qs["scope"][0]
    r = c.get("/api/v1/google/callback", params={"state": qs["state"][0], "code": "auth-code"}, follow_redirects=False)
    assert r.status_code == 303 and "google=connected" in r.headers["location"], r.headers.get("location")


def _link_and_sync(c, biz):
    B = f"/api/v1/businesses/{biz['id']}"
    locs = c.get(f"{B}/google/locations").json()
    assert locs[0]["review_url"] == "https://g.page/r/xyz/review"
    local = c.get(f"{B}/locations").json()[0]
    r = c.post(f"{B}/locations/{local['id']}/google", json={
        "account_name": locs[0]["account_name"], "location_name": locs[0]["location_name"], "review_url": locs[0]["review_url"]})
    assert r.status_code == 200, r.text
    job = c.post(f"{B}/google/sync").json()
    return c.get(f"{B}/jobs/{job['id']}").json()


def test_not_configured_is_explained(owner):
    c, biz, _ = owner
    r = c.post(f"/api/v1/businesses/{biz['id']}/google/connect")
    assert r.status_code == 503 and "manually" in r.json()["detail"]
    status = c.get(f"/api/v1/businesses/{biz['id']}/google").json()
    assert status == {"configured": False, "status": "not_connected", "google_email": None, "last_error": None,
                      "linked_locations": []}


def test_connect_stores_encrypted_tokens(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    with system_session() as db:
        conn = db.query(GoogleConnection).one()
        assert conn.access_token_enc.startswith("gAAAA") and "at-" not in conn.access_token_enc
        assert decrypt(conn.refresh_token_enc) == "rt-1"
    status = c.get(f"/api/v1/businesses/{biz['id']}/google").json()
    assert status["status"] == "active" and status["google_email"] == "owner@gmail.com"


def test_callback_rejects_forged_or_foreign_state(owner, fake_google):
    c, biz, _ = owner
    assert c.get("/api/v1/google/callback", params={"state": "forged.sig", "code": "x"}).status_code == 400
    # A state minted for one user can't be redeemed by another.
    auth_url = c.post(f"/api/v1/businesses/{biz['id']}/google/connect").json()["auth_url"]
    state = parse_qs(urlparse(auth_url).query)["state"][0]
    other = make_client()
    register(other, "intruder@example.com")
    assert other.get("/api/v1/google/callback", params={"state": state, "code": "x"}).status_code == 400


def test_sync_imports_reviews_idempotently(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    job = _link_and_sync(c, biz)
    assert job["status"] == "done", job
    assert job["result"] == {"created": 3, "updated": 0, "unchanged": 0, "locations": 1}
    B = f"/api/v1/businesses/{biz['id']}"
    reviews = c.get(f"{B}/reviews?sort=oldest").json()["items"]
    assert [r["rating"] for r in reviews] == [5, 2, 4]
    assert reviews[0]["owner_reply_text"] == "Thank you!" and reviews[0]["source"] == "google"
    assert reviews[2]["author_name"] == ""
    again = c.get(f"{B}/jobs/{c.post(f'{B}/google/sync').json()['id']}").json()
    assert again["result"]["created"] == 0 and again["result"]["unchanged"] == 3
    assert c.get(f"{B}/analytics/overview").json()["response_rate"] == 33


def test_expired_token_is_refreshed(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    with system_session() as db:
        db.query(GoogleConnection).one().token_expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
    assert c.get(f"/api/v1/businesses/{biz['id']}/google/locations").status_code == 200
    token_calls = [u for m, u in fake_google.calls if u == google_api.TOKEN_URL]
    assert len(token_calls) == 2  # code exchange + refresh


def test_revoked_refresh_token_requires_reconnect(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    fake_google.refresh_result = "invalid_grant"
    with system_session() as db:
        db.query(GoogleConnection).one().token_expires_at = utcnow() - timedelta(minutes=5)
        db.commit()
    r = c.get(f"/api/v1/businesses/{biz['id']}/google/locations")
    assert r.status_code == 409 and "reconnect" in r.json()["detail"].lower()
    assert c.get(f"/api/v1/businesses/{biz['id']}/google").json()["status"] == "revoked"
    assert c.post(f"/api/v1/businesses/{biz['id']}/google/sync").status_code == 409


def test_api_permission_denied_fails_job_with_explanation(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    fake_google.reviews_status = 403
    job = _link_and_sync(c, biz)
    assert job["status"] == "failed" and "API access" in job["error"]


def test_quota_errors_are_retried_then_reported(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    fake_google.reviews_status = 429
    job = _link_and_sync(c, biz)
    assert job["status"] == "failed" and "quota" in job["error"].lower()
    review_calls = [u for m, u in fake_google.calls if u.endswith("/reviews")]
    assert len(review_calls) == 4  # 1 try + 3 retries


def test_publish_reply_to_google(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    _link_and_sync(c, biz)
    B = f"/api/v1/businesses/{biz['id']}"
    review = c.get(f"{B}/reviews?rating=2").json()["items"][0]
    draft = c.post(f"{B}/reviews/{review['id']}/responses/generate", json={}).json()
    published = c.post(f"{B}/responses/{draft['id']}/publish").json()
    assert published["status"] == "published" and published["published_at"]
    assert fake_google.replies == [draft["text"]]
    assert c.get(f"{B}/reviews/{review['id']}").json()["owner_reply_text"] == draft["text"]
    assert c.patch(f"{B}/responses/{draft['id']}", json={"text": "edit"}).status_code == 409


def test_disconnect_revokes_and_deletes_tokens(owner, fake_google):
    c, biz, _ = owner
    _connect(c, biz)
    assert c.delete(f"/api/v1/businesses/{biz['id']}/google").status_code == 204
    assert (("POST", google_api.REVOKE_URL)) in fake_google.calls
    with system_session() as db:
        assert db.query(GoogleConnection).count() == 0


@pytest.fixture
def places_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "google_places_api_key", "places-key")


def _set_review_url(c, biz, url):
    B = f"/api/v1/businesses/{biz['id']}"
    loc = c.get(f"{B}/locations").json()[0]
    assert c.patch(f"{B}/locations/{loc['id']}", json={"google_review_url": url}).status_code == 200
    return c.get(f"{B}/reviews?sort=oldest").json()["items"]


def test_saving_review_link_imports_existing_reviews_until_full_sync(owner, fake_google, places_key):
    c, biz, _ = owner
    reviews = _set_review_url(c, biz, "https://g.page/r/xyz/review")
    assert [(r["source"], r["rating"], r["author_name"], r["text"]) for r in reviews] == [
        ("places", 5, "Meena", "बढ़िया दुकान"), ("places", 3, "", "")]
    assert fake_google.searches == []  # the redirect carried the place ID
    # Saving again replaces the preview instead of duplicating it.
    assert len(_set_review_url(c, biz, "https://search.google.com/local/writereview?placeid=PID")) == 2
    # Business Profile sync brings the full history and drops the preview.
    _connect(c, biz)
    assert _link_and_sync(c, biz)["status"] == "done"
    sources = {r["source"] for r in c.get(f"/api/v1/businesses/{biz['id']}/reviews").json()["items"]}
    assert sources == {"google"}


def test_maps_share_link_is_resolved_by_name_and_position(owner, fake_google, places_key):
    c, biz, _ = owner
    assert len(_set_review_url(c, biz, "https://maps.app.goo.gl/abc")) == 2
    assert fake_google.searches == [{"textQuery": "Sharma General Store", "locationBias": {
        "circle": {"center": {"latitude": 22.57, "longitude": 88.36}, "radius": 500.0}}}]


def test_review_link_import_is_off_without_places_key(owner, fake_google):
    c, biz, _ = owner
    assert _set_review_url(c, biz, "https://g.page/r/xyz/review") == []
    assert not any("places.googleapis.com" in u for _, u in fake_google.calls)


def test_review_link_redirecting_off_google_is_not_followed(owner, fake_google, places_key):
    c, biz, _ = owner
    assert _set_review_url(c, biz, "https://goo.gl/evil") == []
    assert not any("169.254" in u for _, u in fake_google.calls)
    with system_session() as db:
        job = db.query(Job).filter_by(kind="places_import").one()
        assert job.status == "failed" and "outside Google" in job.error
