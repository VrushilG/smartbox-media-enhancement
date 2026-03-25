# n8n Integration

## Overview

n8n is the orchestration layer that triggers the image enhancement pipeline. It is already running at Smartbox (`http://localhost:5678`) as part of the existing automation infrastructure. This project integrates with it via a simple HTTP Request node — no custom n8n nodes or plugins required.

## Current Workflow

```
┌─────────────────────┐        ┌──────────────────────────────────────┐
│   Manual Trigger    │───────►│   HTTP Request                       │
│                     │        │   Method:  POST                      │
│   (click Execute    │        │   URL:     http://localhost:8000/scan │
│    Workflow)        │        │   Body:    none                      │
└─────────────────────┘        └──────────────────────────────────────┘
                                              │
                                              ▼ response
                               { scanned: 2, queued: 2, skipped: 0 }
```

## HTTP Request Node Configuration

In the n8n workflow editor, the HTTP Request node is set up as follows:

| Setting | Value |
|---|---|
| Method | `POST` |
| URL | `http://localhost:8000/scan` |
| Authentication | None |
| Send Body | Off (no body needed) |
| Response Format | JSON |

No headers, no body, no authentication required for the POC.

## What n8n Receives Back

After clicking Execute Workflow, the HTTP Request node output will contain:

```json
{
  "scanned": 2,
  "queued": 2,
  "skipped": 0
}
```

This tells you how many images were found, how many were queued for enhancement, and how many were already high enough quality to skip. This data is available as variables in subsequent n8n nodes.

## How the Integration Works End-to-End

1. Open n8n at `http://localhost:5678`
2. Open the Smartbox Media Enhancement workflow
3. Click **Execute Workflow**
4. The Manual Trigger fires and passes control to the HTTP Request node
5. n8n sends `POST http://localhost:8000/scan`
6. FastAPI scans `images/input/`, queues tasks, responds with counts
7. n8n shows the response in the node output panel
8. Meanwhile, the Celery worker (running in T3) processes each queued image in the background
9. Enhanced images appear in `images/output/` as each task completes

## Extending the Workflow

The current workflow is minimal. Below are practical extensions for a more complete integration:

### Add a results check node

After the scan node, add a second HTTP Request node:

| Setting | Value |
|---|---|
| Method | `GET` |
| URL | `http://localhost:8000/results` |

Add a Wait node between them (e.g. wait 3 minutes) to give the worker time to complete. The results node will return the full metadata table.

### Add conditional error handling

Add an IF node after the scan:
- Condition: `{{ $json.queued }} > 0`
- True branch: continue to results check
- False branch: send a Slack/email notification that no images needed processing

### Add a Slack notification

After the results check, add a Slack node to post a summary:
```
Enhanced {{ $node["Scan"].json.queued }} images.
View results: http://localhost:8000/docs
```

### Schedule instead of manual trigger

Replace the Manual Trigger with a Schedule Trigger:
- Run every night at 02:00
- Automatically processes any new images added to `images/input/` overnight

### Watch a folder (future)

With a filesystem watcher or S3 event trigger, n8n could fire automatically whenever a new image is uploaded to the DAM — no manual triggering required.

## n8n + FastAPI Network Note

Both n8n and the FastAPI server run on `localhost`. n8n runs inside Docker but calls `localhost:8000` — this works because Docker Desktop on Windows maps `localhost` inside containers to the host machine (via `host.docker.internal`).

If n8n cannot reach the FastAPI server, change the URL in the HTTP Request node to:
```
http://host.docker.internal:8000/scan
```
