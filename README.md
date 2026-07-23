# AI News Aggregator

An AI-powered news aggregator that fetches content from RSS feeds, YouTube channels, and websites, summarizes articles using a configurable LLM backend, groups them by your interests, and delivers curated digests via email, Telegram, Discord, and Slack.

## Architecture

```
sources.yaml ─► Main.py ─► Scheduler ─► Pipeline
                                        │
                        ┌───────────────┼───────────────┐
                        ▼               ▼               ▼
                   Fetchers         Summarizer      Aggregator
                  (RSS/Web)       (HF/OpenAI/     (Interest-based)
                                    NVIDIA)
                        │               │               │
                        ▼               ▼               ▼
                   ┌──────────────────────────────────────┐
                   │             MongoDB (DB)              │
                   └──────────────────────────────────────┘
                                        │
                                        ▼
                               Notifiers (Email/Telegram/Discord/Slack)
```

## Features

- **Multi-source fetching**: RSS feeds, YouTube channels (via RSS), and web scraping
- **AI summarization**: Uses Hugging Face, OpenAI, NVIDIA NIM, or Groq to summarize articles and assign categories
- **Interest-based aggregation**: Matches articles to your predefined interests via keyword scoring
- **Deduplication**: Prevents duplicate articles within a configurable time window
- **Freshness filter**: By default, only includes articles with publish dates inside the latest fetch window
- **Multi-channel delivery**: Email (HTML), Telegram, Discord (embeds), Slack (Block Kit)
- **Scheduled execution**: Configurable polling interval via APScheduler
- **Configurable sources**: All sources and interests defined in a YAML file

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
GROQ_MODEL=llama-3.3-70b-versatile

# Pipeline controls
FETCH_INTERVAL_MINUTES=360
REQUIRE_PUBLISHED_DATE=true
MAX_FETCH_CONCURRENCY=5
MAX_SUMMARY_CONCURRENCY=3

# Optional: Email notifications
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your-app-password
FROM_EMAIL=your_email@gmail.com
TO_EMAILS=recipient@example.com

# Optional: Telegram
TELEGRAM_BOT_TOKEN=your-bot-token
TELEGRAM_CHAT_IDS=chat-id

# Optional: Discord
DISCORD_WEBHOOK_URLS=https://discord.com/api/webhooks/...

# Optional: Slack
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...
```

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
├── main.py                     # Entry point with CLI
├── sources.yaml                # Source & interest configuration
├── .env                        # Environment variables (gitignored)
├── pyproject.toml              # Project metadata & dependencies
├── src/
│   ├── config.py               # Configuration from env vars
│   ├── sources_loader.py       # YAML config loader
│   ├── pipeline.py             # Main orchestrator pipeline
│   ├── scheduler.py            # Periodic scheduler
│   ├── db/
│   │   ├── models.py           # Beanie ODM models
│   │   ├── session.py          # DB session management
│   │   └── repository.py       # CRUD operations
│   ├── fetchers/
│   │   ├── base.py             # Abstract fetcher interface
│   │   ├── rss_fetcher.py      # RSS/Atom feed fetcher
│   │   ├── web_fetcher.py      # HTML scraping fetcher
│   │   └── factory.py          # Fetcher factory
│   ├── summarizer/
│   │   ├── factory.py          # Summarizer backend selection
│   │   ├── hf_summarizer.py    # Hugging Face-powered summarization
│   │   ├── llm_summarizer.py   # OpenAI-powered summarization
│   │   └── nvidia_summarizer.py # NVIDIA NIM-powered summarization
│   ├── aggregator/
│   │   └── engine.py           # Interest-matching engine
│   └── notifiers/
│       ├── base.py             # Abstract notifier interface
│       ├── email_notifier.py   # SMTP email notifier
│       ├── telegram_notifier.py # Telegram bot notifier
│       ├── discord_notifier.py  # Discord webhook notifier
│       ├── slack_notifier.py    # Slack webhook notifier
│       └── factory.py          # Notifier factory
```

## REST API

The aggregator includes a FastAPI REST API with interactive Swagger docs at `http://localhost:8000/docs`.

### Usage

```bash
# Start the API server
python main.py --api
```

### API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| **System** | | |
| `GET` | `/api/v1/health` | Health check with DB status & notifiers |
| `GET` | `/api/v1/interests` | List configured user interests |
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
| **Digests** | | |
| `GET` | `/api/v1/digests` | List recent digests |
| `GET` | `/api/v1/digests/{id}` | Get digest by ID |
| **Pipeline** | | |
| `GET` | `/api/v1/pipeline/status` | Get pipeline run status |
| `POST` | `/api/v1/pipeline/run` | Trigger pipeline manually |
| **Notifiers** | | |
| `GET` | `/api/v1/notifiers` | List configured notification channels |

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

## Pre-configured Sources (20)

The aggregator comes with 20 pre-configured sources:

- **Tech News**: TechCrunch, The Verge, Ars Technica, Wired, Hacker News
- **AI/ML**: OpenAI Blog, Google AI Blog, DeepMind, Machine Learning Mastery
- **World**: Reuters Tech, BBC Technology, CNBC Tech
- **YouTube**: MKBHD, Fireship, Two Minute Papers, Y Combinator, NetworkChuck
- **Dev**: Dev.to, Daring Fireball, MIT Technology Review

## Interest Categories

- AI & Machine Learning
- Tech & Startups
- Programming & Development
- Science & Research
- Cyber Security
