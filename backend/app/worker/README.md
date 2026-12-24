# Browser capture worker

The worker is a separate process from the FastAPI API. It polls the capture pipeline, opens publisher pages in Chromium, uploads evidence, and submits detected native-ad observations.

## Container deployment

Build a separate Coolify service from the repository with:

- Dockerfile: `backend/worker.Dockerfile`
- Build context: repository root

Do not use the API Dockerfile for this service. The worker container starts with `python -m app.worker.main`.

## Required environment

| Variable | Purpose |
| --- | --- |
| `NATIVE_HUNTER_API_URL` | API base URL without a trailing slash. Use `http://api:8000` for the internal Docker Compose API service, or HTTPS for a public endpoint. Plain HTTP is restricted to localhost and the exact internal Compose service hostname `api`. |
| `CAPTURE_PIPELINE_TOKEN` | Same secret configured on the API service |
| `CAPTURE_WORKER_NAME` | Unique worker identity, e.g. `muse-argentina-01` |

Optional settings:

| Variable | Default | Purpose |
| --- | --- | --- |
| `BROWSER_WS_ENDPOINT` | unset | Remote Chromium DevTools/CDP WebSocket endpoint |
| `BROWSER_HEADLESS` | `true` | Headless local Chromium when no remote endpoint is set |
| `CAPTURE_POLL_INTERVAL` | `10` | Seconds between empty queue polls |
| `CAPTURE_HEARTBEAT_INTERVAL` | `20` | Seconds between worker heartbeats |
| `CAPTURE_NAVIGATION_TIMEOUT_MS` | `60000` | Navigation timeout |

## API prerequisites

1. Configure `CAPTURE_PIPELINE_TOKEN` on the API service before starting the worker. The API returns HTTP 503 for pipeline calls when this secret is absent. The same token is required for worker writes to `/assets/upload`, `/ingestion`, and `POST /agent-logs`.
2. Configure S3-compatible object storage on the API. The worker uploads page screenshots, HTML, and original creative images through `POST /assets/upload`.
3. Register active ad networks with names containing `Taboola`, `Outbrain`, and/or `MGID` for the matching DOM detectors to associate observations with network IDs.
4. Set publisher pages to `active`. The worker calls `POST /capture-pipeline/schedule-due` before claiming work; due pages are enqueued automatically using `crawl_frequency_minutes` and `priority`.
5. Existing queued/running jobs prevent duplicate scheduling for the same publisher page. The scheduler uses row locks with `SKIP LOCKED` so multiple worker replicas can safely schedule concurrently.

## Responsive capture

Each scheduled publisher page is opened twice in the same capture run:

- Desktop: 1440 × 1000 CSS pixels, desktop browsing context.
- Mobile: 390 × 844 CSS pixels, touch-enabled iPhone-style browser emulation with device scale factor 3.

Each viewport produces its own full-page screenshot and HTML evidence asset. Observations are ingested separately with `device_type`, viewport width/height, and a device-specific idempotency key. This allows the same creative detected in desktop and mobile placements to remain two distinct observations. The creative record itself is deduplicated by the ingestion API's creative fingerprint behavior.

The worker processes desktop first and then mobile sequentially to limit browser and network load. A failure in either viewport currently fails the overall job and lets the capture pipeline retry the page.

## Creative evidence

- Extracts title and description separately using common title/headline and description/summary DOM patterns, with anchor text as the title fallback.
- Resolves regular, lazy-loaded, and `srcset` image URLs.
- Downloads original creative images only from public HTTP(S) hosts, validates each redirect target, rejects credentials/private or reserved IPs, limits redirects and timeouts, caps downloads at 5 MiB, and verifies MIME type against file signatures.
- Supports JPEG, PNG, WebP, GIF, and AVIF. SVG and other active/unsupported formats are rejected.
- Image download/upload is best-effort: a failed creative image does not discard the ad observation. The original URL remains in creative raw payload.

The network guard performs DNS validation before each request/redirect, but DNS can theoretically change between validation and connection. Treat it as a defense-in-depth control, not a substitute for network-level egress restrictions.

## Ad destination and landing-page intelligence

For each detected ad link, the worker opens the destination in a separate page using the same guarded browser context. It does not click page controls, submit forms, or run scripted interactions. Requests and redirects pass through the public HTTP(S) URL guard.

The inspection records the original ad href, final URL after browser redirects, hostname, HTTP status, content type, page title, meta description, Open Graph title/description, and canonical URL. A canonical URL is accepted only when it is HTTP(S), publicly routable, and on the same hostname as the final destination; otherwise the final URL is retained. Fragments are removed from the normalized URL, while query parameters are preserved.

Inspected destinations are persisted through `POST /landing-pages/resolve`. The API serializes resolution by normalized URL and refreshes an existing record instead of creating another one. The returned landing-page ID is attached to the ad observation; destination metadata is also retained in observation metadata. Unsafe or failed inspections do not prevent the ad observation from being stored.

The browser guard validates DNS before navigation and on each request, but DNS rebinding/TOCTOU remains possible. Network-level egress restrictions are still recommended. Destination pages are untrusted: the worker only navigates and reads metadata, and never interacts with forms or buttons.

## Muse / remote browser

This implementation is a Playwright worker. It can connect to a remote Chromium endpoint that exposes a compatible CDP WebSocket through `BROWSER_WS_ENDPOINT`. It does not call a proprietary Muse API. If the Muse browser environment does not expose CDP, implement a dedicated browser adapter rather than placing Muse credentials into the worker's generic browser settings.

## Detection scope

The first detector recognizes common Taboola, Outbrain, and MGID DOM markers. It is heuristic and should be tuned against real publisher-page captures. A page capture is still stored even when no supported placement is detected. Each ingested observation references the page screenshot as evidence; the full HTML snapshot is stored as a separate asset.

## Offer intelligence hints

For each captured creative, the worker evaluates the ad title/description and inspected destination metadata with a deterministic, versioned rule set. It may suggest a broad vertical, subvertical, creative angle, and country only when explicit text signals support the suggestion. The result is stored under `observation.raw_metadata.offer_intelligence`, with confidence, matched categories, and source version.

These are research hints, not verified facts. The worker does not automatically create or link an advertiser or offer, and it does not infer performance, spend, conversions, or profitability. Unknown or weakly supported classifications remain `unclassified`; human review and later model-assisted enrichment can refine them.
