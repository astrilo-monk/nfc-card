# ReviewPilot

Google review collection and reputation management for local shops in India.

- **Customers** scan a QR code and tap stars (English, Hindi or Bengali; no login).
  4–5 stars: tap what they liked, pick one of 3 suggested reviews (or write their own), copy, and post it
  **themselves** on Google. 1–3 stars: tick what went wrong (staff, billing, food…) and it goes to the owner as a
  complaint, saved as "Customer N", with a small optional link to Google.
- **Clients** (shops renting the product) get a read-only dashboard: reviews from the QR page and Google, insights,
  complaints they can mark resolved, and PDF/CSV reports.
- **You (admin)** create shops and their logins, print QR codes, pause shops, and add per-shop AI keys, all on the
  website. One deployment serves every shop: see [docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md).

```
frontend/   React + TypeScript + Vite + Tailwind + TanStack Query + Recharts
backend/    FastAPI + SQLAlchemy + Alembic + Pydantic (Python 3.10+)
docs/       API reference, Google setup, QR code guide
```

## Quick start

### Option A: Docker (full stack, Postgres with row-level security)

```bash
cp .env.example .env
# edit .env: set SECRET_KEY, POSTGRES_SUPERUSER_PASSWORD, APP_DB_PASSWORD,
# and PUBLIC_APP_URL=API_BASE_URL=http://localhost:8080, CORS_ORIGINS=["http://localhost:8080"]
docker compose up --build
```

Open <http://localhost:8080>. API docs: <http://localhost:8080/api/docs>.

### Option B: local development

Backend (SQLite by default, no other services needed):

```bash
cd backend
python -m venv .venv && .venv/bin/pip install -r requirements-dev.txt   # Windows: .venv\Scripts\pip
cp ../.env.example .env        # then set DATABASE_URL=sqlite:///./dev.db and SECRET_KEY
.venv/bin/alembic upgrade head
.venv/bin/uvicorn app.main:app --reload --port 8000
```

Frontend (proxies `/api` to `localhost:8000`, so cookies stay same-origin):

```bash
cd frontend
npm ci
npm run dev            # http://localhost:5173
```

To develop against Postgres instead: `docker compose up -d db` and use
`DATABASE_URL=postgresql+psycopg://reviewapp:<APP_DB_PASSWORD>@localhost:5432/reviewpilot`.

With `AI_PROVIDER=mock` (the default), nothing calls a paid API. The mock tidies the customer's own text, uses
templates for replies, and derives insights from observed counts. For real AI set `AI_PROVIDER=groq`,
`AI_API_KEY=gsk_…`, `AI_MODEL=llama-3.3-70b-versatile`. Any OpenAI-compatible vendor (`openai`,
`openai_compatible` + `AI_BASE_URL`) or `anthropic` works the same way, by configuration only.

## Tests

```bash
cd backend && .venv/bin/python -m pytest              # 84 tests, SQLite, no network
cd frontend && npm test                               # 15 tests (Vitest + Testing Library)
```

Run the backend suite against Postgres **with RLS enforced** (connects as the non-superuser app role and applies the
real migrations):

```bash
docker compose up -d db
TEST_DATABASE_URL=postgresql+psycopg://reviewapp:<APP_DB_PASSWORD>@localhost:5432/reviewpilot \
  .venv/bin/python -m pytest                          # 89 tests incl. 5 RLS tests
```

⚠️ This truncates that database. Use a dev DB.

Coverage includes authentication and password reset; business creation, membership and roles; tenant isolation
(every endpoint probed cross-tenant); QR routing; AI drafts (empty input, invented-number guard, AI failure, quotas,
rate limits); rating/input validation; CSV import (aliases, Indian date formats, de-duplication, bad files);
sentiment/theme analysis; reply generation and publishing; CSV/PDF exports (incl. Hindi/Bengali text);
Google OAuth, sync, token refresh/revocation, quota and permission errors (mocked Google); migrations; and the key
customer and owner UI flows.

## Configuration

All settings are environment variables; see [`.env.example`](.env.example). The ones that matter in production:

| Variable | Purpose |
|---|---|
| `ENVIRONMENT=production` | Enables startup checks (refuses weak `SECRET_KEY`, missing `TOKEN_ENCRYPTION_KEY`) |
| `SECRET_KEY` | 32+ random chars. Signs OAuth state |
| `TOKEN_ENCRYPTION_KEY` | Fernet key for Google tokens at rest |
| `DATABASE_URL` | Postgres, connecting as a **non-superuser** role (see RLS below) |
| `PUBLIC_APP_URL` | Origin of the web app. **Baked into printed QR codes**, so set it before printing |
| `API_BASE_URL` | Browser-facing origin serving `/api` (usually = `PUBLIC_APP_URL`). Used for the OAuth redirect |
| `CORS_ORIGINS` | JSON list of allowed origins |
| `COOKIE_SECURE=true` | Session cookie only over HTTPS |
| `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL` | AI vendor (`groq`, `openai`, `openai_compatible`, `anthropic`, `mock`). One key serves all businesses; keys stay on the server |
| `GOOGLE_CLIENT_ID/SECRET` | Optional Google Business Profile integration |
| `SMTP_*` | Password-reset emails. Without SMTP, links are only logged in development |

## Deployment

**Render (recommended, one service):** `render.yaml` + the root `Dockerfile` deploy the website and API as a single
service with a Postgres database. Step-by-step, including Groq and onboarding new customers:
**[docs/DEPLOY_RENDER.md](docs/DEPLOY_RENDER.md)**. One deployment serves every shop you sell to.

The app expects the web app and `/api` on the **same origin** (first-party session cookie, no third-party cookie
problems on Safari/Android). Two common setups:

**Single host (simplest):** run `docker compose` behind HTTPS (Caddy/Nginx/Cloudflare). The bundled `web`
container serves the SPA and proxies `/api` to the API container.

**Vercel (frontend) + Python host (backend: Render, Railway, Fly.io, a VM…):**
1. Deploy `backend/` with its Dockerfile. It runs `alembic upgrade head` on start. With several replicas, run
   migrations as a release step instead.
2. Use managed Postgres (Supabase, Neon, RDS…). Create a dedicated **non-superuser** role without `BYPASSRLS` that owns the
   database, as `docker/postgres-init.sh` does, and use it in `DATABASE_URL`. The Supabase `postgres` role bypasses
   RLS, so the database-layer isolation only holds with a separate role.
3. Deploy `frontend/` to Vercel (`npm run build`, output `dist`) with a `vercel.json` that proxies the API and
   falls back to the SPA:
   ```json
   { "rewrites": [
       { "source": "/api/:path*", "destination": "https://<your-api-host>/api/:path*" },
       { "source": "/((?!api/).*)", "destination": "/index.html" } ] }
   ```
4. Set `PUBLIC_APP_URL` and `API_BASE_URL` to the Vercel domain, `COOKIE_SECURE=true`, and add the Google redirect URI
   `https://<vercel-domain>/api/v1/google/callback`.
5. Behind a proxy, uvicorn runs with `--proxy-headers` so rate limits see real client IPs. Restrict
   `--forwarded-allow-ips` to your proxy in the Dockerfile if the API port is reachable directly.

**Scheduled tasks** (cron on the backend host or your platform's scheduler):

```bash
python -m app.tasks purge      # daily: retention rules (suggestion logs 30d, reports 30d, expired sessions)
python -m app.tasks sync-all   # every few hours: Google review sync for all connected businesses
```

Further guides: [Google OAuth & Business Profile setup](docs/GOOGLE_SETUP.md) ·
[Creating & printing QR codes](docs/QR_CODES.md) · [API reference](docs/API.md)

## Architecture notes

- **Tenant isolation, two layers.** (1) Every business-scoped route goes through one dependency (`app/deps.py:member`)
  that checks membership and role and 404s non-members; child objects are fetched with `get_owned`, which re-checks
  `business_id`. (2) On Postgres, tenant tables have RLS policies (`alembic/versions/0001_initial_schema.py`) keyed on
  a transaction-local `app.business_id` that the session sets (`app/db.py:set_tenant`), so a query that forgets its
  `WHERE business_id = …` still can't see other tenants' rows. System tasks explicitly opt into bypass.
- **AI behind an interface.** `app/services/ai.py` holds prompts, validation, quotas and usage logging. Providers only
  implement `complete_json(system, user, schema)`: `OpenAICompatibleProvider` (Groq, OpenAI, OpenRouter… via JSON mode,
  schema-checked), `AnthropicProvider` (structured outputs), and the deterministic `MockProvider`. Vendors are chosen
  by environment variables, so no code changes are needed per vendor.
- **Review integrity.** Suggestions use only the chips the customer tapped plus their own words; with nothing to go
  on, only rating-only sentences are offered (no AI call); options containing numbers the customer didn't give
  (prices, times) are dropped; nothing is ever posted for a customer; "opened Google" is reported as a click, never
  as a published review. 1–3 star customers are steered to the owner but keep a small link to Google: removing it
  entirely would be review gating under Google's policy.
- **Observed vs. interpreted.** Sentiment and topics come from a transparent lexicon + star rating
  (`app/services/analysis.py`), shown as *observed facts*. AI insights are labelled as interpretation, and every
  item must cite reviews that exist (ungrounded items are dropped server-side). The UI lets owners expand the evidence.
- **Data provenance.** Reviews carry `source` = `qr` | `google` | `csv` | `sample`; sample data is badged everywhere, and
  every report states its sources and date range. Reply rate is only computed from Google-synced reviews.
- **Background work.** PDF reports and Google syncs are rows in `jobs`, executed in-process after the response;
  jobs interrupted by a restart are marked failed on startup.

## Implemented features

- Registration, login, logout, password reset (email via SMTP), change password, scrypt hashing, HttpOnly sessions,
  CSRF header check, security headers, structured JSON logs (no query strings or tokens logged)
- Platform admin panel: create shops with client logins, pause/resume, reset passwords, per-shop AI keys with
  automatic fallback; clients get a read-only dashboard; public sign-up off by default; plan field + AI quotas
- Locations (branches) with their own Google review link and QR codes; QR PNG/SVG and printable A5 PDF card;
  enable/disable codes; per-code funnel counts
- Customer page: mobile-first, English/Hindi/Bengali; 4–5 stars → liked-chips → 3 suggestions → copy → Google;
  1–3 stars → problem chips → owner (stored as "Customer N")
- Review list with search, filters (stars, sentiment, topic, reply status, source, dates), sorting, pagination;
  detail drawer; AI or manual reply drafts with edit/copy/delete; publish to Google for synced reviews
- Overview: KPIs, reviews per week/month, rating trend, distribution, sentiment and its change, recent reviews,
  unresolved feedback, QR funnel; getting-started checklist when empty
- Insights: observed topic praise/complaint bars, frequent terms, complaint excerpts; AI summary, compliments,
  complaints, operational issues, products/services and prioritised actions, all with expandable evidence
- Complaints page (1–3 star QR reviews with ticked problems) with resolve/reopen
- Reports: CSV export (Excel-friendly UTF-8, formula-injection safe) and PDF report jobs with date-range filters,
  data coverage, themes, excerpts, trends and actions; handles empty periods; Hindi/Bengali text renders correctly
- Google Business Profile: OAuth (offline, signed state), encrypted tokens, refresh, revocation handling, location
  linking, paginated idempotent sync, reply publishing, quota/timeout/retry handling; CSV import fallback
- Retention purge, AI usage tracking, audit events

## External prerequisites

| Needed for | What |
|---|---|
| Real AI drafts/insights | An API key from Groq (or another supported vendor); usage is billed by that vendor |
| Google review sync & reply publishing | Google Cloud project with **approved** Business Profile API access, OAuth client, verified consent screen for production |
| Password-reset emails | An SMTP provider |
| Production | HTTPS, managed Postgres with a non-superuser app role |

## Known limitations

- Rate limits are in-memory per process, and background jobs run in the API process. Before scaling to several
  instances, move limits to Redis and jobs to a queue (arq/RQ). Both spots are marked with `ponytail:` comments.
- Sentiment/topic detection is keyword-based (English, common Indian-English and a few romanized Hindi words). It's
  transparent but misses sarcasm and much Hindi/Bengali-script text. AI insights cover the nuance.
- Mock-provider replies are English templates; real Hindi/Bengali replies need a real AI provider (e.g. Groq).
- The same review imported via CSV *and* synced from Google is stored twice (de-duplication is per source).
- Client logins are created by the admin (no self sign-up or email invitations).
- QR "page opens" count page loads, not unique people. The app cannot verify that a customer actually posted on Google.
- Logos and generated PDFs are stored in Postgres (fine at shop scale; move to S3-compatible storage if they grow).
- Subscriptions/billing are not implemented beyond the `plan` field and its AI limits.
- Dashboard UI is English; the customer page is English/Hindi/Bengali.
