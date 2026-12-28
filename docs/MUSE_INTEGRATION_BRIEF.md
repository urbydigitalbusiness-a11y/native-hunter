# Muse integration brief — Native Hunter

## Objective

Build the Muse-side runtime required to operate Native Hunter as a continuous Argentina native-ad intelligence research system. Muse is responsible for agent orchestration and browser research. Native Hunter remains the system of record for publishers, capture jobs/runs, ad observations, creatives, landing pages, evidence assets, agent logs, and dashboard queries.

This document is an implementation request for the Muse environment. It is not evidence that a Muse API or browser endpoint already exists.

## First task for Muse: capability discovery

Before implementing, inspect the actual Muse environment and report:

1. Available browser-control mechanism(s): native browser tools, CDP/WebSocket, Playwright, MCP, SDK, or HTTP API.
2. How agents are created, scheduled, resumed, monitored, and stopped.
3. How secrets are stored and injected securely.
4. How outbound network access, persistent state, files, screenshots, and downloads work.
5. Whether a persistent agent can run continuously and how concurrency/rate limits are enforced.
6. Exact supported interface, authentication model, payload schemas, and operational limitations.

Do not invent endpoints, SDK methods, environment variables, or capabilities. If a required capability is missing, implement the smallest supported Muse-side component or state the blocker and the required operator action.

## Target agent roles

Implement these as coordinated roles or equivalent workflows, depending on Muse's actual architecture:

- **Muse Orchestrator:** schedules work, assigns agents, enforces budgets/concurrency, retries transient failures, and reports health.
- **Scout:** explores only configured/approved publisher domains and discovers relevant sections/article URLs. It must not bypass access controls.
- **Hunter:** examines publisher pages for Taboola, Outbrain, MGID, and other explicitly configured native-ad placements. It records candidate evidence and confidence; it does not click ads to create traffic.
- **Capture:** captures page screenshots and HTML snapshots, creative image, title, description, source URL, timestamp, viewport, and detected network where available.
- **Landing Inspector:** opens the ad destination in an isolated read-only context and records redirects and page metadata. Never submit forms, create accounts, make purchases, or interact with financial flows.
- **Quality Control:** checks evidence completeness, duplicate candidates, provenance, and uncertain classifications before submission.
- **Analyst:** summarizes recurrence and creative/offer patterns from observed data. Never invent spend, conversions, CPA, revenue, or profitability.

## Native Hunter integration contract

Use the existing Native Hunter API and capture pipeline where possible. Do not create a second database or a parallel dashboard.

The current repository includes a Playwright worker that polls the capture pipeline, captures desktop/mobile views, uploads evidence, ingests observations, inspects landing pages, and writes agent logs. It can connect to a remote Chromium endpoint through `BROWSER_WS_ENDPOINT` when Muse exposes a compatible CDP WebSocket. It does **not** currently implement a proprietary Muse API.

Preferred integration order:

1. If Muse exposes a supported CDP/WebSocket endpoint, configure the existing worker to use it and document endpoint lifecycle/authentication.
2. If Muse exposes a browser SDK/API/MCP but not CDP, create a dedicated adapter in the Muse environment (or a small adapter service) that implements the same browser operations needed by the worker: create isolated context, navigate, wait, scroll, read DOM, screenshot, snapshot HTML, and close context.
3. If Muse's agent runtime owns browser execution and cannot expose either interface, have Muse agents submit normalized capture results through the existing Native Hunter authenticated API. Reuse existing API schemas and endpoints; document any missing endpoint before adding it.

Do not place Muse credentials in generic browser settings or commit secrets. Use runtime secret storage. Keep API tokens separate from browser credentials.

## Required operating behavior

- Initial scope: Argentina (`es-AR`, Buenos Aires timezone), publisher pages explicitly configured in Native Hunter.
- Capture desktop and mobile separately, preserving device type and viewport metadata.
- Respect per-domain crawl intervals, rate limits, robots/terms/access restrictions, and retry backoff.
- Do not bypass CAPTCHA, login, paywalls, anti-bot systems, or other access controls.
- Never click native ads to generate traffic. Do not submit forms or trigger financial/account actions on landing pages.
- Keep original source URLs and timestamps; distinguish observed facts from inferred labels.
- Preserve screenshots, HTML, creative images, redirect details, and logs as evidence.
- Avoid duplicate observations through idempotency keys and the existing ingestion behavior.
- Continue capturing a page even when no supported ad placement is detected; report detector coverage honestly.
- Provide graceful shutdown, heartbeats, structured logs, health status, and bounded retries.
- Do not enable unrestricted internet crawling. Only work on configured publisher domains and their observed ad destinations.

## Deliverables expected from Muse

1. Capability-discovery report with exact supported APIs/tools and constraints.
2. Working Muse agent(s) or workflows for Scout, Hunter, Capture, Landing Inspector, Quality Control, and Analyst (roles may be combined where appropriate).
3. A tested connection to Native Hunter's non-production/local or test environment, with sample observations and evidence visible through the existing dashboard read API.
4. Deployment/run instructions, environment variable list, secret names (never values), health checks, scheduling controls, concurrency/rate-limit controls, and recovery procedure.
5. A short end-to-end test report proving: configured publisher page -> browser capture -> native-ad candidate -> evidence upload -> ingestion -> dashboard result.
6. A list of any required Native Hunter code changes as a separate proposed PR, with tests.

## Acceptance criteria

- Muse can start, stop, monitor, and recover its research agents.
- Agents work only on explicitly configured publisher pages and obey the safety/access rules above.
- At least one test publisher page yields a desktop and mobile capture, with screenshot/HTML evidence and normalized ad candidate records.
- Evidence and metadata are stored through Native Hunter; the dashboard can retrieve them.
- Logs show agent identity, task/run identity, timestamps, outcome, and actionable errors.
- Duplicate retries do not create duplicate observations.
- No production database migration, production data mutation, or production deployment is performed as part of initial integration without separate explicit authorization.

## Instructions to the Muse implementer

Inspect the current Muse environment first, then implement using its real supported capabilities. Do not assume the name "Muse" implies any particular SDK, endpoint, browser protocol, or persistent-agent feature. If the environment cannot directly perform a step, explain the limitation and propose the smallest concrete prerequisite. Keep all secrets out of source control and logs.
