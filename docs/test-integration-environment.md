# Test integration environment preparation (no real collection)

Prepared 2026-12-21 after dashboard visual validation. This prepares the test
integration environment only. It does not start real collection, does not
deploy, does not run migrations and does not touch production.

## What the operator must provide (never in chat)

1. Reachable test API URL (`NATIVE_HUNTER_API_URL`, HTTPS outside localhost).
2. `CAPTURE_PIPELINE_TOKEN` in the secure vault/environment. The same value
   must be configured on the API, worker, orchestrator and the frontend
   server (`CAPTURE_PIPELINE_TOKEN` + `BACKEND_API_URL` server-side only).
3. Private S3-compatible evidence bucket on the API only:
   `OBJECT_STORAGE_BUCKET`, `OBJECT_STORAGE_REGION`, access key/secret with
   minimum `s3:PutObject`/`s3:GetObject` on `assets/*`. The worker and the
   frontend never receive S3 credentials.
4. Explicitly approved Argentine publishers and pages, with robots/terms
   reviewed per publisher. Nothing is seeded or guessed.

## Safe bring-up order

1. Configure env from `.env.example`; keep `CAPTURE_COUNTRY_CODE=AR`.
2. Read-only check: `python -m app.cli preflight` (API health, auth, dashboard
   totals, networks/publishers/pages status). No writes.
3. `python -m app.cli bootstrap-networks` creates Taboola/Outbrain/MGID
   paused, idempotently. Activate networks only when collection is approved.
4. Register approved publishers and pages through Configurações; they are
   born paused/pending. Activating a page is the collection trigger when the
   worker runs, so it stays pending until Felipe authorizes the first
   controlled collection.
5. Point the dashboard frontend server at the test API and verify: overview
   zeroes/empty states, agents "never reported", operations empty queue,
   settings lists match the API. No fixture data in this environment.
6. Stop conditions: any 401/403, rate limit, robots block or unexpected
   publisher behaviour halts the step and is reported before retrying.

## Completion gate that remains

First controlled real collection (one approved publisher), real data stored,
evidence screenshot and creative visible in the dashboard, seven agents
reporting, full pipeline validated. Until then the project is not complete.
