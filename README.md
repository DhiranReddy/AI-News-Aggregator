# Vector Daily

**Collects AI news, removes repeats, and sends each person a digest built around their interests.**

[Website](https://vector-news.dhiranreddy.cyou) · [Portfolio](https://dhiranreddy.cyou/#work) · [Run it locally](#quick-start)

![Vector Daily home screen with digest mode, followed topics and personalization](docs/images/briefing.png)

| | |
|---|---|
| **Sources** | RSS feeds, YouTube channels and web pages |
| **Delivery** | Email, Telegram, Discord and Slack |
| **Summaries** | Hugging Face, OpenAI, NVIDIA NIM or Groq, switchable by configuration |
| **Stack** | FastAPI, MongoDB, React |
| **Tests** | 215 automated tests, run against a real MongoDB |
| **Schedule** | The pipeline runs every 6 hours |

## The problem

News aggregation is easy to demonstrate with a single feed and difficult to operate as a dependable pipeline. Sources fail, articles repeat, model output varies, delivery providers reject requests, and users care about different topics.

Vector Daily treats ingestion, enrichment, personalization, evaluation, and delivery as observable stages rather than one long background task.

## System overview

```mermaid
flowchart LR
    S[RSS, YouTube, and web sources] --> I[Ingestion adapters]
    I --> N[Normalization]
    N --> D[Duplicate detection]
    D --> E[LLM enrichment]
    E --> R[Relevance and interest matching]
    R --> A[(Articles and metadata)]
    A --> G[Digest generation]
    G --> C[Channel adapters]
    C --> T[Telegram]
    C --> SL[Slack]
    C --> DC[Discord]
    C --> M[Email]
    I --> O[Pipeline telemetry]
    E --> O
    G --> O
    C --> O
```

## Core capabilities

- Manage content sources and monitor source health
- Ingest articles from RSS, YouTube, and web sources
- Normalize article metadata across source types
- Summarize and categorize content with LLMs
- Detect near-duplicate coverage
- Match articles to user topics and interests
- Generate personalized digests
- Deliver through Telegram, Slack, Discord, and email adapters
- Track pipeline runs, stage outcomes, and notification attempts
- Expose quality, duplicate, topic, and coverage reports

![Source health screen showing healthy and degraded feeds](docs/images/sources.png)

*Screens show the app running locally with demo data.*

## Engineering decisions

### Pipeline stages are independently observable

Each run has identifiable stages and outcomes. This makes it possible to distinguish a source failure from an enrichment failure or a notification-provider failure.

### Sources and delivery channels use adapters

External providers differ in authentication, payload structure, throttling, and failure behavior. Adapter boundaries prevent provider-specific logic from spreading across the pipeline.

### Ranking can be explained

Duplicates are caught by word overlap between titles, not by a model. Ranking combines interest match, relevance, recency and how far each source is trusted, so it's possible to say why a story appeared.

### Fetching can't reach private networks

Users can add their own sources, so a URL is untrusted input. Requests to local and private addresses are refused, including when a public URL redirects to one.

### Personalization is explicit data

User interests and preferences are stored as first-class entities. Relevance is computed against those preferences rather than being hidden entirely inside an uninspectable prompt.

### Evaluation is part of the application surface

The API exposes reports for quality review, near-duplicate detection, topic coverage, and interest coverage. Evaluation is treated as an ongoing operational concern rather than a one-time notebook exercise.

## Quality checks

The app has built-in reports for near-duplicate stories, topic coverage, digest grouping and how well each user's interests are covered. Summary accuracy against the source articles hasn't been measured yet, so no figure is quoted.

## What I learned

- The difficult part of aggregation is controlling variability across sources and providers.
- A pipeline needs stage-level telemetry before it needs more automation.
- LLM evaluation is most useful when connected to concrete product decisions.
- Personalization should remain inspectable and user-controlled.
- Delivery needs idempotency and traceable retry behavior to avoid duplicate notifications.

## Status

Vector Daily is an independent portfolio project. Its hosted backend isn't always running, and when it's off, signing in on the website won't work.

---

## Quick Start

### 1. Setup

```bash
# Install dependencies
pip install -e ".[dev]"

# Configure environment
cp .env.example .env  # Edit with your credentials
```

### 2. Configuration

Edit `.env` with your credentials:

```env
# Required: Database
DATABASE_URL=mongodb://localhost:27017/ai_news_aggregator
MONGO_DB_NAME=ai_news_aggregator

# Required: summarization backend (huggingface, openai, nvidia, or groq)
LLM_BACKEND=huggingface

# Hugging Face
HF_TOKEN=hf-your-token-here
HF_MODEL=google/gemma-3-4b-it

# OpenAI
OPENAI_API_KEY=sk-your-token-here
LLM_MODEL=gpt-4o-mini

# NVIDIA NIM
NVIDIA_API_KEY=nvapi-your-token-here
NVIDIA_MODEL=meta/llama-3.3-70b-instruct

# Groq (OpenAI-compatible API)
GROQ_API_KEY=gsk-your-token-here
GROQ_MODEL=openai/gpt-oss-120b

# Pipeline controls
FETCH_INTERVAL_MINUTES=360
REQUIRE_PUBLISHED_DATE=true
MAX_FETCH_CONCURRENCY=5
MAX_SUMMARY_CONCURRENCY=1  # raise on paid LLM tiers; free tiers just hit rate limits

# Optional: Email notifications
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your-app-password
FROM_EMAIL=your_email@gmail.com
TO_EMAILS=recipient@example.com
FROM_NAME=Vector Daily
REPLY_TO=


# Optional: Telegram
TELEGRAM_BOT_TOKEN=your-bot-token
TELEGRAM_CHAT_IDS=chat-id

# Optional: Discord
DISCORD_WEBHOOK_URLS=https://discord.com/api/webhooks/...

# Optional: Slack
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...
```

#### Sending mail from a domain you own

A personal Gmail account works for a single user, but it caps out around 500
messages a day and puts your own address on every briefing. For anything
public, point the SMTP settings at a transactional sender (Resend, Postmark,
Amazon SES, Mailgun) on a domain you control:

```env
SMTP_HOST=smtp.resend.com     # or smtp.postmarkapp.com, email-smtp.<region>.amazonaws.com
SMTP_PORT=587
SMTP_USER=resend              # provider-specific; usually an API key or SMTP username
SMTP_PASSWORD=your-api-key
FROM_EMAIL=briefings@yourdomain.com
FROM_NAME=Vector Daily
REPLY_TO=hello@yourdomain.com
```

Add the provider's SPF and DKIM records to that domain, or briefing mail lands
in spam.

Edit `sources.yaml` to customize:

- **Sources**: RSS feeds, YouTube channels, and web scraping targets
- **User interests**: Keyword-based interest categories for article matching

### 3. Database

```bash
# Ensure MongoDB is running, then initialize collections/indexes
python main.py --init-db
```

### 4. Run

```bash
# Start the API and frontend together for local development
make app

# Optional: seed realistic demo rows for testing the dashboard
make seed-demo

# List configured sources and interests
python main.py --list-sources

# Run pipeline once (test)
python main.py --once

# Start the scheduler (runs every 6 hours by default)
python main.py
```

`make app` runs `scripts/dev_app.py`, which starts the FastAPI server (port 8000) and the Vite dev server (port 5174) together and stops both on Ctrl-C. You can also run each independently: `make api` for just the backend, `make frontend` for just the React app.

## Customizing Sources

Edit `sources.yaml`:

```yaml
sources:
  - name: My Blog
    type: rss           # rss, youtube, or web
    url: https://example.com/feed.xml
    categories: [tech, programming]
    enabled: true

user_interests:
  - name: "AI & Machine Learning"
    keywords: [artificial intelligence, GPT, LLM, neural network]
    enabled: true
```

## Project Structure

```
├── main.py                      # Entry point with CLI (--once, --api, --preview, ...)
├── sources.yaml                 # Source & interest configuration
├── blocked_keywords.txt         # Global keyword blocklist
├── .env                         # Environment variables (gitignored)
├── pyproject.toml               # Project metadata & dependencies
├── Dockerfile                   # Backend image (API + scheduler share this)
├── docker-compose.yml           # app + scheduler + frontend services
├── src/
│   ├── config.py                # Configuration from env vars
│   ├── sources_loader.py        # YAML config loader
│   ├── scheduler.py             # Periodic scheduler (APScheduler)
│   ├── retry.py                 # Shared async retry decorator
│   ├── evaluation.py            # Quality evaluation (dupes, coverage, samples)
│   ├── pipeline/                # Fetch → summarize → aggregate → notify, staged
│   │   ├── __init__.py          # NewsPipeline orchestrator + cross-process lock
│   │   ├── fetch.py             # Article fetch + freshness + extraction + dedup
│   │   ├── summarize.py         # AI summarization stage
│   │   ├── aggregate.py         # Digest grouping + delivery
│   │   ├── sources.py           # Sync sources.yaml into the DB
│   │   └── blocklist.py         # Blocked-keyword filtering
│   ├── db/
│   │   ├── models.py            # Beanie ODM models
│   │   ├── session.py           # DB session management
│   │   └── repository.py        # CRUD operations
│   ├── fetchers/
│   │   ├── base.py              # Abstract fetcher interface
│   │   ├── rss_fetcher.py       # RSS/Atom feed fetcher (also used for YouTube)
│   │   ├── web_fetcher.py       # HTML scraping fetcher
│   │   ├── article_extractor.py # Full-text extraction (trafilatura)
│   │   ├── url_safety.py        # SSRF guard for outbound fetches
│   │   └── factory.py           # Fetcher factory
│   ├── summarizer/
│   │   ├── __init__.py          # Shared prompts, categories, fallback + markdown cleanup
│   │   ├── factory.py           # Summarizer backend selection
│   │   ├── hf_summarizer.py     # Hugging Face-powered summarization
│   │   ├── llm_summarizer.py    # OpenAI-compatible summarization (OpenAI + Groq)
│   │   └── nvidia_summarizer.py # NVIDIA NIM-powered summarization
│   ├── aggregator/
│   │   └── engine.py            # Interest-matching + cross-source dedup
│   ├── notifiers/
│   │   ├── base.py              # Abstract notifier interface
│   │   ├── email_notifier.py    # SMTP email notifier
│   │   ├── telegram_notifier.py # Telegram bot notifier
│   │   ├── discord_notifier.py  # Discord webhook notifier
│   │   ├── slack_notifier.py    # Slack webhook notifier
│   │   └── factory.py           # Notifier factory
│   └── api/
│       ├── server.py            # FastAPI app + router registration
│       ├── schemas.py           # Pydantic request/response models
│       ├── state.py             # In-process pipeline-run state
│       └── routers/             # auth, sources, articles, digests, interests,
│                                 # pipeline, saved_articles, notifiers,
│                                 # notifier_config, evaluate, health
├── frontend/                     # React + TypeScript + Vite SPA
│   ├── src/
│   │   ├── api.ts               # Typed fetch client for the REST API
│   │   ├── auth.tsx             # Auth context (login/register/logout)
│   │   ├── format.ts            # Shared display-formatting helpers
│   │   ├── types.ts             # API response types
│   │   └── pages/                # Dashboard, Library, Sources, Interests,
│   │                             # Pipeline, Notifiers, AuthPage
│   ├── Dockerfile                # Multi-stage build → nginx static serve
│   └── nginx.conf                # Reverse-proxies /api/ to the backend
├── scripts/
│   ├── dev_app.py                # Runs API + frontend dev servers together
│   └── seed_demo.py              # Seeds realistic demo data for UI testing
└── tests/                        # pytest suite (skips DB-backed tests if no MongoDB)
```

## REST API

The aggregator includes a FastAPI REST API with interactive Swagger docs at `http://localhost:8000/docs`.

### Usage

```bash
# Start the API server
python main.py --api
```

### API Endpoints

Bearer-token auth (`Authorization: Bearer <token>`) is required on every route below except `/auth/register`, `/auth/login`, and `/health*`.

| Method | Endpoint | Description |
|--------|----------|-------------|
| **Auth** | | |
| `POST` | `/api/v1/auth/register` | Create an account, returns a bearer token |
| `POST` | `/api/v1/auth/login` | Log in, returns a bearer token (rate-limited after 5 failed attempts) |
| `POST` | `/api/v1/auth/logout` | Rotate/invalidate the current token |
| `GET` | `/api/v1/auth/me` | Get the current user |
| **System** | | |
| `GET` | `/api/v1/health` | Health check with DB status & notifiers |
| `GET` | `/api/v1/health/ready` | Readiness probe |
| `GET` | `/api/v1/sources/health` | Per-source fetch health |
| **Sources** | | |
| `GET` | `/api/v1/sources` | List sources (filter by `?enabled=true`) |
| `GET` | `/api/v1/sources/{id}` | Get source by ID |
| `POST` | `/api/v1/sources` | Create a new source |
| `PUT` | `/api/v1/sources/{id}` | Update a source |
| `DELETE` | `/api/v1/sources/{id}` | Delete a source |
| `POST` | `/api/v1/sources/reload` | Reload sources from `sources.yaml` |
| **Articles** | | |
| `GET` | `/api/v1/articles` | List articles (filter by `?source_id=`, `?category=`, `?digested=`) |
| `GET` | `/api/v1/articles/{id}` | Get article by ID |
| `POST` | `/api/v1/articles/{id}/feedback` | Record "more/less like this" feedback |
| **Saved articles (reading list)** | | |
| `GET` | `/api/v1/saved-articles` | List the current user's saved articles |
| `POST` | `/api/v1/saved-articles` | Save an article |
| `PATCH` | `/api/v1/saved-articles/{id}` | Update a saved article's note/tags/read state |
| `DELETE` | `/api/v1/saved-articles/{article_id}` | Remove a saved article |
| **Digests** | | |
| `GET` | `/api/v1/digests` | List recent digests |
| `GET` | `/api/v1/digests/{id}` | Get digest by ID |
| **Interests** | | |
| `GET` | `/api/v1/interests` | List configured user interests |
| `GET` | `/api/v1/interests/{id}` | Get an interest by ID |
| `POST` | `/api/v1/interests` | Create an interest |
| `PUT` | `/api/v1/interests/{id}` | Update an interest |
| `DELETE` | `/api/v1/interests/{id}` | Delete an interest |
| **Pipeline** | | |
| `GET` | `/api/v1/pipeline/status` | Get current/last pipeline run status |
| `POST` | `/api/v1/pipeline/run` | Trigger the pipeline manually |
| `GET` | `/api/v1/pipeline/runs` | List past pipeline runs |
| `GET` | `/api/v1/pipeline/runs/{id}` | Get a single pipeline run's detail |
| `POST` | `/api/v1/pipeline/preview` | Run without sending notifications or persisting |
| **Notifiers** | | |
| `GET` | `/api/v1/notifiers` | List configured notification channels |
| `GET` | `/api/v1/notifiers/attempts` | List recent notification delivery attempts |
| `GET` | `/api/v1/notifier-config` | List per-user notifier configs (masked secrets) |
| `GET` | `/api/v1/notifier-config/{channel}` | Get one channel's config |
| `PUT` | `/api/v1/notifier-config/{channel}` | Create/update a channel's config |
| `DELETE` | `/api/v1/notifier-config/{channel}` | Remove a channel's config |
| `POST` | `/api/v1/notifier-config/test/{channel}` | Send a test notification |
| **Quality evaluation** | | |
| `GET` | `/api/v1/evaluate/report` | Overall quality report |
| `GET` | `/api/v1/evaluate/articles` | Sample of recent articles for spot-checking |
| `GET` | `/api/v1/evaluate/duplicates` | Near-duplicate articles found |
| `GET` | `/api/v1/evaluate/topics` | Topic coverage check |
| `GET` | `/api/v1/evaluate/coverage` | Per-interest coverage stats |

Full interactive docs (request/response schemas) are always available at `/docs` while the API is running.

### Example Requests

```bash
# Health check
curl http://localhost:8000/api/v1/health

# List sources
curl http://localhost:8000/api/v1/sources

# Create a source
curl -X POST http://localhost:8000/api/v1/sources \
  -H "Content-Type: application/json" \
  -d '{"name":"My Blog","source_type":"rss","url":"https://example.com/feed.xml","categories":["tech"]}'

# List articles with filters
curl "http://localhost:8000/api/v1/articles?category=ai&limit=5"

# Trigger the pipeline
curl -X POST http://localhost:8000/api/v1/pipeline/run

# List configured notifiers
curl http://localhost:8000/api/v1/notifiers
```

## Frontend

A React + TypeScript + Vite single-page app lives in `frontend/`. It talks to the REST API above and covers the dashboard, signal library, sources, interests, pipeline monitoring, and notifier setup.

```bash
cd frontend
npm install
npm run dev -- --host 0.0.0.0 --port 5174   # or: make frontend
```

The dev server proxies nothing on its own — `frontend/src/api.ts` calls the backend directly, so the API (`make api`) must also be running. `make app` starts both together.

```bash
npm run build      # tsc -b && vite build -> frontend/dist
npm run preview    # serve the production build locally
```

Google Analytics runs in production builds only, so local development never reaches the reports. Set `VITE_GA_ID` at build time to use a different GA4 property, or `VITE_GA_ID=` (empty) to switch analytics off. Page views are reported per route, because a single-page app only loads once.

## Docker Deployment

`docker-compose.yml` runs three services: `app` (the API, internal-only), `scheduler` (runs the pipeline on a timer), and `frontend` (nginx serving the built SPA and reverse-proxying `/api/` to `app`). Only the `frontend` service publishes a port. The database is an external managed MongoDB (e.g. MongoDB Atlas) reached over the network via `DATABASE_URL` — there is no MongoDB container.

```bash
cp .env.example .env   # set DATABASE_URL, CORS_ORIGINS, and provider credentials
docker compose up --build -d
```

The app is then reachable at `http://localhost/` (nginx on port 80). Put it behind a TLS-terminating reverse proxy/load balancer before exposing it to the internet. `sources.yaml` and `blocked_keywords.txt` are bind-mounted into `app`/`scheduler` so you can edit them without rebuilding the image. Data lives in your managed MongoDB; configure and test its backups before launch.

Sign-up is open to anyone, and every account has the same rights: manage sources, run scans, and read delivery history. There are no admin accounts.

Each account only ever delivers through the channels it sets up itself, and the shared mail account only sends to the address an account registered with — so a new user can't route digests to the operator's Telegram/Discord/Slack, or send mail to a third party. The channels in `.env` (`TO_EMAILS`, `TELEGRAM_*`, `DISCORD_*`, `SLACK_*`) receive only the global `sources.yaml` topics. API tokens are stored as SHA-256 hashes, never in plain text.

## Pre-configured Sources (19)

The aggregator comes with 19 pre-configured sources:

- **Tech News**: TechCrunch, The Verge, Ars Technica, Wired, Hacker News
- **AI/ML**: OpenAI Blog, Google Research Blog, DeepMind, Machine Learning Mastery
- **World**: BBC Technology, CNBC Tech
- **YouTube**: MKBHD, Fireship, Two Minute Papers, Y Combinator, NetworkChuck
- **Dev**: Dev.to, Daring Fireball, MIT Technology Review

## Interest Categories

- AI & Machine Learning
- Tech & Startups
- Programming & Development
- Science & Research
- Cyber Security
