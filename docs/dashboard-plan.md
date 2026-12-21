# Native Hunter visual dashboard — architecture and stages

Correction recorded 2026-12-21: the visual dashboard is **not** built yet.
Existing `/dashboard/summary` and `/dashboard/library` endpoints plus a single
basic page are only the foundation. The project is complete only when the
seven agents are integrated, the visual dashboard is built and functional,
real data is stored, evidence is accessible in the dashboard, and the full
pipeline has been validated. No deploy or production database change without
explicit authorization. Demo data must be labelled as fixtures; empty states
must say so instead of simulating real data.

## What exists today

- Next.js 15 + React 19 + Tailwind frontend, one page (`frontend/src/app/page.tsx`):
  summary counters, ad cards, text search, device filter, pagination.
- Server-side proxy `frontend/src/app/api/dashboard/[resource]/route.ts`
  forwarding `summary`/`library` with the pipeline token kept server-side.
- Backend `GET /dashboard/summary`, `GET /dashboard/library` (search, country,
  network, device, domain, date range; creative image via presigned S3 URL).

## What is missing

Overview indicators/activity, ad detail view, full-page screenshot evidence,
source/landing links in detail, advanced filters (publisher, network,
country, dates), observation history, seven-agent status panel, task/queue/
failure/run monitoring, and settings for networks, publishers, countries and
keywords. Keywords have no database model yet; until a migration is approved
they are local saved searches in the browser, clearly labelled as such.

## Architecture

- Browser → Next.js server proxy (token never reaches the browser) → FastAPI
  `/dashboard/*` and existing CRUD endpoints → PostgreSQL + private S3
  evidence via short-lived presigned URLs.
- Agent/operations data comes from `capture_jobs`, `capture_runs` and
  `agent_logs` in the API database. The Muse coordination queue is local to
  the orchestrator runtime, so the dashboard shows the seven-agent roster with
  last reported activity from agent logs, and says when an agent has never
  reported instead of inventing a status.
- Every stage: implement, test, fix, validate, PR, merge only with green
  checks. No stage uses fake data as if it were real.

## Stages

1. **Dashboard API**: `GET /dashboard/overview` (indicators, 24h/7d, by
   network/publisher/device, recent observations/runs/logs),
   `GET /dashboard/ads/{ad_id}` (detail, creative, advertiser, offer,
   observation history with screenshot evidence and source/landing links),
   library gains `publisher_id` filter and `evidence_screenshot_url`.
2. **Visual shell + library**: app layout with navigation (Visão geral,
   Biblioteca, Agentes, Operações, Configurações), overview indicators and
   recent activity, ad cards with image/title/description/network/publisher/
   country/date, advanced filters and search, ad detail page with full-page
   screenshot, source and landing links, observation history. Responsive,
   loading/empty/error states.
3. **Agents and operations**: backend `GET /dashboard/agents` and
   `GET /dashboard/operations` (jobs by status, recent runs, failures, agent
   logs); frontend panels for the seven agents and task/queue/failure/run
   monitoring with auto-refresh.
4. **Settings**: networks and publishers/pages management through the proxy
   (create paused, activate explicitly), country filter, keyword saved
   searches (local, labelled) applied to the library.
5. **Integrated validation**: fixture database + fixture evidence clearly
   labelled, end-to-end check API → dashboard, empty-database states, build
   and tests green, then the completion criteria above reviewed with Felipe.
   Real-data validation still depends on the Argentina activation gate in
   `docs/argentina-collection-readiness.md`.

## Stage status (2026-12-21)

Stages 1-4 merged: PR #35 dashboard API, PR #36 visual shell/overview/library/
detail, PR #37 agents/operations, PR #38 settings. Stage 5 fixture validation:
`backend/scripts/dashboard_fixture_smoke.py` (labelled fixture, no real data),
263 backend tests, local agent fixture E2E and frontend production build all
passing. Remaining for project completion, by the criteria above: configure
test API/token/S3, approve Argentine publishers, run the first controlled real
collection, and verify real stored data and evidence in the dashboard. Until
then the dashboard correctly shows zeroes and empty states.
