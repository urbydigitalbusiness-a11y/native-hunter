# Muse agent runtime — Native Hunter

## Capability discovery (verified in the Muse environment)

Muse provides, in this environment:

- Persistent independent side chats. A chat can be created with a name and
  initial context, then instructed from another chat; its transcript persists
  and can be read back by the orchestrator.
- A cloud browser for live website work, plus text search/fetch tools.
  No supported public CDP/WebSocket endpoint, Muse SDK, or proprietary HTTP
  API for the cloud browser was exposed to this runtime. Therefore
  `BROWSER_WS_ENDPOINT` must not be pointed at an invented Muse endpoint.
  Browser research is delegated to the persistent agent chats, while the
  existing Playwright worker remains the deterministic capture engine and can
  use local Chromium or a separately operated compatible CDP endpoint.
- Subagents/workflows for parallel work, scheduled agent jobs (cron), hooks,
  a persistent Linux workspace/filesystem, outbound network access, and a
  secure vault for credentials. Secrets are injected through runtime secret
  storage/environment, never committed or pasted into chats.
- No native per-chat system-prompt, identity, or permission-scope field was
  exposed by chat creation. Each agent is therefore a real persistent chat
  initialized with its own operational instruction, responsibilities, limits,
  and structured contracts. Least privilege is enforced by task contracts,
  queue leases, approved-domain checks, and the Native Hunter pipeline token;
  it is not claimed to be a Muse-native ACL.

## Seven persistent chats

| Code | Chat | Responsibility |
|---|---|---|
| 00 | Native Hunter 00 · Orquestrador | Delegation, queue, leases, retries, health, consolidation |
| 01 | Native Hunter 01 · Scout | Approved Argentina publisher sections/article discovery |
| 02 | Native Hunter 02 · Hunter | Taboola/Outbrain/MGID/advertorial candidate detection |
| 03 | Native Hunter 03 · Capture | Desktop/mobile screenshot, HTML, creative, metadata, evidence upload |
| 04 | Native Hunter 04 · Landing Inspector | Read-only destination redirects and metadata |
| 05 | Native Hunter 05 · Quality Control | Completeness, provenance, confidence, deduplication |
| 06 | Native Hunter 06 · Analyst | Observed recurrence/patterns only; no invented performance |

The runtime registry (chat IDs) lives outside Git in the Muse workspace at
`~/workspace/native-hunter-runtime/agents.json`, because chat IDs are local
runtime state, not product data.

## Architecture

```text
Felipe / scheduled orchestrator check
        |
        v
00 Orchestrator chat ---- structured task ----> 01..06 agent chats
        |                                               |
        v                                               v
Central coordination queue (SQLite, Muse workspace)  Native Hunter API
 task_id, role, payload, priority, idempotency_key,   publishers/pages
 lease, heartbeat, attempts, backoff, result          capture pipeline
 agent status, per-domain access reservation          assets/ingestion
                                                        landing resolve
                                                        agent logs/dashboard
                                                               |
                                                               v
                                                     PostgreSQL + S3 evidence
                                                     (system of record)
```

Native Hunter remains the central source for publishers, pages, capture
jobs/runs, observations, creatives, landing pages, evidence assets, agent logs,
and dashboard data. The SQLite queue is only Muse-side coordination state; it
does not duplicate product records.

Existing deterministic capture remains in `backend/app/worker/`:

1. `POST /capture-pipeline/schedule-due`
2. `POST /capture-pipeline/recover-expired`
3. `POST /capture-pipeline/claim` (`SKIP LOCKED`, run + lease)
4. Desktop 1440×1000 and mobile 390×844, locale `es-AR`, Buenos Aires timezone
5. Screenshot/HTML/creative upload through `POST /assets/upload`
6. Landing inspection without clicks/forms/transactions
7. Idempotent `POST /ingestion`
8. `POST /agent-logs`, heartbeat, and finish with bounded retries

## Contracts

Task:

```json
{
  "task_id": "uuid",
  "role": "scout|hunter|capture|landing_inspector|quality_control|analyst|orchestrator",
  "task_type": "string",
  "payload": {},
  "idempotency_key": "sha256-or-stable-key",
  "priority": 2,
  "max_attempts": 3,
  "lease_seconds": 900
}
```

Result:

```json
{
  "task_id": "uuid",
  "role": "scout",
  "status": "succeeded|failed",
  "summary": "string",
  "artifacts": [],
  "native_hunter_refs": [],
  "errors": [],
  "next_tasks": [],
  "started_at": "ISO-8601",
  "finished_at": "ISO-8601"
}
```

Queue guarantees implemented in `backend/app/muse_agents/queue.py`:

- unique `idempotency_key`; duplicate enqueue returns the existing task;
- atomic claim with `BEGIN IMMEDIATE`;
- per-role running concurrency limit;
- lease + heartbeat renewal;
- expired-lease recovery;
- bounded attempts with exponential backoff (60s to 3600s);
- idempotent completion;
- agent status: `ativo`, `aguardando`, `executando`, `concluído`, `erro`;
- per-domain minimum access interval reservation.

## Safety and access limits

- Argentina first (`es-AR`); only publishers/pages explicitly configured and
  active in Native Hunter, and only approved domains for Scout.
- Respect robots/terms/rate limits and per-domain intervals.
- Never bypass CAPTCHA, login, paywalls, or anti-bot controls.
- Never click native ads to generate traffic.
- Landing inspection is read-only: no forms, accounts, purchases, or financial
  flows.
- Preserve source URL, timestamp, device/viewport, evidence, and provenance.
- Distinguish observed facts from inferred labels. Analyst never invents spend,
  conversions, CPA, revenue, or profitability.
- No production migration, production data change, or production deployment
  without separate explicit authorization.

## Configuration

Required runtime secrets/environment (names only):

```text
NATIVE_HUNTER_API_URL
CAPTURE_PIPELINE_TOKEN
CAPTURE_WORKER_NAME
MUSE_AGENT_QUEUE_PATH
```

Optional worker settings: `BROWSER_WS_ENDPOINT` (only a real compatible CDP
endpoint operated separately), `BROWSER_HEADLESS`, `CAPTURE_POLL_INTERVAL`,
`CAPTURE_HEARTBEAT_INTERVAL`, `CAPTURE_NAVIGATION_TIMEOUT_MS`.

API/storage settings remain documented in `.env.example`. The pipeline token
must be the same secret on API and worker and must stay in secret storage.

## Runbook

From `backend/` with dependencies installed:

```bash
# Queue health / recovery
python -m app.muse_agents.cli --queue "$MUSE_AGENT_QUEUE_PATH" status
python -m app.muse_agents.cli --queue "$MUSE_AGENT_QUEUE_PATH" recover

# Plan Scout/Capture tasks from configured Argentina publishers/pages
python -m app.muse_agents.cli --queue "$MUSE_AGENT_QUEUE_PATH" plan-argentina

# Analyst summary from dashboard library (observed data only)
python -m app.muse_agents.cli --queue "$MUSE_AGENT_QUEUE_PATH" analyst-report

# Deterministic capture worker (existing pipeline)
python -m app.worker.main
```

The Orchestrator chat delegates queued tasks to the role chats, reads their
structured results, marks completion/failure in the queue, and requeues only
retryable failures. A failed agent does not modify another agent's work;
handoffs happen through task/result contracts and Native Hunter references.

## Local validation

```bash
cd backend
DATABASE_URL=postgresql+asyncpg://test:test@localhost:5432/native_hunter_test \
  python -m unittest discover -s tests -v
python scripts/muse_local_e2e.py
```

The local E2E fixture proves Scout → Hunter → Capture evidence → Landing
Inspector → Quality Control → Analyst → dashboard-shaped item, with queue
leases/idempotency. It does not touch production or run migrations.

## Known blockers for live Argentina operation

These require operator-provided configuration, not invented data:

1. A reachable non-production or production Native Hunter API URL and the
   pipeline token in secret storage (production use needs separate approval).
2. S3-compatible evidence storage configured on the API.
3. Active ad-network records named Taboola, Outbrain, and/or MGID.
4. Explicitly approved Argentina publishers and active publisher pages.
5. GitHub authentication in the Muse environment to push branches/open PRs.
6. If remote browser capture is desired, a real compatible CDP endpoint;
   Muse's cloud browser does not expose one in this runtime.
