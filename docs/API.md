# API reference

Base path: `/api/v1`. Interactive OpenAPI docs are served at **`/api/docs`** (schema at `/api/openapi.json`)
whenever the backend runs. This page summarises the endpoints and the rules that apply to all of them.

## Conventions

- **Auth:** an opaque session token in an `HttpOnly`, `SameSite=Lax` cookie named `session` (set by register/login).
  Only a SHA-256 of the token is stored server-side; sessions are revocable.
- **CSRF:** every non-GET request under `/api/` must send `X-Requested-With: fetch`. Browsers can't add that header
  cross-site without a CORS preflight, which the CORS policy refuses for unknown origins.
- **Tenancy:** everything under `/businesses/{business_id}` checks that the caller is a member. Non-members get **404**
  (so IDs can't be probed). Child objects are always looked up *within* that business. On Postgres, row-level
  security enforces the same rule in the database.
- **Roles:** `viewer` (read) < `manager` (operate: replies, imports, settings, insights) < `owner` (team, Google
  connection, delete business). Insufficient role → **403**.
- **Errors:** `{"detail": "human-readable message"}`; validation errors are FastAPI's standard 422 list.
- **Pagination:** `page` (1-based) and `page_size` (≤ 100) → `{items, total, page, page_size}`.
- **Dates:** filter params `date_from` / `date_to` are inclusive calendar days in IST (`YYYY-MM-DD`). Timestamps in
  responses are ISO 8601 UTC.
- **Rate limits:** 429 with a message. See "Limits" below.

## Auth

| Method | Path | Notes |
|---|---|---|
| POST | `/auth/register` | `{email, password (8–128), name}` → user, sets cookie |
| POST | `/auth/login` | `{email, password}` → user, sets cookie. Same error for wrong password/unknown email |
| POST | `/auth/logout` | Deletes the session |
| GET / PATCH | `/auth/me` | Current user / update `{name}` |
| POST | `/auth/change-password` | `{current_password, new_password}`. Signs out other devices |
| POST | `/auth/password-reset/request` | `{email}` → always 202 (no account enumeration). 1-hour single-use link |
| POST | `/auth/password-reset/confirm` | `{token, password}`. Revokes all sessions |

## Businesses, team, locations, QR links

| Method | Path | Role |
|---|---|---|
| GET / POST | `/businesses` | (signed in) list mine / create (also creates a default location + QR link) |
| GET / PATCH / DELETE | `/businesses/{id}` | viewer / manager / owner |
| PUT / DELETE | `/businesses/{id}/logo` | manager. PNG/JPEG/WebP ≤ 512 KB, checked by magic bytes; SVG rejected |
| GET | `/businesses/{id}/usage` | viewer. AI requests today vs. plan limit, last-30-day breakdown |
| GET / POST | `/businesses/{id}/members` | viewer / owner (`{email, role}`; the user must have an account) |
| PATCH / DELETE | `/businesses/{id}/members/{user_id}` | owner. The last owner can't be removed or demoted |
| GET / POST | `/businesses/{id}/locations` | viewer / manager (each new location gets a QR link) |
| PATCH | `/businesses/{id}/locations/{location_id}` | manager. `google_review_url` must be an https Google link |
| GET / POST | `/businesses/{id}/links` | viewer / manager |
| PATCH | `/businesses/{id}/links/{link_id}` | manager. `{label?, is_active?}` |
| GET | `/businesses/{id}/links/{link_id}/qr?format=png\|svg\|pdf` | viewer. `pdf` = printable A5 counter card |

## Reviews and replies

| Method | Path | Role |
|---|---|---|
| GET | `/businesses/{id}/reviews` | viewer. Filters: `rating` (repeatable), `sentiment`, `date_from`, `date_to`, `responded`, `q` (text/author search), `location_id`, `source` (`google`/`csv`/`sample`), `theme`, `sort` (`newest`/`oldest`/`lowest`/`highest`) |
| GET | `/businesses/{id}/reviews/export.csv` | viewer. Same filters. UTF-8 with BOM; formula injection neutralised |
| GET | `/businesses/{id}/reviews/{review_id}` | viewer. Includes reply drafts |
| POST | `/businesses/{id}/reviews/{review_id}/responses/generate` | manager. `{tone?, language?}` → AI **draft** (never auto-published) |
| POST | `/businesses/{id}/reviews/{review_id}/responses` | manager. `{text}` manual draft |
| PATCH / DELETE | `/businesses/{id}/responses/{response_id}` | manager. Published replies are immutable here |
| POST | `/businesses/{id}/responses/{response_id}/publish` | manager. Google-synced reviews only, with an active Google connection |
| POST | `/businesses/{id}/reviews/import` | manager. multipart `file` (+ optional `location_id`). ≤ 5 MB / 20k rows |
| POST / DELETE | `/businesses/{id}/reviews/sample` | manager. Load / remove clearly-labelled sample reviews |

## Analytics, insights, feedback, reports

| Method | Path | Role |
|---|---|---|
| GET | `/businesses/{id}/analytics/overview` | viewer. Totals, average, distribution, sentiment, zero-filled weekly/monthly series, sentiment change, reply rate (Google reviews only, else `null`), recent reviews, QR funnel, data sources |
| GET | `/businesses/{id}/analytics/themes` | viewer. Observed topic counts with excerpts + frequent terms |
| POST | `/businesses/{id}/insights` | manager. `{date_from?, date_to?, location_id?}` → AI interpretation; every item cites review IDs that are verified to exist |
| GET | `/businesses/{id}/insights/latest` | viewer |
| GET | `/businesses/{id}/feedback` | viewer. `status=new\|resolved`, paginated |
| PATCH | `/businesses/{id}/feedback/{feedback_id}` | manager. `{status}` |
| POST / GET | `/businesses/{id}/reports` | viewer. Queue a PDF report job (202) / list recent |
| GET | `/businesses/{id}/jobs/{job_id}` | viewer. Status of report or sync jobs |
| GET | `/businesses/{id}/reports/{job_id}/download` | viewer. 409 until ready |

## Google Business Profile

| Method | Path | Role |
|---|---|---|
| GET | `/businesses/{id}/google` | viewer. `{configured, status, google_email, last_error, linked_locations}` |
| POST | `/businesses/{id}/google/connect` | owner → `{auth_url}` (signed, expiring `state`) |
| GET | `/google/callback` | OAuth redirect target; requires the same signed-in owner |
| DELETE | `/businesses/{id}/google` | owner. Revokes the token at Google and deletes it locally |
| GET | `/businesses/{id}/google/locations` | manager. Accounts + locations visible to the connected Google account |
| POST / DELETE | `/businesses/{id}/locations/{location_id}/google` | manager. Link/unlink `{account_name, location_name, review_url?}` |
| POST | `/businesses/{id}/google/sync` | manager → job (202). Idempotent upsert by Google review ID |

Status codes worth handling: **503** = Google not configured on the server; **409** = not connected, or access revoked/expired
(reconnect); **502** = Google returned an error (message explains, e.g. API access not approved).

## Public (customer QR page, no auth)

| Method | Path | Notes |
|---|---|---|
| GET | `/public/links/{slug}` | Business display info + Google review URL. 404 if unknown/disabled. Counts a page open |
| POST | `/public/links/{slug}/draft` | `{rating 1–5, text ≤ 1000, language en/hi/bn, tone}` → `{draft, generic}`. Empty text → rating-only generic draft, no AI call |
| POST | `/public/links/{slug}/feedback` | `{rating, message ≤ 2000, contact?}`. Private note to the owner |
| POST | `/public/links/{slug}/events` | `{type: "google_click"}`. Counts taps on the Google button |
| GET | `/public/businesses/{id}/logo` | Logo image |

## Limits

| What | Limit |
|---|---|
| Login | 20 / 15 min per IP and 10 / 15 min per email |
| Register | 10 / hour per IP |
| Password reset | 5 requests / hour per IP |
| Customer drafts | 6 / min and 40 / day per IP; 120 / hour per QR link |
| Private feedback | 5 / 10 min per IP |
| AI requests (all kinds) | per business per day by plan: free 300, pro 3000 |
| Insights | 10 / hour per business |
| PDF reports | 20 / hour per business |

Rate limits are in-process (per worker). Move to Redis before running several API instances.
