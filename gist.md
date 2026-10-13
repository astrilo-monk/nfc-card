# ReviewPilot: the whole app in one read

## 1. What it is, in one paragraph

ReviewPilot helps small local shops in India get more **Google reviews** and learn from customer feedback. The shop
puts a **QR code** on its counter. A customer scans it, taps 1–5 stars, and:

- **Happy (4–5 stars):** taps what they liked, gets 3 ready-written review options (made by AI from *their* choices),
  picks one, and the app copies it and opens the shop's Google review page so the customer can paste and post it
  **themselves**.
- **Unhappy (1–3 stars):** ticks what went wrong (staff, billing, food…) and the complaint goes **privately to the
  shop owner** instead. A small "you can also post on Google" link stays visible, because hiding it would break
  Google's rules.

The shop owner logs in to a dashboard with their reviews, charts, AI insights, complaints and PDF reports. You, the
**admin**, rent this product to many shops from **one deployment**: you create each shop and its login, print its QR
code, and can pause it if the rent isn't paid.

---

## 2. The three kinds of people

| Who | How they get in | What they can do |
|---|---|---|
| **Customer** | Scans a QR code. No login, no account. | Rate, pick or write a review, post on Google, or send a complaint to the owner. |
| **Client** (shop owner renting the product) | Username + password the admin created. | Read-only dashboard for **their own shop only**: Overview, Reviews, Insights, Complaints (can mark resolved), Reports. Cannot see QR codes, Settings, AI keys or other shops. |
| **Admin** (you) | `ADMIN_USERNAME` / `ADMIN_PASSWORD` from the server's environment. | Everything: create shops and client logins, reset passwords, pause shops, print QR codes, edit settings, add per-shop AI keys, add partner admins. |

There is a fourth, optional role: **partner admins**. They're people you give admin access to (e.g. a sales partner).
They can do almost everything you can, **except**: manage AI keys, add/remove other partners, delete a business, or
change who has access to a business. You can switch any partner off instantly (see §8).

Inside a business there are also roles `owner > manager > viewer`. Clients created by the admin are always
**viewer** (read-only). `owner`/`manager` only matter if public sign-up is turned on (`ALLOW_SIGNUP=true`, off by
default).

---

## 3. The big picture

```
 Customer's phone                     One server (Render)                           Outside services
 ────────────────                     ───────────────────                           ────────────────
 scan QR ──► /r/abc12345 ──────────►  React website  (built files served by FastAPI)
                                      │
                                      ▼
                                      FastAPI backend  /api/v1/...  ──────────────► AI provider (Groq by default)
                                      │                                             Google Business Profile API
 Owner/admin browser ──► /app, /admin │                                             Google Places API (optional)
                                      ▼                                             SMTP (password reset emails)
                                      Postgres (Supabase) — every shop's data,
                                      kept apart by row-level security
```

- **Frontend:** React 19 + TypeScript + Vite + Tailwind + TanStack Query + Recharts (`frontend/`).
- **Backend:** Python FastAPI + SQLAlchemy + Alembic migrations + Pydantic (`backend/`).
- **Database:** Postgres in production (Supabase), SQLite for quick local development.
- **One service:** the root `Dockerfile` builds the React app and copies it into the Python image. FastAPI serves
  both the website and the API from the **same address**, so the login cookie is simple and works on every phone.

---

## 4. The customer journey, step by step (and what happens behind it)

Every shop location gets a QR code that points to `PUBLIC_APP_URL/r/{slug}`, where `slug` is a random 8-character
code (e.g. `/r/k3m9x2pq`). The slug never changes, so printed codes keep working forever.

1. **Customer scans the QR.** The phone opens `/r/{slug}`. The React page (`frontend/src/pages/ReviewPage.tsx`) calls
   `GET /api/v1/public/links/{slug}`. The backend (`backend/app/routers/public.py`) finds the link, returns the shop
   name, logo, brand colour, address, welcome message, Google review URL and default language, and adds 1 to the
   link's **page-open counter** (`scan_count`). The page is painted in the shop's brand colour.
2. **Language.** The customer can switch between **English, Hindi and Bengali** at the top (texts in
   `frontend/src/lib/i18n.ts`).
3. **Customer taps stars.**

**If 4 or 5 stars (happy path):**

4. They tap "what did you like?" chips: *staff, service, quality, price, speed, clean*.
5. They tap **Show options** (or **Write my own**). The page calls `POST /public/links/{slug}/suggestions` with the
   rating, chips, any text they typed, and the language.
6. The backend (`generate_suggestions` in `backend/app/services/ai.py`) builds **3 review options**:
   - If they ticked nothing and wrote nothing, there's nothing true to say, so **no AI is called**. It picks 3 random
     simple sentences like "Great experience at {Shop}." from a template list.
   - Otherwise it asks the AI for 3 options, each in a randomly chosen writing style, using **only** the chips and
     their own words. Different customers get different wording, because Google flags identical reviews.
   - **Honesty guard:** any option containing a number the customer never gave (a price, a time) is thrown away.
   - If the AI fails or returns junk, the customer silently gets template options. **This step never fails.**
   - The request is logged in `ai_drafts` (deleted after 30 days) and the link's `draft_count` goes up.
7. They pick an option (and can edit it in the text box).
8. They tap **Post on Google**. In that one tap the page:
   - copies the review text to the clipboard,
   - saves the review in our database (`POST /public/links/{slug}/reviews`, stored as source `qr`),
   - records a "Google click" (`google_click_count`),
   - opens the shop's Google review page in a new tab, where the customer pastes and posts.

   We **never** post on the customer's behalf, and we can't see whether they actually posted. "Opened Google" is
   always reported as a click, never as a published review.
   If the shop has no Google link saved, the button becomes **Send to the owner** instead.

**If 1, 2 or 3 stars (unhappy path):**

4. They tick problem chips: *staff, management, billing, owner, food, waiting, cleanliness, price*, and can add a note.
5. **Send to the owner** calls `POST /public/links/{slug}/reviews`. It's saved as a review with source `qr`, the
   author name **"Customer N"** (1, 2, 3… per shop, because customers never give a name), and the ticked chips in
   `issues`. It shows up on the owner's **Complaints** page.
6. A small "you can also post on Google" link stays at the bottom. Removing it completely would be **review gating**,
   which Google punishes (it can suspend the shop's profile).

**Abuse protection on these public endpoints** (per IP address): page loads 60/min; suggestions 6/min and 40/day,
plus 120/hour per QR code; submitting a review 5 per 10 minutes. These limits are kept in server memory.

---

## 5. The shop owner's dashboard

After login, a client lands on `/app`, which forwards them to their shop: `/app/b/{businessId}/overview`.
Admins go to `/admin` instead. Pages live in `frontend/src/pages/app/`.

| Page | What it shows | Backend |
|---|---|---|
| **Overview** | Total reviews, average rating, reviews per week/month, rating trend, star distribution, sentiment and how it changed (earlier half vs recent half), 5 latest reviews, open complaints count, **QR funnel** (page opens → AI options shown → Google clicks), Google connection status. A getting-started checklist when empty. | `GET /analytics/overview` → `services/stats.py` |
| **Reviews** | Every review from every source. Search, filters (stars, sentiment, topic, replied or not, source, dates), sort, pages. Click one for details. Admin can draft a reply (AI or manual), edit, copy, delete, and **publish to Google** for Google-synced reviews. | `routers/reviews.py` |
| **Insights** | Two clearly separated parts. **Observed facts**: per-topic praise/complaint bars, frequent words, example quotes. **AI interpretation**: summary, compliments, complaints, operational issues, products mentioned and prioritised actions. Every AI item can be expanded to show the actual reviews it's based on. | `GET /analytics/themes`, `POST /insights` |
| **Complaints** | The 1–3 star reviews from the QR page, with ticked problems. Mark resolved / reopen. | `routers/analytics.py` |
| **Reports** | Download CSV (opens cleanly in Excel) or generate a **PDF report** for a date range. | `GET /reviews/export.csv`, `POST /reports` |
| **QR codes** *(admin only)* | Each QR code with its counters. Download PNG, SVG, or a printable A5 PDF card. Create more codes (counter, bill folder, delivery bag…) or disable a lost one. | `routers/businesses.py` |
| **Settings** *(admin only)* | Tabs: Business profile (name, logo, colour, welcome message), Locations & review links (branches), Google Business Profile (connect, link, sync), Import reviews (CSV, sample data), AI preferences (default language, tones, usage), My account (name, password). | various |

If a business is **paused**, its clients get "This account is paused. Please contact your provider." The QR page keeps
working, so no customer feedback is lost while the shop sorts out payment.

---

## 6. Where reviews come from

Every review row has a `source`, and the UI and PDF reports always say where data came from.

| Source | How it arrives | Notes |
|---|---|---|
| `qr` | Our customer page (§4). | Author is "Customer N". 1–3 stars count as complaints. |
| `google` | Synced from **Google Business Profile** after the owner connects their Google account (OAuth). | Full history, includes owner replies. Only these reviews can be replied to from the app. Reply rate is only calculated from these. |
| `places` | **Google Places API** preview: as soon as a Google review link is saved, the app fetches up to **5** existing reviews (Google's limit). | Needs `GOOGLE_PLACES_API_KEY`. Deleted and replaced once a full Business Profile sync runs. |
| `csv` | Owner uploads a CSV file. | Flexible column names (`rating`/`stars`, `text`/`comment`…), Indian date formats (dd/mm/yyyy), max 5 MB / 20,000 rows, re-imports update rows instead of duplicating them. |
| `sample` | "Load sample data" button: 25 demo reviews. | Labelled "Sample data" everywhere; removable in one click. |

All writes (except QR submissions) go through one function, `upsert_review` in `backend/app/services/ingest.py`. It
matches on (location, source, external id), so syncing or importing twice **updates** instead of duplicating. Every
time a review is written it is also **analysed** (next section).

---

## 7. How reviews are understood: observed vs. AI

The app keeps two kinds of analysis apart so owners know which parts are facts and which are opinions.

### Observed (no AI, fully explainable): `backend/app/services/analysis.py`

- **Sentiment** (positive / neutral / negative): a word-list method. It counts positive words ("good", "polite",
  "accha", "badhiya"…) and negative words ("rude", "stale", "bekar"…), flips a word if "not/never/nahi" comes just
  before it, and blends that with the star rating (60% stars, 40% words).
- **Topics/themes**: 9 fixed topics (staff, service, pricing, waiting time, quality, cleanliness, stock & variety,
  payment, ambience), each triggered by keywords, including Indian-English and romanized Hindi ("bhaiya", "upi",
  "mrp"). Each topic in a review gets its own positive/negative direction, worked out sentence by sentence.
- **QR chips** map straight onto topics (e.g. "billing" → payment, negative), so ticked chips feed the same charts.
- **Frequent terms**: most-mentioned words and two-word phrases across reviews.

Limitation: it misses sarcasm and most text written in Hindi/Bengali script. The AI insights cover that nuance.

### AI (interpretation, clearly labelled): `backend/app/services/ai.py`

The AI is used for exactly three things:

1. **Customer review options** (§4): 3 options, only from the customer's own chips and words.
2. **Owner reply drafts**: a reply to a review, in a chosen tone (natural / concise / detailed / professional) and
   language. Rules in the prompt: never invent offers, refunds or facts; don't argue or admit legal liability;
   apologise and invite contact on negative reviews. A human always reviews it before anything is posted.
3. **Insights**: up to 150 reviews (ones with text and the newest first) are labelled `r1, r2, …` and sent to the
   AI. Every finding **must cite** the reviews that support it. The server **drops any finding whose citations don't
   point to real reviews**. Results are saved as an `insight_snapshot` and limited to 10 per hour per shop.

**Prompt-injection safety:** every prompt tells the model that review text is data, not instructions.

**Which AI is used: the fallback chain.** For each AI request, the app tries in order:

1. this shop's own extra AI keys (added by the main admin on the Admin page), in priority order;
2. then the server's default (`AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`).

If one fails or hits its limit, the next is tried. Supported providers: `groq` (default in production),
`openai`, any `openai_compatible` vendor (OpenRouter, Together, local Ollama…) via `AI_BASE_URL`, `anthropic`, and
`mock`. **Mock** is the default in development: it calls nothing, costs nothing, and gives predictable template
output. Switching vendors is configuration only, no code change.

**Limits and tracking:** each shop has a daily AI cap by plan (`free` = 300 requests/day, `pro` = 3000). Every call,
successful or not, is logged in `ai_usage` with token counts, shown under Settings → AI preferences.

---

## 8. The admin side

Admin page: `/admin` (`frontend/src/pages/app/Admin.tsx`, backend `backend/app/routers/admin.py`).

- **New business** in one step: creates the shop, its first location, its first QR code ("Counter QR"), and the
  owner's login. If a Google review link is given and a Places key is configured, it also starts fetching up to 5
  existing Google reviews in the background.
- **Per shop:** see review count and open complaints, add more client logins, reset a client's password (this signs
  them out everywhere), remove a login, pause/resume, change plan, open the shop's dashboard.
- **AI keys (main admin only):** add extra keys per shop. They're stored **encrypted**; only the last 4 characters are
  ever shown.
- **Main admin login:** there's no stored "admin password" you can change on the website. The real credentials are
  the `ADMIN_USERNAME` / `ADMIN_PASSWORD` environment variables. On login they're checked against the environment,
  and an internal account (`admin@local.invalid`) is created or updated to match. In production the password must be
  12+ characters and not "admin".

### Plans (Starter, Growth, Pro)

Every shop is on one plan, set on the Admin page (the plan picker on each shop, or when creating it). **Only admins can
change it**, the main admin and partner admins alike; shop logins can't reach `/admin`, and their own settings ignore a
`plan` field. The table lives in `backend/app/plans.py`; the API enforces it on every request and the dashboard reads
`features` and `limits` from `GET /businesses/{id}` to show a lock with "contact your provider to upgrade".

| | Starter | Growth | Pro |
|---|---|---|---|
| QR page, AI review options, 3 languages, complaints, reviews, overview, CSV export | ✓ | ✓ | ✓ |
| Google review sync + 5-review Places preview | | ✓ | ✓ |
| Insights page (topics, frequent words, AI insights) | | ✓ | ✓ |
| PDF reports | | ✓ | ✓ |
| Scan tracking on Overview | | ✓ | ✓ |
| Drafting and publishing replies to Google reviews | | | ✓ |
| Branches / QR codes | 1 / 1 | 1 / 20 | 3 / 50 |
| AI requests per day | 300 | 1,000 | 3,000 |

Limits apply to admins too, so the dashboard shows exactly what the shop pays for. The **public QR page is never
limited**: printed codes keep working on every plan, paused or downgraded. Downgrading keeps all data (old Google
reviews, extra branches and QR codes stay); it only stops the locked features and new additions. Upgrading to a plan
with Google reviews immediately loads the 5-review Places preview. `sync-all` only syncs shops whose plan includes it.

### Partner admins and the kill switch

- Only the main admin can add partners, reset their passwords, or switch them on/off. Switching one off ends all their
  sessions immediately.
- **Emergency kill switch:** setting `PARTNERS_DISABLED=true` on the host (Render dashboard) locks out **every**
  partner even if you yourself can't log in.
- **Anti-backdoor:** every login records *which admin last set its password* (`credentials_by`). If a partner goes
  rogue, one button ("reset known logins") gives new random passwords to every shop login whose password that partner
  knew. The new passwords are shown once so you can send them to the owners. A client changing their own password
  does **not** clear this mark, because whoever knew the old password could have been the one changing it.
- Partners can't change business memberships, otherwise they could promote a login they control to owner and keep
  access after being switched off.

---

## 9. Google integration

All official APIs, no scraping (`backend/app/services/google_api.py`, setup in `docs/GOOGLE_SETUP.md`).

1. **Review link only (easy):** the admin pastes the shop's "Ask for reviews" link (e.g. `https://g.page/r/.../review`).
   That's where the customer page sends happy customers. With `GOOGLE_PLACES_API_KEY` set, it also pulls up to 5
   existing reviews. Short links are followed by hand, and every redirect must stay on a Google https address, so a
   bad link can't make our server call arbitrary sites.
2. **Full Business Profile connection (needs Google's approval of your Cloud project):**
   - Settings → Google → **Connect**. The owner signs in with Google (OAuth, offline access, `business.manage` scope).
     The round-trip `state` value is signed and expires in 10 minutes.
   - Google's tokens are stored **encrypted** and refreshed automatically. If access is revoked, the connection is
     marked `revoked` and the owner is asked to reconnect.
   - Link each of our locations to one Google location, then **Sync**: pulls all reviews page by page (up to 10,000),
     including existing owner replies, and replaces the 5-review Places preview.
   - **Publish reply:** a drafted reply can be posted to Google directly from the Reviews page (Google-synced reviews
     only).
   - Quota/temporary errors are retried with back-off. 403/404/429 errors become plain-English messages.
   - A cron command `python -m app.tasks sync-all` can re-sync every connected shop every few hours.

---

## 10. Background jobs, reports and QR codes

- **Jobs** (`backend/app/services/jobs.py`): PDF reports, Google syncs and Places imports are rows in the `jobs`
  table (`pending → running → done/failed`). They run **inside the API process** right after the HTTP response is sent
  (FastAPI BackgroundTasks). The frontend polls the job until it's done. On every server start, jobs left "running"
  by a previous process are marked failed ("Interrupted by a server restart").
- **PDF report** (`backend/app/services/reports.py`, built with fpdf2 + bundled Noto fonts so Hindi/Bengali render):
  data coverage (how many reviews from QR / Google / CSV / sample, and a note if Google isn't connected), summary
  numbers, rating distribution, trends, themes with example quotes, and the latest AI insight for the same date range
  if one exists. Handles empty periods gracefully. The file is stored in the database for 30 days.
- **CSV export:** UTF-8 with BOM so Excel shows Hindi/Bengali correctly. Cells starting with `= + - @` are neutralised
  so a malicious review can't run a formula in Excel.
- **QR codes:** PNG, SVG (for big banners), or an A5 printable card PDF with the shop name and a line in English plus
  the shop's language. `PUBLIC_APP_URL` is **baked into every printed code**, so set your final domain before printing.
- **Retention cleanup** (runs on startup, and daily via `python -m app.tasks purge`): deletes AI draft logs and
  reports older than 30 days, plus expired sessions and password-reset tokens.

---

## 11. Security, and how shops are kept apart

**Logins and sessions** (`backend/app/routers/auth.py`, `backend/app/security.py`)

- Passwords are hashed with **scrypt** (Python stdlib), never stored in plain text.
- Login creates a random session token. Only its SHA-256 hash is stored. The browser gets it in an **HttpOnly,
  SameSite=Lax** cookie (HTTPS-only in production) valid for 14 days.
- Login is rate-limited per IP and per username. Unknown usernames take the same time to reject as wrong passwords,
  so attackers can't discover which accounts exist.
- Password reset: one-hour single-use link emailed via SMTP. In development the link is printed to the server log.
  Changing or resetting a password signs out all other devices.

**CSRF protection** (`backend/app/main.py`): every non-GET API call must carry the header `X-Requested-With: fetch`.
Browsers can't add that header from another site without permission, which our CORS policy refuses. The frontend's
API client (`frontend/src/lib/api.ts`) adds it automatically.

**Tenant isolation: two layers, so one bug doesn't leak one shop's data to another**

1. **App layer** (`backend/app/deps.py`): every shop-specific route uses the `member()` check. It confirms the
   logged-in user belongs to that business (and has a high enough role), and returns **404** for outsiders, so nobody
   can even confirm a business ID exists. Child objects (a review, a reply, a QR code) are fetched with `get_owned()`,
   which re-checks they belong to that business.
2. **Database layer** (Postgres **row-level security**, set up in `backend/alembic/versions/0001_initial_schema.py`):
   every shop table has a policy "only show rows whose `business_id` equals the current session's business". The app
   sets that value at the start of every transaction (`set_tenant` in `backend/app/db.py`). So even a query that
   forgets `WHERE business_id = …` returns nothing from other shops. System tasks (admin lists, cron) explicitly opt
   out. **This only works if the app connects as a non-superuser role** (`reviewapp`), because Supabase's default
   `postgres` user ignores RLS. `docs/DEPLOY_RENDER.md` shows the SQL to create that role.

**Other protections:** Google tokens and per-shop AI keys are encrypted at rest (Fernet). Logo uploads are checked by
their actual bytes (PNG/JPEG/WebP only, SVG refused because it can carry scripts, max 512 KB). Security headers
(`nosniff`, `X-Frame-Options: DENY`, referrer policy). Logs are structured JSON and never include URL query strings,
so OAuth codes don't end up in logs. Every important action is written to `audit_events`.

---

## 12. The database at a glance

All IDs are random 32-character hex strings. Every shop-owned table has a `business_id` column, deleting a business
deletes everything under it.

| Table | Holds |
|---|---|
| `users` | Logins (username in `email`), password hash, `is_admin`, `is_active`, `credentials_by`. |
| `user_sessions`, `password_reset_tokens` | Hashed session / reset tokens with expiry. |
| `businesses` | Shop profile: name, category, contact, brand colour, welcome message, logo (stored as bytes), default language and tones, `plan`, `is_paused`. |
| `business_memberships` | Which user belongs to which shop, with role owner/manager/viewer. |
| `locations` | Branches of a shop: name, address, Google review URL, linked Google location, last sync time. |
| `review_links` | QR codes: `slug`, label, active flag, and the 3 funnel counters (page opens, drafts, Google clicks). |
| `reviews` | Every review: source, rating, text, author, dates, owner reply, sentiment + score, themes, ticked `issues`, `resolved_at` for complaints. Unique on (location, source, external id). |
| `review_responses` | Reply drafts by the owner/admin: text, draft/published/failed, AI-generated or not. |
| `google_connections` | One per shop: encrypted Google tokens, status, Google email. |
| `ai_drafts` | Log of customer review suggestions (purged after 30 days). |
| `ai_keys` | Extra encrypted AI keys per shop, with priority and last error. |
| `ai_usage` | One row per AI call: kind, provider, model, tokens, success. |
| `insight_snapshots` | Saved AI insights with the observed stats they were based on. |
| `jobs` | Background work and generated PDF files. |
| `audit_events` | Who did what, when. |

Schema changes are Alembic migrations in `backend/alembic/versions/`. They run automatically on every server start
(`alembic upgrade head` in the Dockerfile), and already-applied ones are skipped.

---

## 13. Code map: where to look for what

```
backend/app/
  main.py            App setup: CORS, gzip, CSRF header check, logging, security headers, serves the React build
  config.py          All settings, read from environment variables / .env
  db.py              Database engine, UTC dates, row-level-security hook (set_tenant)
  deps.py            "Who is calling and may they do this?": current_user, member(), require_admin, get_owned, rate limits
  security.py        Password hashing, tokens, encryption, signed OAuth state, in-memory rate limiter
  models.py          All database tables (see §12)
  schemas.py         Request/response shapes and input validation (Pydantic)
  tasks.py           Cron commands: purge, sync-all
  routers/
    auth.py          Login, logout, me, change/reset password
    admin.py         Admin: businesses, client logins, AI keys, partners
    businesses.py    Shop profile, logo, team, locations, QR codes, AI usage
    public.py        The customer QR page endpoints (no login)
    reviews.py       Review list/filter/export, reply drafts + publishing, CSV import, sample data
    analytics.py     Overview stats, themes, AI insights, complaints, PDF reports, job status
    google.py        Google connect/callback/disconnect, location linking, sync
  services/
    ai.py            Providers, fallback chain, quotas, and the three AI features with their prompts and guards
    analysis.py      Word-list sentiment, topics, frequent terms (the "observed" side)
    stats.py         Averages, distributions, time series, sentiment change
    ingest.py        upsert_review (the one way reviews are written), CSV import, sample data
    google_api.py    All calls to Google (OAuth, Business Profile, Places)
    jobs.py          Background job runner, Places import queueing, retention purge
    reports.py       CSV export, PDF report, QR PNG/SVG/poster
backend/tests/       ~90 pytest tests (SQLite by default; a Postgres mode also tests RLS)

frontend/src/
  App.tsx            Routes: /, /r/:slug, /login, /app, /admin, /app/b/:bid/{overview,reviews,…}
  lib/api.ts         Every backend call in one place (adds the CSRF header, turns errors into readable messages)
  lib/i18n.ts        Customer page texts in English / Hindi / Bengali, chip lists
  lib/types.ts       TypeScript shapes matching the backend
  pages/ReviewPage.tsx  The customer QR page
  pages/app/*.tsx    Dashboard pages and the Admin page
  components/        AppShell (sidebar + business switcher), UI kit, charts
docs/                API reference, Render deployment, Google setup, QR code guide
```

The dashboard code is **lazy-loaded** so the customer QR page stays small and fast on cheap phones and slow networks.
Built files have content hashes in their names and are cached by browsers forever; `index.html` is never cached.

---

## 14. One request, end to end (example)

*The owner opens the Reviews page and filters to 1-star reviews.*

1. The React page calls `api.reviews(bid, {rating: [1]})` → `GET /api/v1/businesses/{bid}/reviews?rating=1` with the
   session cookie.
2. `main.py` middleware: GET, so no CSRF check needed; assigns a request ID; starts a timer.
3. `member()` dependency: reads the cookie → finds the session by hash → loads the user → checks they're a member of
   `{bid}` and the shop isn't paused → calls `set_tenant(db, bid)` so Postgres RLS is scoped to this shop.
4. `reviews.py` builds the filtered query, counts the total, returns one page of 20.
5. Middleware adds security headers, logs one JSON line (method, path, status, milliseconds), and gzips the response.
6. TanStack Query caches the result in the browser; the table renders.

---

## 15. Running it

**Locally (simplest, SQLite + mock AI, nothing external needed):**

```bash
# backend
cd backend
python -m venv .venv && .venv\Scripts\pip install -r requirements-dev.txt
copy ..\.env.example .env          # set DATABASE_URL=sqlite:///./dev.db and SECRET_KEY
.venv\Scripts\alembic upgrade head
.venv\Scripts\uvicorn app.main:app --reload --port 8000

# frontend (separate terminal)
cd frontend
npm ci
npm run dev                         # http://localhost:5173, forwards /api to port 8000
```

Log in with `admin` / `admin` (the development defaults). API docs: `http://localhost:8000/api/docs`.
Full stack with Postgres and RLS: `docker compose up --build` → `http://localhost:8080`.

**Tests:** `cd backend && .venv\Scripts\python -m pytest` and `cd frontend && npm test`.

**Production (Render + Supabase + Groq)**, full steps in `docs/DEPLOY_RENDER.md`:

- `render.yaml` defines one Docker web service. Render builds the root `Dockerfile`, runs migrations, starts uvicorn,
  and redeploys on every `git push`.
- Database: Supabase Postgres, connected as the restricted `reviewapp` role (needed for RLS).
- On the free Render plan the server sleeps after ~15 minutes idle, so the first QR scan can take ~1 minute.
  Use a paid plan before real shops depend on it.

**Key environment variables**

| Variable | Why it matters |
|---|---|
| `ENVIRONMENT=production` | Turns on startup safety checks (refuses a weak `SECRET_KEY`). |
| `DATABASE_URL` | Postgres connection, as the non-superuser role. |
| `SECRET_KEY`, `TOKEN_ENCRYPTION_KEY` | Signing and encryption. Changing `TOKEN_ENCRYPTION_KEY` makes stored Google tokens and AI keys unreadable. |
| `ADMIN_USERNAME`, `ADMIN_PASSWORD` | Your admin login. |
| `PARTNERS_DISABLED` | Kill switch for all partner admins. |
| `PUBLIC_APP_URL` | Your public domain. **Printed into QR codes.** On Render it defaults to the onrender.com URL. |
| `AI_PROVIDER`, `AI_API_KEY`, `AI_MODEL`, `AI_BASE_URL` | Default AI for all shops. |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` | Optional Business Profile connection. |
| `GOOGLE_PLACES_API_KEY` | Optional 5-review preview from a review link. |
| `SMTP_*` | Password-reset emails. |
| `ALLOW_SIGNUP` | Public self-registration (off by default). |

---

## 16. Known limits and gotchas

- Rate limits and background jobs live **inside one server process**. That's fine for one instance; to run several,
  move limits to Redis and jobs to a real queue. Both spots are marked with `ponytail:` comments in the code.
- The word-list sentiment misses sarcasm and most Hindi/Bengali-script text.
- The mock AI only writes English replies; real Hindi/Bengali replies need a real provider like Groq.
- A review imported by CSV **and** synced from Google is stored twice (duplicates are only detected within one source).
- "Page opens" counts page loads, not unique people. The app can't verify a customer actually posted on Google.
- Logos and PDFs are stored in the database (fine at shop scale).
- Billing isn't built; `plan` only controls AI limits.
- The dashboard is English only; the customer page is English/Hindi/Bengali.
- Changing domains after printing QR codes means reprinting, or redirecting old `/r/*` links.

---

## 17. The 60-second version (to explain it to someone else)

> "It's a QR-code review tool for local shops. The customer scans the code at the counter and taps stars. If they're
> happy, the app helps them write a Google review: they tap what they liked, AI gives three options based only on
> what they tapped, and one tap copies it and opens Google so they post it themselves. If they're unhappy, they tick
> what went wrong and it goes privately to the owner as a complaint, with a small link to Google still there so it
> stays within Google's rules.
>
> The shop owner gets a dashboard with all their reviews from the QR page and from Google, charts, AI insights where
> every point is backed by real reviews, a complaints inbox, and PDF reports. I run one server for every shop. I
> create each shop and its login from an admin page, print its QR code, and can pause a shop if they stop paying.
> Each shop's data is locked off from the others both in the code and in the database itself.
>
> It's a React front end and a Python FastAPI back end on one Render service, with Postgres on Supabase and Groq as
> the default AI. If the AI is down, customers still get simple template options, so the page never breaks."
