# Google Business Profile setup

ReviewPilot works **without** any Google API access: owners paste their Google review link (for the QR page) and can
import reviews from CSV. Connecting Google adds automatic review sync and publishing replies from the dashboard.

Everything below uses Google's official APIs and OAuth. There is no scraping.

## What depends on Google approval

| Feature | Needs |
|---|---|
| QR page → "open Google to post review" | Nothing. Just the review link |
| Sync reviews, ratings, reply status | OAuth client + **Business Profile API access approved for your Cloud project** |
| Publish owner replies | Same as above; the connected Google account must be an owner/manager of the location |

Google grants Business Profile API access per Cloud project, on request. Until it's approved, API calls return 403 and
the app shows: *"Google denied access. Your project may not have Business Profile API access approved…"*.
Not every business account or location is eligible (e.g. unverified or suspended locations).

## 1. Create the Google Cloud project and request API access

1. Create a project at <https://console.cloud.google.com>.
2. Request Business Profile API access using Google's access request form (linked from the
   [Business Profile APIs prerequisites page](https://developers.google.com/my-business/content/prereqs)). Use the
   same project. Approval can take a while. Check your project's quota page: before approval the quota is 0 QPM.
3. After approval, **enable** these APIs in *APIs & Services → Library*:
   - My Business Account Management API
   - My Business Business Information API
   - Google My Business API (v4: reviews and replies)

## 2. OAuth consent screen

*APIs & Services → OAuth consent screen*:

- User type **External** (for shop owners outside your organisation).
- Add the scope `https://www.googleapis.com/auth/business.manage` (plus `openid` and `email`, which the app uses to
  show which Google account is connected).
- `business.manage` is a sensitive scope. Before going to production, submit the app for **verification**. While in
  "Testing", only the test users you list can connect.

## 3. OAuth client

*APIs & Services → Credentials → Create credentials → OAuth client ID → Web application*:

- **Authorized redirect URI:** `{API_BASE_URL}/api/v1/google/callback`
  - local dev (Vite proxy): `http://localhost:5173/api/v1/google/callback`
  - docker compose: `http://localhost:8080/api/v1/google/callback`
  - production: `https://app.yourdomain.com/api/v1/google/callback`

`API_BASE_URL` must be the **browser-facing origin that serves `/api`**, normally the same origin as the web app
(see README → Deployment). The callback needs the user's session cookie, so it must be first-party.

## 4. Configure the backend

```env
GOOGLE_CLIENT_ID=xxxxxxxx.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=xxxxxxxx
TOKEN_ENCRYPTION_KEY=<Fernet key>   # required in production; tokens are encrypted at rest with it
API_BASE_URL=https://app.yourdomain.com
```

Generate the encryption key with
`python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`.
**Don't change it later:** stored tokens would become undecryptable and owners would have to reconnect.

## 5. Connect a business (owner)

1. *Settings → Google Business Profile → Connect Google*. Sign in with the Google account that manages the profile and
   allow access.
2. *Find my Google locations* → choose the matching Google location for each branch. The Google review link is filled
   in automatically if it was empty.
3. *Sync reviews now*. Re-syncs update existing rows (unique per location + Google review ID), so they never duplicate.

For periodic syncing, schedule `python -m app.tasks sync-all` (e.g. every 3–6 hours) on the backend host.

## How tokens are handled

- Access and refresh tokens are encrypted with Fernet (`TOKEN_ENCRYPTION_KEY`) before storage and never logged.
- Access tokens are refreshed automatically shortly before expiry.
- If Google answers `invalid_grant` or `401` (the owner revoked access, changed their password, or the refresh token
  expired), the connection is marked **revoked**. Syncing and publishing stop with a clear "reconnect" message, and the
  dashboard shows a banner.
- *Disconnect* calls Google's revoke endpoint, then deletes the tokens.
- Calls use 20 s timeouts and retry 429/5xx up to 3 times, honouring `Retry-After` (capped at 30 s). Quota exhaustion is
  reported to the owner instead of retrying forever.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| "Google integration isn't set up on this server" | `GOOGLE_CLIENT_ID`/`SECRET` not set |
| `redirect_uri_mismatch` on Google's page | Redirect URI in Cloud Console ≠ `{API_BASE_URL}/api/v1/google/callback` |
| "Permission to manage your Business Profile was not granted" | The user unticked the Business Profile permission |
| Sync fails with "Google denied access…" | API access not approved yet, or that Google account doesn't manage the location |
| Status "Needs reconnecting" | Access revoked/expired. The owner clicks *Reconnect Google* |
| No locations found | The Google account has no Business Profile locations, or they're under a different account |
