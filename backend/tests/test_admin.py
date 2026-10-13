"""Platform admin: rented businesses, client logins, pause, per-business AI keys."""

import httpx
import pytest

from app.config import get_settings
from app.models import AIKey
from app.services import ai
from app.services.ai import OpenAICompatibleProvider
from tests.conftest import make_client, register, system_session


def admin_client():
    c = make_client()
    r = c.post("/api/v1/auth/login", json={"username": "admin", "password": "admin"})
    assert r.status_code == 200 and r.json()["is_admin"] is True
    return c


def new_business(admin, name="Gupta Sweets", username="gupta", password="gupta-pass-1", plan="pro"):
    r = admin.post("/api/v1/admin/businesses", json={
        "name": name, "category": "Sweet shop", "google_review_url": "https://g.page/r/gupta/review",
        "client_username": username, "client_password": password, "plan": plan})
    assert r.status_code == 201, r.text
    return r.json()


def client_login(username="gupta", password="gupta-pass-1"):
    c = make_client()
    r = c.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return c


def test_admin_creates_business_with_client_and_qr():
    admin = admin_client()
    biz = new_business(admin)
    assert biz["clients"][0]["username"] == "gupta" and biz["qr_url"].startswith("http")
    assert [b["name"] for b in admin.get("/api/v1/admin/businesses").json()] == ["Gupta Sweets"]
    client = client_login()
    assert [b["name"] for b in client.get("/api/v1/businesses").json()] == ["Gupta Sweets"]
    assert client.get("/api/v1/auth/me").json()["is_admin"] is False


def test_client_sees_results_but_not_setup(monkeypatch):
    monkeypatch.setattr(get_settings(), "allow_signup", False)
    admin = admin_client()
    bid = new_business(admin)["id"]
    admin.post(f"/api/v1/businesses/{bid}/reviews/sample")
    client = client_login()
    B = f"/api/v1/businesses/{bid}"
    review_id = client.get(f"{B}/reviews").json()["items"][0]["id"]
    allowed = [("GET", f"{B}/reviews"), ("GET", f"{B}/analytics/overview"), ("GET", f"{B}/analytics/themes"),
               ("POST", f"{B}/insights"), ("GET", f"{B}/complaints"), ("POST", f"{B}/reports"), ("GET", f"{B}/reviews/export.csv")]
    for method, url in allowed:
        assert client.request(method, url, json={}).status_code < 300, (method, url)
    blocked = [("GET", f"{B}/links"), ("GET", f"{B}/locations"), ("PATCH", B), ("GET", f"{B}/members"),
               ("GET", f"{B}/usage"), ("GET", f"{B}/google"), ("POST", f"{B}/reviews/sample"),
               ("POST", f"{B}/reviews/{review_id}/responses/generate"), ("DELETE", B)]
    for method, url in blocked:
        assert client.request(method, url, json={"name": "x"}).status_code == 403, (method, url)
    # Admin endpoints don't even exist for clients.
    assert client.get("/api/v1/admin/businesses").status_code == 404
    assert client.post("/api/v1/businesses", json={"name": "Mine"}).status_code == 403


def test_clients_are_isolated_from_each_other():
    admin = admin_client()
    a = new_business(admin, "Shop A", "shopa")["id"]
    b = new_business(admin, "Shop B", "shopb")["id"]
    ca = client_login("shopa")
    assert ca.get(f"/api/v1/businesses/{b}/reviews").status_code == 404
    assert ca.get(f"/api/v1/businesses/{a}/reviews").status_code == 200


def test_usernames_are_unique_and_admin_is_reserved():
    admin = admin_client()
    new_business(admin)
    r = admin.post("/api/v1/admin/businesses", json={"name": "X", "client_username": "gupta", "client_password": "password-1"})
    assert r.status_code == 409
    r = admin.post("/api/v1/admin/businesses", json={"name": "X", "client_username": "admin", "client_password": "password-1"})
    assert r.status_code == 409
    r = admin.post("/api/v1/admin/businesses", json={"name": "X", "client_username": "Bad Name!", "client_password": "password-1"})
    assert r.status_code == 422


def test_pause_blocks_client_but_not_customers():
    admin = admin_client()
    biz = new_business(admin)
    client = client_login()
    B = f"/api/v1/businesses/{biz['id']}"
    assert admin.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"is_paused": True}).json()["is_paused"] is True
    r = client.get(f"{B}/reviews")
    assert r.status_code == 403 and "paused" in r.json()["detail"]
    assert admin.get(f"{B}/reviews").status_code == 200  # admin still manages it
    slug = biz["qr_url"].rsplit("/", 1)[1]
    assert make_client().post(f"/api/v1/public/links/{slug}/reviews", json={"rating": 2, "chips": ["staff"]}).status_code == 201
    admin.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"is_paused": False})
    assert client.get(f"{B}/reviews").json()["total"] == 1


def test_admin_resets_client_password_and_signs_them_out():
    admin = admin_client()
    biz = new_business(admin)
    client = client_login()
    uid = biz["clients"][0]["user_id"]
    assert admin.put(f"/api/v1/admin/businesses/{biz['id']}/clients/{uid}/password", json={"password": "brand-new-pass"}).status_code == 204
    assert client.get("/api/v1/auth/me").status_code == 401
    assert make_client().post("/api/v1/auth/login", json={"username": "gupta", "password": "gupta-pass-1"}).status_code == 401
    client_login(password="brand-new-pass")
    extra = admin.post(f"/api/v1/admin/businesses/{biz['id']}/clients", json={"username": "gupta-staff", "password": "staff-pass-1"})
    assert extra.status_code == 201
    assert admin.delete(f"/api/v1/admin/businesses/{biz['id']}/clients/{extra.json()['user_id']}").status_code == 204
    assert make_client().post("/api/v1/auth/login", json={"username": "gupta-staff", "password": "staff-pass-1"}).status_code == 401


def test_ai_keys_are_encrypted_and_fall_back_in_order(monkeypatch):
    admin = admin_client()
    biz = new_business(admin)
    K = f"/api/v1/admin/businesses/{biz['id']}/ai-keys"
    first = admin.post(K, json={"provider": "groq", "model": "llama-a", "api_key": "gsk_firstkey1111", "label": "Main"}).json()
    admin.post(K, json={"provider": "groq", "model": "llama-b", "api_key": "gsk_secondkey2222", "label": "Backup"})
    keys = admin.get(K).json()
    assert [k["label"] for k in keys] == ["Main", "Backup"] and keys[0]["key_hint"] == "1111"
    assert all("api_key" not in k and "api_key_enc" not in k for k in keys)
    with system_session() as db:
        assert "gsk_firstkey1111" not in db.get(AIKey, first["id"]).api_key_enc

    seen = []

    def groq(request):
        key = request.headers["authorization"]
        seen.append(key)
        if key.endswith("1111"):
            return httpx.Response(401, json={"error": "invalid key"})
        return httpx.Response(200, json={"model": "llama-b", "choices": [{"message": {"content":
                              '{"suggestions": ["Friendly staff.", "Nice.", "Good."]}'}, "finish_reason": "stop"}]})

    monkeypatch.setattr(OpenAICompatibleProvider, "transport", httpx.MockTransport(groq))
    slug = biz["qr_url"].rsplit("/", 1)[1]
    r = make_client().post(f"/api/v1/public/links/{slug}/suggestions", json={"rating": 5, "liked": ["staff"]})
    assert r.json()["suggestions"][0] == "Friendly staff."
    assert seen == ["Bearer gsk_firstkey1111", "Bearer gsk_secondkey2222"]
    keys = admin.get(K).json()
    assert keys[0]["last_error"] and keys[1]["last_used_at"] and not keys[1]["last_error"]
    assert admin.delete(f"{K}/{first['id']}").status_code == 204
    assert len(admin.get(K).json()) == 1


def test_ai_key_validation():
    admin = admin_client()
    K = f"/api/v1/admin/businesses/{new_business(admin)['id']}/ai-keys"
    assert admin.post(K, json={"provider": "openai_compatible", "model": "m", "api_key": "sk-12345678"}).status_code == 422
    assert admin.post(K, json={"provider": "magic", "model": "m", "api_key": "sk-12345678"}).status_code == 422
    assert admin.post(K, json={"provider": "openai_compatible", "model": "m", "api_key": "sk-12345678",
                                "base_url": "http://evil.example.com/v1"}).status_code == 422


def test_signup_closed_by_default(monkeypatch, client):
    monkeypatch.setattr(get_settings(), "allow_signup", False)
    r = client.post("/api/v1/auth/register", json={"email": "x@example.com", "password": "password-123", "name": "X"})
    assert r.status_code == 403


def test_weak_admin_password_refused_in_production(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "environment", "production")
    assert make_client().post("/api/v1/auth/login", json={"username": "admin", "password": "admin"}).status_code == 401
    monkeypatch.setattr(s, "admin_password", "a-long-strong-admin-pass")
    assert make_client().post("/api/v1/auth/login", json={"username": "admin", "password": "a-long-strong-admin-pass"}).status_code == 200


def test_admin_password_follows_env(monkeypatch):
    admin_client()  # creates the admin with "admin"
    monkeypatch.setattr(get_settings(), "admin_password", "rotated-password")
    assert make_client().post("/api/v1/auth/login", json={"username": "admin", "password": "admin"}).status_code == 401
    assert make_client().post("/api/v1/auth/login", json={"username": "admin", "password": "rotated-password"}).status_code == 200


def test_partner_admin_kill_switch():
    admin = admin_client()
    assert admin.get("/api/v1/auth/me").json()["is_main_admin"] is True
    r = admin.post("/api/v1/admin/partners", json={"username": "partner", "password": "partner-pass-1", "name": "Rahul"})
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    partner = client_login("partner", "partner-pass-1")
    me = partner.get("/api/v1/auth/me").json()
    assert me["is_admin"] is True and me["is_main_admin"] is False
    biz = new_business(partner)  # the money side: shops, plans, pausing
    assert partner.patch(f"/api/v1/admin/businesses/{biz['id']}", json={"plan": "pro"}).status_code == 200
    # A partner can't manage partners, so can't switch themselves back on or lock you out.
    assert partner.get("/api/v1/admin/partners").status_code == 403
    assert partner.patch(f"/api/v1/admin/partners/{pid}", json={"is_active": True}).status_code == 403
    assert partner.post("/api/v1/admin/partners", json={"username": "x-partner", "password": "partner-pass-1"}).status_code == 403
    main_id = admin.get("/api/v1/auth/me").json()["id"]
    assert admin.patch(f"/api/v1/admin/partners/{main_id}", json={"is_active": False}).status_code == 404
    # Kill switch: signed out at once and can't sign back in.
    assert admin.patch(f"/api/v1/admin/partners/{pid}", json={"is_active": False}).json()["is_active"] is False
    assert partner.get("/api/v1/admin/businesses").status_code == 401
    assert make_client().post("/api/v1/auth/login", json={"username": "partner", "password": "partner-pass-1"}).status_code == 401
    # Shops they created keep running; switching back on restores access.
    assert client_login().get("/api/v1/businesses").status_code == 200
    admin.patch(f"/api/v1/admin/partners/{pid}", json={"is_active": True})
    assert client_login("partner", "partner-pass-1").get("/api/v1/admin/businesses").status_code == 200


def test_partner_cannot_take_over_admin_logins():
    admin = admin_client()
    main_id = admin.get("/api/v1/auth/me").json()["id"]
    admin.post("/api/v1/admin/partners", json={"username": "partner", "password": "partner-pass-1"})
    other = admin.post("/api/v1/admin/partners", json={"username": "partner2", "password": "partner-pass-2"}).json()["id"]
    partner = client_login("partner", "partner-pass-1")
    bid = new_business(partner)["id"]
    for email, uid in (("admin@local.invalid", main_id), ("partner2", other)):
        # Making an admin look like a shop login must not unlock the shop-login password reset or removal.
        partner.post(f"/api/v1/businesses/{bid}/members", json={"email": email, "role": "viewer"})
        assert partner.put(f"/api/v1/admin/businesses/{bid}/clients/{uid}/password", json={"password": "taken-over-1"}).status_code == 404
        assert partner.delete(f"/api/v1/admin/businesses/{bid}/clients/{uid}").status_code == 404
    # The main admin signs in only with the env username/password, never by its stored login name.
    with system_session() as db:
        from app.models import User
        from app.security import hash_password
        db.get(User, main_id).password_hash = hash_password("taken-over-1")
        db.commit()
    r = make_client().post("/api/v1/auth/login", json={"username": "admin@local.invalid", "password": "taken-over-1"})
    assert r.status_code == 401
    assert admin_client().get("/api/v1/auth/me").json()["is_main_admin"] is True


# --- A rogue partner: every attack below must fail --------------------------------------------------------


@pytest.fixture
def rogue():
    admin = admin_client()
    pid = admin.post("/api/v1/admin/partners", json={"username": "partner", "password": "partner-pass-1"}).json()["id"]
    return admin, client_login("partner", "partner-pass-1"), pid


def test_server_setting_switches_partners_off_without_signing_in(rogue, monkeypatch):
    admin, partner, _ = rogue
    monkeypatch.setattr(get_settings(), "partners_disabled", True)
    assert partner.get("/api/v1/admin/businesses").status_code == 401
    assert make_client().post("/api/v1/auth/login", json={"username": "partner", "password": "partner-pass-1"}).status_code == 401
    assert admin.get("/api/v1/admin/partners").json()[0]["blocked_by_setting"] is True
    assert admin.get("/api/v1/admin/businesses").status_code == 200  # you are unaffected


def test_logins_a_partner_knows_are_listed_and_can_be_rotated(rogue):
    admin, partner, pid = rogue
    mine = new_business(admin, "Real Shop", "realowner", "real-pass-123")
    partner.put(f"/api/v1/admin/businesses/{mine['id']}/clients/{mine['clients'][0]['user_id']}/password", json={"password": "stolen-pass-1"})
    theirs = new_business(partner, "Partner Shop", "backdoor", "backdoor-pass-1")
    # Signing in as an owner and changing its password doesn't hide it from the list.
    hidden = new_business(partner, "Hidden Shop", "hidden", "hidden-pass-1")
    client_login("hidden", "hidden-pass-1").post("/api/v1/auth/change-password",
                                                 json={"current_password": "hidden-pass-1", "new_password": "only-i-know-1"})
    mine2 = new_business(admin, "Untouched Shop", "untouched", "untouched-pass-1")
    admin.patch(f"/api/v1/admin/partners/{pid}", json={"is_active": False})
    assert admin.get("/api/v1/admin/partners").json()[0]["known_logins"] == ["backdoor", "hidden", "realowner"]
    rotated = admin.post(f"/api/v1/admin/partners/{pid}/logins/reset").json()
    assert {r["username"]: r["businesses"] for r in rotated} == {
        "backdoor": ["Partner Shop"], "hidden": ["Hidden Shop"], "realowner": ["Real Shop"]}
    for username, old in (("realowner", "stolen-pass-1"), ("backdoor", "backdoor-pass-1"), ("hidden", "only-i-know-1")):
        assert make_client().post("/api/v1/auth/login", json={"username": username, "password": old}).status_code == 401
    new = next(r for r in rotated if r["username"] == "realowner")["password"]
    assert client_login("realowner", new).get("/api/v1/businesses").status_code == 200
    assert client_login("untouched", "untouched-pass-1")  # a login only you set is left alone
    assert admin.get("/api/v1/admin/partners").json()[0]["known_logins"] == []
    assert theirs and hidden and mine2


def test_partner_cannot_delete_a_shop_but_you_can(rogue):
    admin, partner, _ = rogue
    bid = new_business(admin)["id"]
    assert partner.delete(f"/api/v1/businesses/{bid}").status_code == 403
    assert admin.delete(f"/api/v1/businesses/{bid}").status_code == 204


@pytest.mark.parametrize("url", ["http://localhost@169.254.169.254", "https://localhost@169.254.169.254", "https://10.0.0.5",
                                 "https://[::1]/v1", "http://localhost.evil.example", "https://metadata.google.internal", "https://intranet",
                                 "https://127.1/v1", "https://0x7f.0.0.1/v1", "https://2130706433/v1"])
def test_ai_keys_are_yours_and_cannot_reach_internal_addresses(rogue, url):
    admin, partner, _ = rogue
    bid = new_business(admin)["id"]
    body = {"provider": "openai_compatible", "model": "m", "api_key": "k" * 10, "base_url": "https://openrouter.ai/api/v1"}
    assert partner.post(f"/api/v1/admin/businesses/{bid}/ai-keys", json=body).status_code == 403
    assert partner.get(f"/api/v1/admin/businesses/{bid}/ai-keys").status_code == 403
    assert admin.post(f"/api/v1/admin/businesses/{bid}/ai-keys", json={**body, "base_url": url}).status_code == 422
    assert admin.post(f"/api/v1/admin/businesses/{bid}/ai-keys", json=body).status_code == 201


def test_partner_cannot_create_a_lookalike_of_your_username(rogue, monkeypatch):
    _, partner, _ = rogue
    monkeypatch.setattr(get_settings(), "admin_username", "Boss")
    biz = new_business(partner)
    r = partner.post(f"/api/v1/admin/businesses/{biz['id']}/clients", json={"username": "boss", "password": "boss-pass-12"})
    assert r.status_code == 409


def test_partner_cannot_mint_an_owner_login_to_delete_shops(rogue):
    admin, partner, _ = rogue
    biz = new_business(admin, "Real Shop", "realowner", "real-pass-123")
    B = f"/api/v1/businesses/{biz['id']}"
    r = partner.post(f"/api/v1/admin/businesses/{biz['id']}/clients", json={"username": "backdoor", "password": "backdoor-pass-1"})
    uid = r.json()["user_id"]
    # Shop logins are read-only; a partner can't raise one (or add anyone) to manager/owner.
    assert partner.patch(f"{B}/members/{uid}", json={"email": "backdoor@x.co", "role": "owner"}).status_code == 403
    assert partner.post(f"{B}/members", json={"email": "someone@example.com", "role": "owner"}).status_code == 403
    assert client_login("backdoor", "backdoor-pass-1").delete(B).status_code in (403, 404)
    assert [b["name"] for b in admin.get("/api/v1/admin/businesses").json()].count("Real Shop") == 1


def test_logins_with_unknown_history_show_for_every_partner(rogue):
    admin, _, pid = rogue
    pid2 = admin.post("/api/v1/admin/partners", json={"username": "partner2", "password": "partner-pass-2"}).json()["id"]
    uid = new_business(admin, "Old Shop", "oldowner", "old-pass-123")["clients"][0]["user_id"]
    with system_session() as db:
        from app.models import User
        db.get(User, uid).credentials_by = None  # created before tracking existed
        db.commit()
    known = {p["id"]: p["known_logins"] for p in admin.get("/api/v1/admin/partners").json()}
    assert known[pid] == ["oldowner"] and known[pid2] == ["oldowner"]
    admin.post(f"/api/v1/admin/partners/{pid2}/logins/reset")
    assert all(p["known_logins"] == [] for p in admin.get("/api/v1/admin/partners").json())


def test_partner_creating_a_shop_does_not_become_its_owner_member(rogue):
    admin, partner, _ = rogue
    bid = partner.post("/api/v1/businesses", json={"name": "Partner Made", "category": "x"}).json()["id"]
    from app.models import Membership
    with system_session() as db:
        assert db.query(Membership).filter_by(business_id=bid).count() == 0
    assert partner.get(f"/api/v1/businesses/{bid}").status_code == 200  # still manages it as an admin
