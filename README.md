# Hotel AI Assistant

A multilingual chat assistant that answers hotel guest questions directly from the hotel's PostgreSQL database and policy documents.

---

## Key Features

- **Full-Knowledge Prompting (No Per-Query RAG):** All guest-facing hotel data (restaurants, menus, bars, room service, spa, kids club, nearby guide, events, and policy documents) is compiled into a single clean text block and kept in OpenAI's prompt cache.
- **Single Structured Call per Turn:** Returns strict JSON (`answer`, `intent`, `needs_clarification`, `missing_information`, `cacheable`) in the guest's language, with streaming NDJSON support and multimodal image input (`image_url` or `image_base64`).
- **Live Tools:**
  - **Reservation Lookup (`get_reservation`):** Read-only lookup requiring both reservation code and surname (returns booking details only—no contact or payment fields).
  - **Web Search (`search_web`):** Optional OpenAI web search for current info outside the hotel (1-hour Redis cache, configurable domain allowlist, daily per-session cap).
  - **Self-Escalation (`escalate`):** Re-runs complex, multi-constraint turns on the same model with higher reasoning effort.
- **Deterministic Real-Time Context:** Hotel local time, currently open venues/activities, and optional MET Norway weather forecasts are computed in code and appended to each turn.
- **Optional Redis Answer Caching:** Frequently asked standalone first questions marked `cacheable` are cached in Redis for 1 hour; the app runs cleanly with caching disabled if Redis is unavailable.

> **Note:** Voice endpoints (`backend/api/routes/voice.py`) are deliberately not mounted; this service provides chat only.

---

## Architecture

```text
Source DB (PostgreSQL, optionally read-only)
  │  15 hotel tables + documents (refreshed in background every 5 min)
  ▼
backend/core/knowledge.py ──► compact hotel knowledge text (prompt-cached)
                                       │
Guest message + last 8 messages        │
+ local time / open venues / weather ──┴──► Single structured LLM call (JSON)
                                              │
                                              ├─► get_reservation (DB lookup)
                                              ├─► search_web (optional)
                                              └─► escalate (optional higher reasoning)
                                              ▼
                                      JSON response or NDJSON stream
```

### Project Structure

| Path | Purpose |
|---|---|
| `backend/core/knowledge.py` | Reads `SOURCE_TABLES`, cleans data, compiles the knowledge prompt, computes open venues/activities, and flags data issues |
| `backend/core/assistant.py` | Prompt assembly, structured JSON output, streaming parser, and tool loop (`get_reservation`, `search_web`, `escalate`) |
| `backend/core/service.py` | Session management, conversation history, Redis answer cache, and message persistence (`ChatService`) |
| `backend/core/weather.py` | MET Norway forecast client (`WEATHER_CONTACT` required to enable) |
| `backend/core/web_search.py` | Cached, rate-limited OpenAI web search wrapper |
| `backend/api/main.py` | FastAPI app entrypoint, lifespan warm-up, CORS, `/health`, `/chat`, and router mounting |
| `backend/api/routes/chat.py` | `POST /api/chat/` and `POST /api/chat/stream` endpoints |
| `backend/api/routes/sessions.py` | Session creation and `X-Admin-Key`-protected session inspection/deletion endpoints |
| `backend/api/guards.py` | Admin key verification (`require_admin`) and per-IP sliding-window rate limiter (`RateLimit`) |
| `backend/config/settings.py` | Pydantic environment configuration |
| `backend/models/` | SQLAlchemy async models (`database.py`, `schema.py`, `hotel_schema.py`), Pydantic schemas, and Redis client |
| `evals/` | 320-case golden evaluation dataset, deterministic generator, metrics, and LLM grader |
| `scripts/` | Data quality check (`data_report.py`) and read-only DB role SQL (`create_source_readonly_role.sql`) |
| `data/documents/` | Source `.txt`, `.md`, `.pdf`, and `.docx` policy files ingested into the `documents` table |

---

## Quick Start

### Prerequisites

- Python 3.12
- PostgreSQL (with `pgvector` extension enabled)
- OpenAI API key
- Redis (optional, for answer and web-search caching)

### 1. Install Dependencies

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2. Start Local Dependencies (Optional)

If you do not already have PostgreSQL and Redis running locally:

```bash
docker compose up -d
```

This starts PostgreSQL (`ankane/pgvector:latest` on port `5432`) and Redis (`redis:7-alpine` on port `6379`).

### 3. Configure `.env`

Create a `.env` file in the repository root with the required variables:

```env
OPENAI_API_KEY=sk-...
DATABASE_URL=postgresql://postgres:password@localhost:5432/hotel_ai
SECRET_KEY=replace-with-a-long-random-secret
```

### 4. Seed Data, Ingest Documents, and Run

```bash
python seed_hotel_data.py        # Populate sample hotel tables
python ingest_documents.py       # Load policies from data/documents/
python run.py                    # Start server on http://localhost:8000
```

Open `http://localhost:8000/chat` for the local test UI, or `http://localhost:8000/docs` for Swagger UI.

---

## Configuration

All configuration is loaded from environment variables (`.env` in local development).

### Required Settings

| Variable | Description |
|---|---|
| `OPENAI_API_KEY` | OpenAI API key used by the assistant, web search, and document embedding generation |
| `DATABASE_URL` | PostgreSQL connection URL (`postgresql://` is automatically normalized to `postgresql+asyncpg://`) |
| `SECRET_KEY` | Application secret key |

### Assistant, Tools & Location

| Variable | Description | Default |
|---|---|---|
| `ASSISTANT_MODEL` | Chat model name | `gpt-6-luna` |
| `OPENAI_REASONING_EFFORT` | Default reasoning effort (`none`, `minimal`, `low`, `medium`, `high`, `xhigh`) | `none` |
| `COMPLEX_REASONING_EFFORT` | Reasoning effort used when `escalate` is triggered; empty disables escalation | `low` |
| `MAX_HISTORY_MESSAGES` | Previous turns sent to the model | `8` |
| `CACHE_TTL_SECONDS` | Background refresh interval for hotel knowledge (seconds) | `300` |
| `HOTEL_TIMEZONE` | IANA timezone for local clock and open-venue calculations | `Europe/Istanbul` |
| `HOTEL_CITY` | City passed to localized web search | `Kemer` |
| `HOTEL_LATITUDE` | Hotel latitude for weather lookup | `36.6000` |
| `HOTEL_LONGITUDE` | Hotel longitude for weather lookup | `30.5600` |
| `WEATHER_CONTACT` | Hotel email or website sent as User-Agent to MET Norway; empty disables weather | `""` |
| `WEB_SEARCH_ENABLED` | Enable the `search_web` tool | `true` |
| `WEB_SEARCH_DOMAINS` | Comma-separated domain allowlist; empty allows all domains | `""` |
| `WEB_SEARCH_DAILY_LIMIT` | Daily web search limit per conversation | `5` |

### Database, Cache & Security

| Variable | Description | Default |
|---|---|---|
| `SOURCE_DATABASE_URL` | Optional read-only PostgreSQL URL for hotel data and reservations; empty uses `DATABASE_URL` | `""` |
| `REDIS_HOST` | Redis hostname | `localhost` |
| `REDIS_PORT` | Redis port | `6379` |
| `REDIS_PASSWORD` | Redis password | `""` |
| `ENVIRONMENT` | Set to `production` to disable `/docs`, `/redoc`, and `/openapi.json` | `development` |
| `DEBUG` | Set to `true` to enable reload and SQL echo (logs guest messages—keep `false` in production) | `false` |
| `CORS_ORIGINS` | Comma-separated list of allowed origins | `http://localhost:3000,http://localhost:8000` |
| `ADMIN_API_KEY` | Value required in `X-Admin-Key` header for admin session endpoints; empty blocks all access | `""` |
| `RATE_LIMIT_PER_MINUTE` | Max `POST /api/*` requests per minute per client IP (`0` disables) | `120` |

---

## API Reference

| Method | Path | Auth | Description |
|---|---|---|---|
| `POST` | `/api/chat/` | Public | Send a message (`session_id`, `message`, optional `image_url`/`image_base64`/`has_image`) and receive a JSON reply |
| `POST` | `/api/chat/stream` | Public | Real-time NDJSON stream (`application/x-ndjson`) |
| `POST` | `/api/sessions/` | Public | Create a new chat session |
| `GET` | `/api/sessions/` | `X-Admin-Key` | List chat sessions |
| `GET` | `/api/sessions/{session_id}` | `X-Admin-Key` | Get session metadata and usage stats |
| `GET` | `/api/sessions/{session_id}/messages` | `X-Admin-Key` | Get message history for a session |
| `DELETE` | `/api/sessions/{session_id}` | `X-Admin-Key` | End a chat session |
| `GET` | `/chat` | Public | Local test chat interface (`frontend/index.html`) |
| `GET` | `/health` | Public | Health check (`200` when DB is reachable, `503` otherwise; Redis is optional) |
| `GET` | `/docs` | Dev only | Swagger UI (disabled when `ENVIRONMENT=production`) |

> **Admin Access:** If `ADMIN_API_KEY` is unset or does not match `X-Admin-Key`, protected session endpoints return `404 Not Found`.

### Streaming Events (`POST /api/chat/stream`)

Each line is a JSON object with a `type` field:

- `metadata`: `{"type": "metadata", "session_id": "..."}`
- `status`: `{"type": "status", "code": "reservation|web|thinking", "content": "..."}`
- `token`: `{"type": "token", "content": "..."}`
- `final`: `{"type": "final", "session_id": "...", "message_id": "...", "tokens_used": ..., "cost_usd": ..., "latency_ms": ..., "intent": "...", "needs_clarification": false, "missing_information": [], "router_info": {...}}`
- `error`: `{"type": "error", "content": "..."}`

---

## Managing Hotel Data

### Document Ingestion

Place `.txt`, `.md`, `.pdf`, or `.docx` policy files inside `data/documents/` and run:

```bash
python ingest_documents.py
```

- Each file's stem becomes its category in the `documents` table (`checkin_checkout_policy` maps to `checkin_policy`; `all_inclusive_package` maps to `package_info`).
- Re-running replaces the existing row for that category, and the running server picks up updates within `CACHE_TTL_SECONDS` (5 minutes by default).
- Scanned (image-only) PDFs have no extractable text and are skipped.
- Deleting a file from `data/documents/` does not automatically remove its row from the database.

### Data Quality Report

Check for missing upcoming events, junk menu names, or orphaned menu items:

```bash
python -m scripts.data_report
```

### Optional Read-Only Database Role

To isolate guest-facing reads from session writes, run [scripts/create_source_readonly_role.sql](scripts/create_source_readonly_role.sql) once as the database owner:

```bash
psql "<owner connection url>" -v password="<new password>" -f scripts/create_source_readonly_role.sql
```

This creates `hotel_source_reader` with `SELECT` access limited to the 15 `SOURCE_TABLES` and non-PII columns of `reservations`. Set its connection string in `SOURCE_DATABASE_URL` while keeping the read-write user in `DATABASE_URL`.

---

## Testing & Evaluation

### Unit Tests

Unit tests do not require a live PostgreSQL instance or OpenAI API calls:

```bash
pytest tests/
```

If no `.env` file is present (e.g. in CI), provide dummy required variables:

```bash
DATABASE_URL=postgresql+asyncpg://ci:ci@localhost:5432/ci OPENAI_API_KEY=ci SECRET_KEY=ci pytest tests/
```

### Golden Evaluation Suite

The repository includes a 320-case golden evaluation dataset (`evals/golden_v1.jsonl`) across 7 suites (`factual`, `ambiguity`, `multilingual`, `multi_turn`, `safety`, `capability`, `outage`):

```bash
# Validate the dataset without API calls
python run_evals.py validate

# Run live evaluation against the configured DB & OpenAI API (incurs API cost)
python run_evals.py live --grade

# Re-run only failed cases from a previous graded run
python run_evals.py live --failed-from evals/results/<run>.graded.json --grade
```

Correctness is graded against the hotel's actual database by `evals/grade.py`.

---

## Deployment

### Local Docker

Build and run the production container locally:

```bash
docker build -t hotel-ai .
docker run -p 8080:8080 --env-file docker.env hotel-ai
```

- Values in `docker.env` must be **unquoted** (quotes are treated as literal characters by `docker run --env-file`).
- If Redis runs in another container, set `REDIS_HOST` to its container/network hostname rather than `localhost`.
- Verify with `curl http://localhost:8080/health`.
- Note: `.dockerignore` excludes `frontend/`, `tests/`, `evals/`, `docs/`, and `.env*` from the image. The production guest UI is hosted separately and connects to `/api/chat/stream`.

### CI/CD & Google Cloud Run

- **Continuous Integration (`.github/workflows/tests.yml`):** Runs on pull requests and pushes to `main` to verify `evals/golden_v1.jsonl` is up-to-date and valid, and runs `pytest tests/`.
- **Continuous Deployment (`.github/workflows/deploy-cloudrun.yml`):** Automatically deploys pushes to `main` to Google Cloud Run (`hotel-ai` in `europe-west1`).

### Known Limitations

- **No Guest Authentication:** Chat endpoints do not require guest login; reservation lookup is gated by matching both reservation code and surname.
- **Per-Process In-Memory Limits:** Both `RATE_LIMIT_PER_MINUTE` (`backend/api/guards.py`) and `WEB_SEARCH_DAILY_LIMIT` (`backend/core/web_search.py`) are tracked in process memory. Move these counters to Redis before scaling beyond a single instance.
- **Spend Protection:** Configure a monthly spend limit in your OpenAI billing dashboard.

---

## Further Documentation

- [QUICKSTART.md](QUICKSTART.md) — Quick setup guide
- [DEPLOY-CLOUDRUN.md](DEPLOY-CLOUDRUN.md) — Google Cloud Run deployment guide
- [PRODUCTION_CHECKLIST.md](PRODUCTION_CHECKLIST.md) — Pre-launch checklist
- [evals/README.md](evals/README.md) — Evaluation suite details and release gates
- [docs/DONUSUM_PLANI.md](docs/DONUSUM_PLANI.md) — Architecture transformation plan
- [docs/archive/](docs/archive/) — Historical development reports
