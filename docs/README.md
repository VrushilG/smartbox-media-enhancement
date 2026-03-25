# Smartbox Media Enhancement — Documentation

Automated image quality detection and enhancement pipeline for the Smartbox marketing / DAM team.

## Documents

| # | Document | What it covers |
|---|---|---|
| 1 | [Project Overview](01-overview.md) | Purpose, problem statement, current status |
| 2 | [Architecture](02-architecture.md) | System diagram, component breakdown, file responsibilities |
| 3 | [Tech Stack](03-tech-stack.md) | All technologies, versions, and their roles |
| 4 | [Data Flow](04-data-flow.md) | Step-by-step journey from n8n trigger to saved output |
| 5 | [Image Enhancement](05-image-enhancement.md) | How Real-ESRGAN works, patch strategy, quality gate logic |
| 6 | [Database](06-database.md) | Schema, column definitions, all SQL operations |
| 7 | [API Reference](07-api-reference.md) | /scan, /results, /health — full request/response docs |
| 8 | [n8n Integration](08-n8n-integration.md) | Workflow setup, HTTP node config, extension ideas |
| 9 | [Running Locally](09-running-locally.md) | Environment variables, startup commands, file naming, known limitations |
| 10 | [Production Roadmap](10-production-roadmap.md) | How to take this POC to production |

## Quick Start

```
T1: docker compose up redis
T2: uv run uvicorn app.main:app --reload --port 8000
T3: uv run celery -A app.celery_app worker --loglevel=info -P solo
```

Then trigger via n8n or directly: `POST http://localhost:8000/scan`
