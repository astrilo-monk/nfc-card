"""Google Business Profile integration via official, documented APIs only (no scraping).

- OAuth 2.0 (offline access) with the business.manage scope
- Account Management API: list accounts
- Business Information API: list locations (+ review link metadata)
- My Business API v4: list reviews, reply to a review
- Places API (New): up to 5 reviews from just the review link, until Business Profile is connected
Access to these APIs must be approved by Google for your Cloud project (see docs/GOOGLE_SETUP.md).
"""

import logging
import re
import time
from datetime import datetime, timedelta
from urllib.parse import parse_qs, unquote, unquote_plus, urlencode, urlparse

import httpx
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.models import GoogleConnection, Location, Review
from app.schemas import validate_google_review_url
from app.security import decrypt, encrypt
from app.services.ingest import upsert_review

log = logging.getLogger(__name__)

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
ACCOUNTS_URL = "https://mybusinessaccountmanagement.googleapis.com/v1/accounts"
INFO_BASE = "https://mybusinessbusinessinformation.googleapis.com/v1"
V4_BASE = "https://mybusiness.googleapis.com/v4"
SCOPES = "https://www.googleapis.com/auth/business.manage openid email"
STAR_RATINGS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}

# Tests swap this for httpx.MockTransport.
transport: httpx.BaseTransport | None = None


class GoogleError(Exception):
    """User-presentable Google integration failure."""


class GoogleAuthRevoked(GoogleError):
    pass


def _client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(20.0, connect=5.0), transport=transport)


def redirect_uri() -> str:
    return f"{get_settings().api_base_url.rstrip('/')}/api/v1/google/callback"


def authorization_url(state: str) -> str:
    s = get_settings()
    return AUTH_URL + "?" + urlencode({
        "client_id": s.google_client_id, "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": SCOPES, "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true",
        "state": state,
    })


def _token_request(data: dict) -> dict:
    s = get_settings()
    with _client() as c:
        r = c.post(TOKEN_URL, data={**data, "client_id": s.google_client_id, "client_secret": s.google_client_secret})
    if r.status_code == 400 and r.json().get("error") == "invalid_grant":
        raise GoogleAuthRevoked("Google access was revoked or expired. Please reconnect your Google account.")
    if r.status_code != 200:
        log.warning("Google token endpoint returned %s", r.status_code)
        raise GoogleError("Google sign-in failed. Please try connecting again.")
    return r.json()


def exchange_code(db: Session, business_id: str, user_id: str, code: str) -> GoogleConnection:
    tok = _token_request({"code": code, "grant_type": "authorization_code", "redirect_uri": redirect_uri()})
    if "business.manage" not in tok.get("scope", ""):
        raise GoogleError("Permission to manage your Business Profile was not granted. Please allow it when connecting.")
    email = ""
    with _client() as c:
        r = c.get(USERINFO_URL, headers={"Authorization": f"Bearer {tok['access_token']}"})
        if r.status_code == 200:
            email = r.json().get("email", "")
    conn = db.query(GoogleConnection).filter_by(business_id=business_id).one_or_none()
    if conn is None:
        conn = GoogleConnection(business_id=business_id)
        db.add(conn)
    conn.access_token_enc = encrypt(tok["access_token"])
    if tok.get("refresh_token"):  # Google omits it on some re-consents; keep the old one then.
        conn.refresh_token_enc = encrypt(tok["refresh_token"])
    conn.token_expires_at = utcnow() + timedelta(seconds=int(tok.get("expires_in", 3600)))
    conn.scopes = tok.get("scope", "")
    conn.google_email = email
    conn.status, conn.last_error, conn.connected_by = "active", "", user_id
    return conn


def access_token(db: Session, conn: GoogleConnection) -> str:
    if conn.status == "revoked":
        raise GoogleAuthRevoked("Google access was revoked. Please reconnect your Google account.")
    if conn.token_expires_at > utcnow() + timedelta(seconds=60):
        return decrypt(conn.access_token_enc)
    if not conn.refresh_token_enc:
        conn.status, conn.last_error = "revoked", "No refresh token; reconnect required"
        db.commit()
        raise GoogleAuthRevoked("Google access expired. Please reconnect your Google account.")
    try:
        tok = _token_request({"refresh_token": decrypt(conn.refresh_token_enc), "grant_type": "refresh_token"})
    except GoogleAuthRevoked as e:
        conn.status, conn.last_error = "revoked", str(e)
        db.commit()
        raise
    conn.access_token_enc = encrypt(tok["access_token"])
    conn.token_expires_at = utcnow() + timedelta(seconds=int(tok.get("expires_in", 3600)))
    conn.status, conn.last_error = "active", ""
    db.commit()
    return tok["access_token"]


def revoke(conn: GoogleConnection) -> None:
    token = conn.refresh_token_enc or conn.access_token_enc
    try:
        with _client() as c:
            c.post(REVOKE_URL, params={"token": decrypt(token)})
    except (httpx.HTTPError, ValueError):
        log.warning("Google token revoke call failed; deleting local tokens anyway")


def _api(db: Session, conn: GoogleConnection, method: str, url: str, **kw) -> dict:
    """Authorised call with bounded retry on quota (429) and transient (5xx) errors."""
    for attempt in range(4):
        headers = {"Authorization": f"Bearer {access_token(db, conn)}"}
        try:
            with _client() as c:
                r = c.request(method, url, headers=headers, **kw)
        except httpx.HTTPError as e:
            if attempt == 3:
                raise GoogleError("Could not reach Google. Please try again later.") from e
            time.sleep(2**attempt)
            continue
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
            time.sleep(min(int(r.headers.get("retry-after", 2**attempt)), 30))
            continue
        if r.status_code == 401:
            conn.status, conn.last_error = "revoked", "Google rejected the access token"
            db.commit()
            raise GoogleAuthRevoked("Google access is no longer valid. Please reconnect your Google account.")
        if r.status_code == 403:
            raise GoogleError("Google denied access. Your project may not have Business Profile API access approved, "
                              "or this Google account does not manage the location.")
        if r.status_code == 404:
            raise GoogleError("The Google location was not found. It may have been removed or transferred.")
        if r.status_code == 429:
            raise GoogleError("Google API quota exceeded. Please try again later.")
        if r.status_code >= 400:
            log.warning("Google API %s %s -> %s", method, url.split("?")[0], r.status_code)
            raise GoogleError(f"Google API error ({r.status_code}).")
        return r.json() if r.content else {}
    raise GoogleError("Google API is unavailable. Please try again later.")


def list_locations(db: Session, conn: GoogleConnection) -> list[dict]:
    out = []
    accounts = _api(db, conn, "GET", ACCOUNTS_URL).get("accounts", [])
    for acc in accounts:
        token = None
        while True:
            params = {"readMask": "name,title,storefrontAddress,metadata", "pageSize": 100}
            if token:
                params["pageToken"] = token
            data = _api(db, conn, "GET", f"{INFO_BASE}/{acc['name']}/locations", params=params)
            for loc in data.get("locations", []):
                addr = loc.get("storefrontAddress", {})
                meta = loc.get("metadata", {})
                out.append({
                    "account_name": acc["name"], "account_display": acc.get("accountName", ""),
                    "location_name": loc["name"], "title": loc.get("title", ""),
                    "address": ", ".join([*addr.get("addressLines", []), addr.get("locality", "")]).strip(", "),
                    "review_url": meta.get("newReviewUri")
                    or (f"https://search.google.com/local/writereview?placeid={meta['placeId']}" if meta.get("placeId") else ""),
                })
            token = data.get("nextPageToken")
            if not token:
                break
    return out


def _reviews_url(loc: Location) -> str:
    return f"{V4_BASE}/{loc.google_account_name}/{loc.google_location_name}/reviews"


def sync_location(db: Session, conn: GoogleConnection, loc: Location) -> dict:
    counts = {"created": 0, "updated": 0, "unchanged": 0}
    token, pages = None, 0
    while pages < 200:  # hard stop: 10k reviews per sync
        params = {"pageSize": 50, "orderBy": "updateTime desc"}
        if token:
            params["pageToken"] = token
        data = _api(db, conn, "GET", _reviews_url(loc), params=params)
        for rv in data.get("reviews", []):
            rating = STAR_RATINGS.get(rv.get("starRating", ""))
            if not rating:  # STAR_RATING_UNSPECIFIED
                continue
            reply = rv.get("reviewReply") or {}
            outcome = upsert_review(
                db, business_id=loc.business_id, location_id=loc.id, source="google", external_id=rv["reviewId"],
                author_name=(rv.get("reviewer") or {}).get("displayName", ""), rating=rating,
                text=rv.get("comment", ""), created_at=_ts(rv["createTime"]),
                updated_at=_ts(rv.get("updateTime")), reply_text=reply.get("comment"),
                reply_at=_ts(reply.get("updateTime")))
            counts[outcome] += 1
        db.commit()
        token, pages = data.get("nextPageToken"), pages + 1
        if not token:
            break
    clear_place_reviews(db, loc)  # the full history supersedes the Places preview
    loc.last_synced_at = utcnow()
    db.commit()
    return counts


def clear_place_reviews(db: Session, loc: Location) -> None:
    db.execute(delete(Review).where(Review.location_id == loc.id, Review.source == "places"))


# --- Places API: a quick preview from just the review link (no owner sign-in) ------------------------
# Google caps this at 5 "most relevant" reviews; Business Profile sync replaces them with the full history.

PLACES_BASE = "https://places.googleapis.com/v1"


def _places(c: httpx.Client, method: str, path: str, field_mask: str, **kw) -> dict:
    r = c.request(method, f"{PLACES_BASE}/{path}", headers={
        "X-Goog-Api-Key": get_settings().google_places_api_key, "X-Goog-FieldMask": field_mask}, **kw)
    if r.status_code == 403:
        raise GoogleError("Google rejected the Places API key. Enable 'Places API (New)' and billing for it.")
    if r.status_code == 404:
        raise GoogleError("Google could not find that place. Check the review link.")
    if r.status_code >= 400:
        log.warning("Places API %s %s -> %s", method, path.split("/")[0], r.status_code)
        raise GoogleError(f"Google Places API error ({r.status_code}).")
    return r.json()


def _place_id(c: httpx.Client, review_url: str) -> str:
    """placeid=... links carry the ID; g.page and maps.app.goo.gl links redirect to a URL that has it or the name."""
    urls = [review_url]
    if "placeid=" not in review_url.lower():
        for _ in range(5):  # follow by hand: every hop must stay on an https Google host (no SSRF via short links)
            try:
                validate_google_review_url(urls[-1])
            except ValueError as e:
                raise GoogleError("This review link redirects outside Google.") from e
            r = c.get(urls[-1])
            if not r.is_redirect:
                break
            urls.append(str(r.next_request.url))
    for u in urls:
        q = {k.lower(): v for k, v in parse_qs(urlparse(u).query).items()}
        if pid := (q.get("placeid") or q.get("place_id") or [""])[0]:
            return pid
    m = re.search(r"/maps/place/([^/@?]+)(?:/@(-?[\d.]+),(-?[\d.]+))?", unquote(urls[-1]))
    if not m:
        raise GoogleError("Could not find the shop from this link. Use the link from 'Ask for reviews' "
                          "on Google (https://g.page/r/.../review).")
    body: dict = {"textQuery": unquote_plus(m[1])}
    if m[2]:
        body["locationBias"] = {"circle": {"center": {"latitude": float(m[2]), "longitude": float(m[3])}, "radius": 500.0}}
    places = _places(c, "POST", "places:searchText", "places.id", json=body).get("places", [])
    if not places:
        raise GoogleError("Google could not find the shop from this link.")
    return places[0]["id"]


def import_place_reviews(db: Session, loc: Location) -> dict:
    if not loc.google_review_url:
        raise GoogleError("This location has no Google review link.")
    with _client() as c:
        try:
            pid = _place_id(c, loc.google_review_url)
            data = _places(c, "GET", f"places/{pid}", "reviews")
        except httpx.HTTPError as e:
            raise GoogleError("Could not reach Google. Please try again later.") from e
    clear_place_reviews(db, loc)  # the link may now point at a different place
    for rv in data.get("reviews", []):
        text = (rv.get("originalText") or rv.get("text") or {}).get("text", "")
        upsert_review(db, business_id=loc.business_id, location_id=loc.id, source="places",
                      external_id=rv["name"].rsplit("/", 1)[-1], rating=int(rv["rating"]), text=text,
                      author_name=(rv.get("authorAttribution") or {}).get("displayName", ""),
                      created_at=_ts(rv["publishTime"]))
    db.commit()
    return {"created": len(data.get("reviews", []))}


def post_reply(db: Session, conn: GoogleConnection, loc: Location, review_external_id: str, text: str) -> dict:
    return _api(db, conn, "PUT", f"{_reviews_url(loc)}/{review_external_id}/reply", json={"comment": text})


def _ts(value: str | None) -> datetime | None:
    """RFC 3339 with up to nanosecond precision, e.g. 2024-05-01T10:00:00.123456789Z."""
    if not value:
        return None
    value = re.sub(r"(\.\d{6})\d+", r"", value).replace("Z", "+00:00")
    return datetime.fromisoformat(value)
