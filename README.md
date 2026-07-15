# Plate — Meal Tracker

A mini meal-tracking module: a Django REST API that logs meals and computes
calories/macros against a daily goal, plus a hand-rolled React dashboard with a
live summary, combinable filters, and a click-to-filter trends chart.

- **Backend:** Django 5.2 + Django REST Framework, PostgreSQL
- **Frontend:** React 18 + Vite, plain hand-written CSS, hand-rolled SVG chart
- **Infra:** Docker Compose (db + api + frontend), deployed on Render + Netlify + Supabase

---

## Live URLs

| Service | URL |
| --- | --- |
| Frontend (Netlify) | https://plate-bibhash.netlify.app |
| Backend API (Render) | https://plate-am94.onrender.com |
| Database | Supabase (Session pooler, private) |

> Note on seed dates: the 50 seed meals are dated across **2026‑07‑04 … 2026‑07‑15**
> (UTC). If you evaluate the live `/trends/` around then, `?days=7` shows real data
> including a deliberate empty day (2026‑07‑13) and two over‑goal days. If testing
> much later, use `?days=30` or query `/summary/?date=2026-07-15`.

---

## Quick start (Docker — zero extra steps)

```bash
docker compose up --build
```

That's it. This will:

1. start PostgreSQL 16,
2. build the backend, **apply migrations**, and **auto-load `seed_meals.json`** (50 meals, idempotent),
3. build and serve the React frontend.

Then open:

- Frontend → <http://localhost:5173>
- API root → <http://localhost:8000/api/meals/>

No `.env` is required to boot — all non-secret defaults live in `docker-compose.yml`.
To enable the **AI quick-add bonus**, copy `.env.example` to `.env` and set `GROQ_API_KEY`
(the app runs fine without it; that one endpoint returns `503` until it's set).

### Sample request

```bash
curl -X POST http://localhost:8000/api/meals/ \
  -H "Content-Type: application/json" \
  -d '{"name":"Dal Makhani","calories":280,"protein_g":11,
       "carbs_g":30,"fat_g":12,"tags":["vegetarian"],
       "eaten_at":"2026-07-15T13:00:00Z"}'

# 201 Created, then the summary immediately reflects it:
curl "http://localhost:8000/api/meals/summary/?date=2026-07-15"
```

### Running the frontend against the deployed API

The frontend reads `VITE_API_URL` (default `http://localhost:8000`). For Docker it is
baked in via a build arg; for local `npm run dev` create `frontend/.env` with
`VITE_API_URL=...`.

---

## Running without Docker (optional)

```bash
# Backend (needs a reachable PostgreSQL; set DATABASE_URL)
cd backend
python -m venv .venv && source .venv/Scripts/activate   # Windows Git Bash
pip install -r requirements.txt
cp ../.env.example .env      # edit DATABASE_URL etc.
python manage.py migrate
python manage.py seed_meals
python manage.py runserver

# Frontend
cd frontend
npm install
npm run dev
```

---

## Environment variables

All configuration is read from the environment (nothing operational is hardcoded).

| Variable | Purpose | Example |
| --- | --- | --- |
| `DATABASE_URL` | Postgres connection | `postgres://user:pass@host:5432/db?sslmode=require` |
| `DAILY_GOAL_KCAL` | Daily calorie goal | `2000` |
| `SECRET_KEY` | Django secret | _random_ |
| `DEBUG` | Debug mode | `False` in prod |
| `ALLOWED_HOSTS` | Comma list | `localhost,127.0.0.1` |
| `CORS_ALLOWED_ORIGINS` | Frontend origins (no wildcard) | `https://plate.vercel.app` |
| `GROQ_API_KEY` | Bonus AI quick-add | _from console.groq.com_ |
| `GROQ_MODEL` | LLM model | `llama-3.1-8b-instant` |

---

## API reference

| Method | Path | Notes |
| --- | --- | --- |
| `POST` | `/api/meals/` | Create. `400` per-field errors · `409` duplicate guard |
| `GET` | `/api/meals/?date=&tag=&search=&page=` | Combinable filters + pagination (`page_size=10`) |
| `GET` | `/api/meals/summary/?date=YYYY-MM-DD` | Daily aggregate (DB-computed) |
| `GET` | `/api/meals/trends/?days=7` | Gap-filled per-day series (`days` 1–30, else `400`) |
| `DELETE` | `/api/meals/{id}/` | `404` if missing |
| `POST` | `/api/meals/quick-add/` | **Bonus.** Free-text → LLM → meals. `422` if unparseable |

Every request logs one structured line to the console:
`GET /api/meals/summary/?date=2026-07-15 200 12.4ms`.

---

## Data model & indexes

**Model — `Meal`** (`backend/meals/models.py`). Fields are exactly as specified:
`name, calories, protein_g, carbs_g, fat_g, tags, eaten_at`, plus an internal
`source` (`"manual"` / `"ai"`) used by the bonus.

`tags` is a **PostgreSQL `ArrayField`** (a column, not a related table), which is
the key data-modelling decision: listing meals never triggers an N+1 because the
tags travel with the row in the same query.

**Indexes** (`Meta.indexes`):

| Index | Column | One-sentence reason |
| --- | --- | --- |
| `meal_eaten_at_idx` (B-tree) | `eaten_at` | Every date filter, `/summary/`, and `/trends/` bounds a **range** on `eaten_at`, so a B-tree makes those the common fast path instead of a full scan. |
| `meal_tags_gin_idx` (GIN) | `tags` | Tag filtering uses PostgreSQL array containment (`tags @> ARRAY[...]`); GIN is the index type that operator can actually use. |

---

## The `/summary/` aggregation (computed in the DB)

The totals, macros and count are a **single aggregation query** — no rows are
fetched into Python and looped:

```python
day_qs = Meal.objects.filter(eaten_at__gte=start, eaten_at__lt=end)

agg = day_qs.aggregate(
    total_calories=Coalesce(Sum("calories"), 0),
    protein_g=Coalesce(Sum("protein_g"), 0),
    carbs_g=Coalesce(Sum("carbs_g"), 0),
    fat_g=Coalesce(Sum("fat_g"), 0),
    meal_count=Count("id"),
)
```

which is essentially:

```sql
SELECT COALESCE(SUM(calories),0)  AS total_calories,
       COALESCE(SUM(protein_g),0) AS protein_g,
       COALESCE(SUM(carbs_g),0)   AS carbs_g,
       COALESCE(SUM(fat_g),0)     AS fat_g,
       COUNT(id)                  AS meal_count
FROM   meals_meal
WHERE  eaten_at >= :start AND eaten_at < :end;   -- uses meal_eaten_at_idx
```

`top_tags` needs a different granularity (per-tag, not per-row), so it is one small
**second** query that fetches only that day's `tags` arrays and tallies them in
Python — the endpoint stays at **2 queries** (measured), and the numeric summary
itself is a single pure-DB aggregation as required.

`remaining_kcal = goal_kcal − total_calories` where `goal_kcal` comes from
`DAILY_GOAL_KCAL` (env), never hardcoded.

---

## The `/trends/` gap-fill (and why it stays at 2 queries)

The database can only return rows for days that **have** meals, so it can never
produce the zero days on its own. The approach:

1. **One** grouped aggregation over the whole N-day window:

   ```python
   rows = (Meal.objects
           .filter(eaten_at__gte=start_dt, eaten_at__lt=end_dt)
           .annotate(day=TruncDate("eaten_at", tzinfo=UTC))
           .values("day")
           .annotate(calories=Coalesce(Sum("calories"), 0),
                     meal_count=Count("id")))
   by_day = {r["day"]: r for r in rows}
   ```

2. **Gap-fill in Python** — walk all N calendar days and drop in zeros where the
   dict has no entry:

   ```python
   for offset in range(days):
       d = start_date + timedelta(days=offset)
       row = by_day.get(d)
       series.append({"date": d.isoformat(),
                      "calories": row["calories"] if row else 0,
                      "meal_count": row["meal_count"] if row else 0})
   ```

This is a **single DB query regardless of N** (measured: 1 query; the 2-query
budget gives headroom); there is no per-day loop that hits the database. `avg_daily_kcal` is
`total / N` — averaged over **all** N days including the empty ones, per the spec —
and `days_over_goal` counts days whose calories exceed `DAILY_GOAL_KCAL`.
`TruncDate(..., tzinfo=UTC)` groups by the **UTC** calendar day, matching the
UTC storage rule.

---

## Data discipline — the 9 rules

| # | Rule | Where |
| --- | --- | --- |
| 1 | Summary is one DB aggregation | `MealViewSet.summary` — `.aggregate(Sum/Count)` |
| 2 | List is a constant number of queries | `tags` is an array column, so no join/N+1 |
| 3 | Serializer validation | `MealSerializer` — calories 1–5000, name ≤100, tags ⊆ allowed set, `eaten_at` not future |
| 4 | 400 names the field + reason | DRF field-keyed errors + custom messages |
| 5 | Server-side pagination | `MealPagination` (`page_size=10`, `max_page_size=100`) |
| 6 | Indexes on `eaten_at` + `tags` | `Meta.indexes` (B-tree + GIN) |
| 7 | One structured log line/request | `RequestLogMiddleware` |
| 8 | 409 duplicate guard | `MealViewSet.create` — normalized name within ±30 min |
| 9 | Gap-filled trends, ≤2 queries | `MealViewSet.trends` — 1 query + Python fill |

**Measured query counts** (via `CaptureQueriesContext` against the running DB):
`summary` = **2**, `trends` = **1** (independent of N), `list` = **2** (count +
page — constant, no N+1).

**Duplicate guard detail:** on POST we range-scan the indexed `eaten_at`
(`±30 min`) for a tiny candidate set, then compare the normalized name
(`lowercase, trimmed, collapsed whitespace`) in Python; a match returns `409`
with the existing meal's id.

---

## AI Quick-Add (bonus)

`POST /api/meals/quick-add/` with `{"text": "2 rotis, a bowl of dal makhani and one lassi"}`.
One LLM call parses the text into structured meals, each saved with `source="ai"`.
Unparseable output returns **422** with no retry.

- **Model:** Groq `llama-3.1-8b-instant` (Groq llama3 family), set via `GROQ_MODEL`; key in `.env`.
- **Prompt** is a module-level constant `QUICK_ADD_PROMPT` in `backend/meals/constants.py`, raw-JSON-only, schema inline, well under 200 tokens:

```
You convert a meal description into structured data.
Return ONLY raw JSON. No prose, no markdown, no code fences.
Schema: {"meals":[{"name":string,"calories":int,"protein_g":int,"carbs_g":int,"fat_g":int,"tags":[string]}]}
Rules:
- One object per distinct food item mentioned.
- Estimate typical calories and macros for the described quantity.
- calories must be between 1 and 5000; macros are grams, integers >= 0.
- tags only from: vegetarian, non-vegetarian, vegan, high-protein, low-carb, snack. Omit any tag you are unsure of.
- Output nothing but the JSON object.
```

Each parsed meal is re-validated through `MealSerializer`, so the LLM cannot write
invalid rows (bad tags/calories are rejected the same way manual entries are).

---

## Deployment

**Database — Supabase:** create a project, take the connection string (use the
direct connection on port 5432), append `?sslmode=require`.

**Backend — Render:** New → Blueprint (uses `render.yaml`), or a Docker web
service on `./backend`. Set in the dashboard: `DATABASE_URL` (Supabase),
`CORS_ALLOWED_ORIGINS` (your Vercel URL), optionally `GROQ_API_KEY`. The container
entrypoint runs `migrate` + `seed_meals` on boot. `ALLOWED_HOSTS` is auto-extended
with Render's hostname.

**Frontend — Netlify:** import the repo (uses `netlify.toml`), set
`VITE_API_URL=https://plate-am94.onrender.com` before the first build.

**Database — Supabase:** use the **Session pooler** connection string (IPv4,
port 5432) — the Direct connection is IPv6-only and unreachable from Render.

**CORS:** the backend whitelists exact origins only (`CORS_ALLOWED_ORIGINS` =
`https://plate-bibhash.netlify.app`), never a wildcard.

---

## AI tools used

Built with **Claude Code (Opus)** as the primary pair-programmer. Specifically:

- **Claude Code** — scaffolded the Django project and React app, wrote all
  endpoints, the serializer, middleware, the gap-fill logic, and the components.
  I reviewed and can explain every line.
- **context7 (MCP)** — pulled current **Django 5.2** docs to confirm the exact
  APIs used: `TruncDate(tzinfo=…)` grouping, `ArrayField` + GIN indexing and the
  `__contains` (`@>`) lookup, and DRF `PageNumberPagination`/serializer validation.
- **vercel-react-best-practices** skill — informed the React patterns: parallel
  data fetching with `Promise.all` (no request waterfall), deriving state during
  render, and functional `setState`.
- A short throwaway **Python generator** produced `seed_meals.json`
  (deterministic, spec-valid tags/macros, UTC timestamps).

---

## Tests

A `Django APITestCase` suite lives in `backend/meals/tests.py` (30 tests, no
extra dependency — runs on Django's built-in runner). Run it against the
compose Postgres:

```bash
docker compose run --rm web python manage.py test meals
```

**Status: all 30 tests pass** (`Ran 30 tests in 0.267s — OK`), verified against
the compose PostgreSQL, including every `assertNumQueries` count below.

It covers every endpoint and, most importantly, **asserts the query counts**
that back the data-discipline claims:

| Test class | What it proves |
| --- | --- |
| `CreateMealTests` | 201 create · per-field 400s (calories/name/tags/future/negative macro) · 409 duplicate guard in & out of the ±30 min window |
| `ListMealTests` | `page_size=10` + `count`/`next` · combinable date+tag+search · **`assertNumQueries(2)` — no N+1** |
| `SummaryTests` | DB-computed totals/macros/remaining · empty day = zeros · missing/bad date 400 · goal from env · **`assertNumQueries(2)`** |
| `TrendsTests` | gap-filled 7-day series · `days` range guards (1–30 → 400) · avg over all N days · **`assertNumQueries(1)` at both N=7 and N=30** (proves it's independent of N) |
| `DeleteMealTests` | 204 on delete · 404 on missing |
| `NormalizeNameTests` | `normalize_name` (underpins the duplicate guard) — `SimpleTestCase`, needs no DB |

The `assertNumQueries` tests are the real proof of Rules 1, 2, and 9: they fail
if anyone reintroduces an N+1 or a per-day query loop.

---

## What I didn't finish and why

- **Test suite is green but not exhaustive.** All 30 tests pass against the
  compose Postgres (endpoints, validation, the duplicate guard, and the
  `assertNumQueries` budgets). With more time I'd add property-based tests for
  the trends gap-fill across DST-free month boundaries and a concurrency test for
  the duplicate guard under simultaneous POSTs — the current guard is a
  read-then-write, so a true race could still slip a duplicate past it (a DB
  unique constraint on a normalized-name + time-bucket would close that).
- **`top_tags` returns up to 3** (the spec example showed 2). I return the 3 most
  common tags for the day; trivial to change.
- **Seed timestamps are absolute** (mid-July 2026). A live demo evaluated weeks
  later would show empty 7-day trends; use `?days=30` or a seeded `/summary/` date.
  I chose spec-faithful absolute timestamps over rewriting dates on each boot.
- **No auth.** Not required by the task; the API is open and CORS-restricted.
- **Summary follows the viewed date.** Adding a meal timestamped to a different day
  than the one currently in view updates the list/summary for *that* day, not the
  viewed one — correct behaviour, but worth calling out.
- **`makemigrations` hangs on this Windows + Python 3.14 host** (a local toolchain
  quirk unrelated to the app; `django.setup()` and `migrate` are fine). I committed
  a hand-written `0001_initial` migration and verified it has **zero drift** from
  the model via Django's autodetector. Docker (Linux + Python 3.12) is unaffected.
