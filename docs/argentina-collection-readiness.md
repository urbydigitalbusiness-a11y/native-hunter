# Argentina collection readiness

Status at preparation time: code ready, **no real collection started**. The
seven Muse agent chats are verified and waiting. Activation is gated on
operator configuration and explicit approval below.

## Configuration (test / non-production first)

Set these only in the runtime secret manager / environment, never in chat or Git:

| Variable | Where | Notes |
|---|---|---|
| `NATIVE_HUNTER_API_URL` | orchestrator, worker | HTTPS required outside localhost |
| `CAPTURE_PIPELINE_TOKEN` | API, worker, orchestrator, frontend server | Same secret everywhere; header `X-Pipeline-Token`; API fails closed (503) when unset, 401 on mismatch. Rotate by changing the env everywhere and restarting. |
| `DATABASE_URL` | API | Dedicated least-privilege role |
| `S3_BUCKET`, `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` | API only | Worker never gets S3 credentials |
| `S3_ENDPOINT_URL`, `S3_REGION` | API | Endpoint empty = AWS; `auto` region is for R2-style storage, AWS needs a real region |
| `S3_PUBLIC_BASE_URL` | API | Leave empty: private bucket + presigned URLs (recommended) |
| `S3_PRESIGNED_URL_TTL`, `ASSET_MAX_UPLOAD_BYTES` | API | Defaults 900s / 25 MiB |
| `CAPTURE_COUNTRY_CODE` | API | `AR` |
| `BACKEND_API_URL` | frontend server | Dashboard proxy; it forwards the token server-side only |

All API routes except `GET /health` require the token, including CRUD,
dashboard and asset download URLs. `/docs` is disabled when
`APP_ENV=production`.

## S3 evidence storage

- Private bucket, Block Public Access on.
- API credential minimum: `s3:PutObject` and `s3:GetObject` on
  `arn:aws:s3:::<bucket>/assets/*` only (plus KMS data-key permissions if the
  bucket uses a customer-managed key). No list/delete.
- Keys are content-addressed: `assets/<sha256[0:2]>/<sha256>`.
- Test only against a test bucket until the first-collection approval.

## Ad networks

No seed exists. Create the canonical records paused, review, then activate:

```bash
cd backend
python -m app.muse_agents.cli --queue "$MUSE_AGENT_QUEUE_PATH" bootstrap-networks
python -m app.muse_agents.cli --queue "$MUSE_AGENT_QUEUE_PATH" preflight
```

`bootstrap-networks` is idempotent and creates Taboola, Outbrain and MGID as
`paused` unless `--activate` is passed explicitly. Detector matching is by
exact canonical name, so do not rename them (e.g. "Taboola BR" will not match).

## Publishers (approval list)

No Argentine publisher is approved in the repository. The operator supplies
and approves each one: name, domain, category, priority and initial page URLs.
Safe activation order per publisher:

1. `POST /publishers` with `country_code:"AR"`, `monitoring_status:"paused"`
   (paused is now the default).
2. `POST /publishers/{id}/pages` for each URL (pages are born `pending`; the
   URL host must belong to the publisher domain).
3. Human review: domain ownership/relevance, robots.txt, terms, rate limits.
4. `PATCH` publisher to `active`, then `PATCH` each approved page to `active`.

Warning: with the worker running, an active due page is scheduled on the next
`schedule-due` pass. Page activation is the collection trigger, so do it only
after the explicit first-collection approval. Scheduler, claim and ingestion
all re-check publisher active + country `AR` + page active + network active,
and ingestion requires the source URL to belong to the publisher domain.

## Agent roles and pipeline

- Queue tasks are allowlisted per role (`ALLOWED_TASK_TYPES`); each role chat
  only claims its own task types, with lease, heartbeat, idempotency and
  per-role concurrency.
- Scout is restricted to approved domains; Hunter only accepts
  Taboola/Outbrain/MGID markers; Capture checks robots.txt before navigating
  and fails closed; Landing Inspector is read-only (no clicks, forms or
  purchases); a QC gate (network, title, destination, screenshot evidence)
  runs before ingestion; Analyst reports observed data only.
- Known limit: one shared pipeline token, no per-agent API scopes yet. Anyone
  holding it can use every authenticated route. Keep it in secret storage and
  treat the API as internal.
- Flow: `schedule-due` → `claim` (lease) → desktop+mobile capture `es-AR` →
  asset upload to S3 → landing resolve → idempotent `POST /ingestion` →
  agent log + finish → dashboard `summary`/`library?country_code=AR`.
  Creative images are served from S3 via presigned URL when no public URL is
  stored.

## First-collection gate

Do not start until all are true and Felipe approves:

1. Test API reachable, `preflight` shows health ok and auth working.
2. Test bucket upload + presigned download verified.
3. Taboola/Outbrain/MGID active.
4. At least one approved Argentine publisher with one active page, robots and
   terms reviewed.
5. First run limited to that single publisher, then review dashboard output
   before widening.
