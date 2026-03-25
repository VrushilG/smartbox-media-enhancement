# Production Roadmap

## Current State vs Production Target

| Concern | POC (Now) | Production Target |
|---|---|---|
| Trigger | n8n Manual Trigger | n8n Schedule / S3 event / DAM webhook |
| API | FastAPI on localhost | FastAPI behind nginx, containerised, with auth |
| Upscaler | Real-ESRGAN on CPU (local) | Claid.ai API call |
| Queue | Celery + Redis (solo pool) | Celery + Redis (prefork, multiple workers) |
| Storage | Local filesystem paths | AWS S3 / Azure Blob + CDN |
| Database | Postgres (shared n8n container) | Managed Postgres (RDS / Azure Database) |
| Observability | Celery logs in terminal | Prometheus + Grafana + structured logging |
| Infrastructure | Docker Compose on Windows | Kubernetes or Docker Swarm on Linux |
| Security | No auth | API key middleware, secrets in Vault/Key Vault |

---

## Layer-by-Layer Upgrade Path

### 1. Upscaling — Swap to Claid.ai

This is the single most important change and the one this codebase was designed for.

**Current:** `app/upscaler.py` calls `model.predict(src)` locally
**Production:** Replace those ~5 lines with a Claid.ai API call

```python
# Production upscaler.py (only these lines change)
import httpx

def upscale(input_path: str, output_path: str) -> tuple[int, int]:
    with open(input_path, "rb") as f:
        response = httpx.post(
            "https://api.claid.ai/v1-beta1/image/edit",
            headers={"Authorization": f"Bearer {os.getenv('CLAID_API_KEY')}"},
            files={"image": f},
            data={"operations": json.dumps({"resizing": {"width": 2000}})}
        )
    with open(output_path, "wb") as f:
        f.write(response.content)
    img = Image.open(output_path)
    return img.size
```

Nothing else in the codebase changes — `tasks.py`, `main.py`, `db.py` all stay identical.

**Benefits of Claid.ai:**
- No GPU infrastructure to manage
- Sub-second latency per image
- SLA-backed uptime
- Handles format conversion, background removal, and other ops in the same API call
- Pay-per-use — no idle GPU cost

### 2. API Layer — Productionise FastAPI

**Add authentication:**
```python
# middleware/auth.py
from fastapi import Security, HTTPException
from fastapi.security import APIKeyHeader

api_key_header = APIKeyHeader(name="X-API-Key")

async def verify_api_key(api_key: str = Security(api_key_header)):
    if api_key != os.getenv("API_KEY"):
        raise HTTPException(status_code=403)
```

**Add nginx reverse proxy:**
```nginx
server {
    listen 80;
    location / {
        proxy_pass http://fastapi:8000;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

**Containerise FastAPI:**
```dockerfile
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN pip install uv && uv sync --frozen
COPY app/ ./app/
CMD ["uv", "run", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

**Add rate limiting:** Use `slowapi` (Starlette middleware) to limit `/scan` to e.g. 10 requests/minute per API key.

### 3. Task Queue — Scale Celery Workers

**Switch from solo to prefork pool:**
```bash
# Linux/container — remove -P solo
celery -A app.celery_app worker --loglevel=info --concurrency=4
```

**Add retry with backoff:**
```python
@celery_app.task(bind=True, max_retries=3, default_retry_delay=60)
def upscale_image(self, ...):
    try:
        ...
    except Exception as exc:
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))
```

**Add dead-letter queue:** Configure a separate `failed_tasks` queue. Tasks that exhaust retries are routed there for manual inspection.

### 4. Storage — Move to Cloud

**Replace local paths with S3 URLs:**

```python
# upscaler.py (production with S3)
import boto3

s3 = boto3.client("s3")

def upscale(input_path: str, product_id: str, version: int) -> tuple[str, int, int]:
    # 1. Enhance via Claid.ai
    enhanced_bytes = claid_upscale(input_path)
    # 2. Upload to S3
    key = f"enhanced/{product_id}_v{version}.jpg"
    s3.put_object(Bucket=os.getenv("S3_BUCKET"), Key=key, Body=enhanced_bytes)
    output_url = f"https://{os.getenv('CDN_DOMAIN')}/{key}"
    return output_url, enhanced_width, enhanced_height
```

**Benefits:**
- Images accessible from anywhere (not just the processing machine)
- CDN caching for fast delivery to web/print
- Lifecycle policies to archive old versions cheaply

### 5. Database — Managed Postgres

| POC | Production |
|---|---|
| Shared n8n_postgres container | AWS RDS PostgreSQL or Azure Database for PostgreSQL |
| No indexes | Add indexes on `status`, `created_at`, `product_id` |
| No connection pool config | Set `min_size=2, max_size=10` in `asyncpg.create_pool()` |
| No backups | Automated daily snapshots via managed service |

**Indexes to add:**
```sql
CREATE INDEX idx_image_assets_status ON image_assets(status);
CREATE INDEX idx_image_assets_product_id ON image_assets(product_id);
CREATE INDEX idx_image_assets_created_at ON image_assets(created_at DESC);
```

### 6. Observability

**Prometheus + Grafana:**
- Add `prometheus-fastapi-instrumentator` to FastAPI for request metrics
- Add `celery-prometheus-exporter` for task queue metrics
- Dashboard showing: tasks/hour, p95 processing time, failure rate, queue depth

**Structured logging:**
```python
import structlog
logger = structlog.get_logger()
logger.info("task_completed", asset_id=asset_id, duration_s=elapsed)
```
Ship JSON logs to Datadog, ELK, or AWS CloudWatch.

**Alerting:**
- Alert if queue depth > 50 (worker can't keep up)
- Alert if failure rate > 5% in a 10-minute window
- Alert if API p99 latency > 2s

### 7. n8n — Enhanced Workflow

**Production n8n workflow:**
```
Schedule Trigger (daily 02:00)
    │
    ▼
HTTP Request: POST /scan
    │
    ▼
Wait (dynamic — poll until all pending=0)
    │
    ▼
HTTP Request: GET /results
    │
    ▼
IF: any failures?
    ├── YES → Slack alert "#dam-alerts" with failure details
    └── NO  → Slack notification "#dam-team" with summary count
```

### 8. Infrastructure — Target Architecture

```
                          ┌──────────────────┐
                          │   n8n (Docker)   │
                          │   Scheduler      │
                          └────────┬─────────┘
                                   │ HTTP
                                   ▼
┌──────────┐   HTTPS   ┌──────────────────────┐
│  Client  │──────────►│  nginx reverse proxy │
└──────────┘           └──────────┬───────────┘
                                   │
                                   ▼
                       ┌──────────────────────┐
                       │  FastAPI (container) │
                       └──────────┬───────────┘
                                  │
              ┌───────────────────┼───────────────────┐
              ▼                   ▼                   ▼
   ┌──────────────────┐  ┌──────────────┐  ┌──────────────────┐
   │  Redis Cluster   │  │  Postgres    │  │  S3 Bucket       │
   │  (Celery broker) │  │  (RDS/Azure) │  │  (image storage) │
   └──────────────────┘  └──────────────┘  └──────────────────┘
              │
              ▼
   ┌──────────────────────────────────────┐
   │  Celery Workers (2-4 containers)     │
   │  ──► Claid.ai API (upscaling)        │
   └──────────────────────────────────────┘
```

## Recommended Production Tech Stack

| Layer | Recommended | Why |
|---|---|---|
| Upscaling | Claid.ai API | No GPU ops, SLA, pay-per-use |
| API | FastAPI + uvicorn (unchanged) | Already written, production-ready |
| Reverse proxy | nginx | Battle-tested, free |
| Queue | Celery + Redis (unchanged) | Already working, just remove solo pool |
| Workers | 2–4 prefork workers on Linux | Concurrent processing |
| Storage | AWS S3 + CloudFront CDN | Scalable, cheap, globally distributed |
| Database | AWS RDS PostgreSQL | Managed, automated backups, HA |
| Containers | Docker Compose → ECS or Kubernetes | Incremental migration path |
| Observability | Datadog or Grafana Cloud | Unified logs, metrics, alerts |
| Secrets | AWS Secrets Manager or HashiCorp Vault | No credentials in `.env` files |
| CI/CD | GitHub Actions | Build → test → deploy on merge to main |
