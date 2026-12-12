# StrangerSpace

> *"A stranger's words. A moment meant for you."*

**StrangerSpace** is a privacy-first, AI-assisted anonymous message-sharing platform built with **Flask**, **SQLAlchemy**, **Alembic/Flask-Migrate**, and a celestial midnight frontend (`HTML5`, `CSS3`, `Tailwind CSS`, `Vanilla JS`). Visitors can share anonymous thoughts, receive one-time approved messages, explore mood-based or semantic recommendations, send moderated anonymous replies, extend Kindness Chains, uncork bottles in a digital ocean, and browse anonymized constellations in **Stranger Universe** — without public accounts, profiles, or follower counts.

---

## Key Features

- **Anonymous Message Submission & Discovery (`/send`, `/receive`)**
  - 500-character limit, HTML/script rejection, duplicate hashing, optional 9-mood tagging, and one-recipient atomic delivery (`delivery_count < max_deliveries`, never self-delivered, never repeated to the same session).
- **Multi-Mode Discovery Engine**
  - **Random Discovery** (`GET /api/discover/random`)
  - **Mood Discovery** (`GET /api/discover/mood/<mood>`) across 9 moods (`Happiness`, `Kindness`, `Motivation`, `Friendship`, `Humour`, `Loneliness`, `Random Thoughts`, `Life Advice`, `Unspoken Feelings`) with session preferences (`GET/PUT /api/preferences`)
  - **Recommended Semantic Match** (`GET /api/discover/recommended`) using cached embeddings & cosine ranking alongside strict deterministic delivery rules
  - **Daily Surprise** (`GET /api/discover/daily`) enforcing server-side timezone calendar dates and duplicate-claim prevention
- **Message in a Bottle 2.0 (`/bottle`)**
  - Animated midnight ocean where visitors release pending bottles (`POST /api/bottles/release`), uncork floating approved bottles (`POST /api/bottles/discover`), and view live bottle statistics (`GET /api/bottles/stats`).
- **Anonymous Replies (`POST /api/replies`, `/api/replies/retrieve`, `DELETE /api/replies/<id>`)**
  - Readers can send one moderated reply per delivered message. Original authors receive a one-time high-entropy private retrieval code (stored strictly as an HMAC-SHA256 hash) to retrieve or delete approved replies.
- **Kindness Chains (`POST /api/chains/create`, `GET /api/chains/<public_id>`)**
  - Visitors can create inspired follow-up notes linked in `message_chains` with cycle protection and depth limits.
- **Stranger Universe (`/universe`)**
  - Interactive star constellation powered by paginated anonymized nodes (`GET /api/universe/activity`) and aggregate stats (`GET /api/universe/stats`). Clicking a star triggers a secure discovery flow.
- **AI Safety, Mood Classification & Progressive Abuse Protection**
  - `services/ai_moderation_service.py`: screens 11 safety categories with prompt-injection delimiting and automatic fallback when an external AI provider is unavailable or unconfigured.
  - `services/mood_classifier.py`: local NLP mood prediction with confidence threshold abstention (`MOOD_CONFIDENCE_THRESHOLD`).
  - `services/message_matching_service.py`: deterministic 64-dim semantic embeddings and bounded ranking.
  - `services/abuse_detection_service.py`: rule + ML spam probability scoring and progressive temporary session cooldowns.
- **Authenticated Admin Moderation Dashboard & Analytics (`/admin/login`, `/admin`)**
  - Werkzeug password hashing, HTTP-only signed sessions, role-based access (`moderator`, `admin`, `superadmin`), pending/AI-flagged/reported queues, search, manual mood correction, audit logs, and aggregated platform analytics.
- **Privacy, Safety & Retention (`/privacy`, `/guidelines`)**
  - Transparent privacy policy, community guidelines, anonymous reporting (`POST /api/messages/report`), automatic expiry, retention cleanup CLI, and database backup/restore commands.

---

## Architecture & Folder Structure

```text
strangerspace/
├── app.py                     # Flask app factory, logging, error handlers & CLI commands
├── config.py                  # Development / Testing / Production configuration
├── requirements.txt
├── .env.example
├── Procfile
├── Dockerfile
├── .github/workflows/ci.yml   # GitHub Actions CI (migrations + pytest)
├── models/
│   ├── __init__.py
│   ├── message.py             # messages (UUIDs, status, AI fields, embeddings)
│   ├── delivery.py            # deliveries (recipient isolation & one-time claim)
│   ├── reaction.py            # reactions (heart, sunflower, hug, sparkle, smile)
│   ├── moderation_log.py      # moderation_logs & message_reports
│   ├── reply.py               # message_replies (hashed retrieval codes)
│   ├── chain.py               # message_chains
│   ├── bottle.py              # bottle_journeys
│   ├── daily_surprise.py      # daily_surprises
│   ├── preference.py          # user_preferences
│   ├── activity_event.py      # activity_events
│   └── admin_user.py          # admin_users, admin_audit_logs, abuse_signals, session_restrictions
├── routes/
│   ├── __init__.py            # Public page routes, cookie lifecycle, CSP & CSRF checks
│   ├── message_routes.py      # Message submission, stats, reporting, token moderation
│   ├── delivery_routes.py     # Random, mood, daily, recommended discovery & history
│   ├── reaction_routes.py     # Anonymous reactions
│   ├── reply_routes.py        # Anonymous replies & retrieval
│   ├── bottle_routes.py       # Bottle release, discovery & stats
│   ├── chain_routes.py        # Kindness chain endpoints
│   ├── universe_routes.py     # Universe stats & paginated activity
│   ├── preference_routes.py   # Mood preferences
│   └── admin_routes.py        # Authenticated Admin UI & RBAC APIs
├── services/
│   ├── ai_moderation_service.py
│   ├── mood_classifier.py
│   ├── message_matching_service.py
│   ├── abuse_detection_service.py
│   ├── background_service.py
│   ├── validation_service.py
│   ├── rate_limit_service.py
│   ├── message_service.py
│   ├── delivery_service.py
│   ├── reply_service.py
│   ├── bottle_service.py
│   ├── chain_service.py
│   ├── universe_service.py
│   ├── preference_service.py
│   └── admin_service.py
├── templates/                 # Public pages, Privacy, Guidelines & Admin UI
├── static/                    # CSS, Fetch JS clients & SVG icons
├── migrations/                # Alembic schema migrations
├── tests/                     # Pytest backend/security tests & Playwright E2E
└── README.md
```

---

## Local Installation & Setup

### 1. Create Virtual Environment & Install Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Environment Configuration

Copy `.env.example` to `.env` and set strong random values for `SECRET_KEY`, `SESSION_SALT`, and `ADMIN_MODERATION_TOKEN`:

```powershell
Copy-Item .env.example .env
```

### 3. Database Setup & Admin Account

```powershell
# Apply all Alembic migrations
.\.venv\Scripts\flask.exe --app app db upgrade

# Create a moderator/superadmin account for /admin
.\.venv\Scripts\flask.exe --app app create-admin --username admin --password "ChangeMeStrong123!" --role superadmin

# (Optional) Seed sample approved messages and floating bottles for local exploration
.\.venv\Scripts\flask.exe --app app seed-demo
```

### 4. Run Locally

```powershell
.\.venv\Scripts\python.exe app.py
```

Open `http://127.0.0.1:5000` (and `/admin` for moderation).

---

## AI Service Configuration

- `AI_MODERATION_PROVIDER`: `local` (default, offline-safe classifier), `openai` (calls OpenAI `/v1/moderations` with prompt-injection delimiting and `AI_REQUEST_TIMEOUT`, falling back to `local` if unavailable), or `disabled`.
- `AI_API_KEY`: API key for external provider (only required if `AI_MODERATION_PROVIDER=openai`; never sent with visitor session IDs or IPs).
- `MOOD_CONFIDENCE_THRESHOLD`: Minimum softmax probability (default `0.35`) before suggesting a mood.
- `EMBEDDING_PROVIDER`: `local_semantic` (deterministic 64-dim vector embeddings cached in `messages.embedding_json`).

---

## Testing Instructions

### Backend, AI, Concurrency & Security Tests (Pytest)

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

### Full-Stack Browser Tests (Playwright)

```powershell
.\.venv\Scripts\python.exe tests\playwright_e2e.py
```

### Dependency Health Check

```powershell
.\.venv\Scripts\python.exe -m pip check
```

---

## Production Deployment

1. **Database (PostgreSQL):** Set `DATABASE_URL=postgresql+psycopg://user:password@host:5432/strangerspace` (install `psycopg[binary]` in production image) and run `flask --app app db upgrade`.
2. **Environment & Secrets:** Set `FLASK_ENV=production`, `SESSION_COOKIE_SECURE=true`, strong 64+ character `SECRET_KEY` and `SESSION_SALT`, and `CORS_ALLOWED_ORIGINS` if using a separate origin.
3. **WSGI Server & HTTPS:** Run behind Nginx/Caddy with TLS termination forwarding to Gunicorn (`Procfile` / `Dockerfile`):
   ```bash
   gunicorn --workers 2 --threads 4 --bind 0.0.0.0:8000 "app:create_app('production')"
   ```
4. **Backups & Retention:**
   - SQLite: `flask --app app backup-db --output backups/ss.db` and `flask --app app restore-db --input backups/ss.db`
   - PostgreSQL: schedule `pg_dump` snapshots and periodic `flask --app app cleanup-retention` cron jobs.
5. **Monitoring & Logging:** Structured JSON logs are emitted to stdout without logging plaintext message bodies or secrets.

---

## Privacy, Limits of Anonymity & Known Limitations

- **Honest Anonymity Limits:** StrangerSpace avoids public profiles, accounts, and IP storage, using signed HTTP-only cookies hashed with `SESSION_SALT`. However, no web app can protect against network-level observers outside TLS, compromised client devices, or identifying details a user writes inside a message.
- **Rate Limiting Backend:** Default rate limiting uses an in-memory thread-safe sliding window; multi-process production deployments should swap in a shared Redis backend.
- **Offline Embeddings & Moderation:** Local NLP/semantic matching works fully offline with zero external dependencies, though nuanced cultural/sarcastic edge cases should still pass human moderator review (enforced by default).
