"""FIXTURE visual validation for the Native Hunter dashboard.

Starts a clearly-labelled fixture API and the built Next.js frontend, then
screenshots every dashboard page in desktop and mobile viewports with
Playwright. Fixture data is never real data. Requires:
  frontend built (npm run build), playwright + chromium installed.

Usage: .venv/bin/python scripts/dashboard_visual_fixture.py [output_dir]
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
API_PORT, WEB_PORT = 18000, 13000
AD_ID = "22222222-2222-2222-2222-222222222222"
# 1x1 transparent PNG data URI used as fixture creative/screenshot image.
IMG = ("data:image/svg+xml;utf8,"
       "<svg xmlns='http://www.w3.org/2000/svg' width='800' height='450'>"
       "<rect width='800' height='450' fill='%231e3a5f'/>"
       "<text x='400' y='225' font-size='42' fill='%23ffffff' text-anchor='middle'>FIXTURE</text></svg>")

ITEM = {
    "observation_id": "11111111-1111-1111-1111-111111111111", "ad_id": AD_ID,
    "creative_id": "33333333-3333-3333-3333-333333333333",
    "title": "FIXTURE: oferta de demonstração",
    "description": "Cartão fixture para validação visual, não é um anúncio real.",
    "call_to_action": "Ver más", "creative_image_url": IMG,
    "evidence_screenshot_url": IMG, "publisher_name": "Diario Fixture",
    "publisher_domain": "diario.fixture.example.ar", "country_code": "AR",
    "network_name": "Taboola", "offer_name": "Oferta fixture",
    "advertiser_name": "Anunciante fixture",
    "source_url": "https://diario.fixture.example.ar/nota",
    "landing_page_url": "https://oferta.fixture.example/landing",
    "device_type": "mobile", "viewport_width": 390, "viewport_height": 844,
    "observed_at": "2026-12-21T15:00:00+00:00",
}
ITEM2 = {**ITEM, "observation_id": "44444444-4444-4444-4444-444444444444",
         "title": "FIXTURE: segundo anúncio", "network_name": "Outbrain",
         "device_type": "desktop", "creative_image_url": None,
         "evidence_screenshot_url": None}
OVERVIEW = {
    "totals": {"ads": 2, "observations": 3, "creatives": 2, "offers": 1,
               "publishers": 1, "networks": 3, "landing_pages": 1},
    "observations_24h": 1, "observations_7d": 3,
    "last_observed_at": "2026-12-21T15:00:00+00:00",
    "by_network": [{"label": "Taboola", "observations": 2}, {"label": "Outbrain", "observations": 1}],
    "by_publisher": [{"label": "Diario Fixture", "observations": 3}],
    "by_device": [{"label": "mobile", "observations": 2}, {"label": "desktop", "observations": 1}],
    "observations_by_day": [{"day": f"2026-12-{d}", "observations": n}
                            for d, n in [(18, 0), (19, 1), (20, 1), (21, 1)]],
    "recent_observations": [ITEM], "recent_runs": [], "recent_agent_logs": [],
}
EMPTY_OVERVIEW = {**OVERVIEW, "totals": {k: 0 for k in OVERVIEW["totals"]},
                  "observations_24h": 0, "observations_7d": 0,
                  "last_observed_at": None, "by_network": [], "by_publisher": [],
                  "by_device": [], "observations_by_day": [],
                  "recent_observations": []}
DETAIL = {
    "ad_id": AD_ID, "status": "active", "first_seen_at": "2026-12-20T15:00:00+00:00",
    "last_seen_at": "2026-12-21T15:00:00+00:00", "title": ITEM["title"],
    "description": ITEM["description"], "call_to_action": "Ver más",
    "creative_image_url": IMG, "network_name": "Taboola",
    "advertiser_name": "Anunciante fixture", "offer_name": "Oferta fixture",
    "landing_page_url": ITEM["landing_page_url"], "observation_count": 2,
    "publishers": ["diario.fixture.example.ar"], "devices": ["desktop", "mobile"],
    "observations": [ITEM, ITEM2],
}
AGENTS = {"agents": [
    {"role": role, "name": name, "reported": False, "last_event_type": None,
     "last_message": None, "last_level": None, "last_seen_at": None, "log_count": 0}
    for role, name in [("orchestrator", "00 · Orquestrador"), ("scout", "01 · Scout"),
                       ("hunter", "02 · Hunter"), ("capture", "03 · Capture"),
                       ("landing_inspector", "04 · Landing Inspector"),
                       ("quality_control", "05 · Quality Control"), ("analyst", "06 · Analyst")]
], "source": "agent_logs"}
OPERATIONS = {"jobs_by_status": {}, "runs_by_status": {}, "queue": [],
              "recent_jobs": [], "recent_runs": [], "failures": []}
NETWORKS = [{"id": "55555555-5555-5555-5555-555555555555", "name": "Taboola",
             "website": None, "status": "paused"}]
PUBLISHERS = [{"id": "66666666-6666-6666-6666-666666666666", "name": "Diario Fixture",
               "domain": "diario.fixture.example.ar", "country_code": "AR",
               "category": "fixture", "monitoring_status": "paused", "priority": 2}]


class FixtureHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        parsed = urlparse(self.path)
        path, query = parsed.path, parsed.query
        if path.endswith("/dashboard/overview"):
            data = EMPTY_OVERVIEW if "country_code=BR" in query else OVERVIEW
        elif path.endswith("/dashboard/library"):
            empty = "search=sem-resultado-fixture" in query
            data = {"items": [] if empty else [ITEM, ITEM2],
                    "total": 0 if empty else 2, "limit": 30, "offset": 0}
        elif "/dashboard/ads/" in path:
            data = DETAIL
        elif path.endswith("/dashboard/agents"):
            data = AGENTS
        elif path.endswith("/dashboard/operations"):
            data = OPERATIONS
        elif path.endswith("/ad-networks"):
            data = NETWORKS
        elif path.endswith("/publishers"):
            data = PUBLISHERS
        elif path.endswith("/pages"):
            data = []
        else:
            data = {}
        body = json.dumps(data).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def wait_ready(url: str, timeout: float = 60) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(url, timeout=3)
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError(f"not ready: {url}")


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dashboard-screenshots"
    out.mkdir(parents=True, exist_ok=True)
    server = HTTPServer(("127.0.0.1", API_PORT), FixtureHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    env = {**os.environ, "BACKEND_API_URL": f"http://127.0.0.1:{API_PORT}",
           "CAPTURE_PIPELINE_TOKEN": "fixture-token"}
    web = subprocess.Popen(
        ["npx", "next", "start", "-p", str(WEB_PORT)],
        cwd=ROOT / "frontend", env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    checks: list[str] = []
    try:
        wait_ready(f"http://127.0.0.1:{WEB_PORT}/")
        from playwright.sync_api import sync_playwright

        pages = [("visao-geral-biblioteca", "/"), ("detalhe-anuncio", f"/ads/{AD_ID}"),
                 ("agentes", "/agentes"), ("operacoes", "/operacoes"),
                 ("configuracoes", "/configuracoes")]
        with sync_playwright() as playwright:
            executable = os.environ.get("CHROMIUM_EXECUTABLE_PATH") or None
            browser = playwright.chromium.launch(executable_path=executable)
            for label, viewport in [("desktop", {"width": 1440, "height": 1000}),
                                    ("mobile", {"width": 390, "height": 844})]:
                page = browser.new_page(viewport=viewport)
                errors: list[str] = []
                page.on("pageerror", lambda exc: errors.append(str(exc)))
                for name, path in pages:
                    page.goto(f"http://127.0.0.1:{WEB_PORT}{path}",
                              wait_until="networkidle", timeout=30000)
                    page.wait_for_timeout(700)
                    overflow = page.evaluate(
                        "document.documentElement.scrollWidth - document.documentElement.clientWidth")
                    assert overflow <= 1, f"{label} {name}: horizontal overflow {overflow}px"
                    page.screenshot(path=str(out / f"{label}-{name}.png"), full_page=True)
                    checks.append(f"{label}:{name}:no-overflow")
                # Navigation + filters + empty state on home.
                page.goto(f"http://127.0.0.1:{WEB_PORT}/", wait_until="networkidle")
                if label == "mobile":
                    page.get_by_role("button", name="Abrir navegação").click()
                    checks.append("mobile:menu-opens")
                page.get_by_placeholder("Buscar título, descrição, oferta, publisher ou domínio").fill(
                    "sem-resultado-fixture")
                page.get_by_role("button", name="Filtrar").click()
                page.wait_for_timeout(900)
                assert "Nenhum anúncio encontrado" in page.locator("body").inner_text()
                page.screenshot(path=str(out / f"{label}-biblioteca-vazia.png"), full_page=True)
                checks.append(f"{label}:filter-empty-state")
                assert not errors, f"{label} page errors: {errors}"
                page.close()
            browser.close()
    finally:
        try:
            os.killpg(web.pid, 15)
        except ProcessLookupError:
            pass
        server.shutdown()
    print(json.dumps({"fixture": True, "status": "passed", "checks": checks,
                      "screenshots_dir": str(out)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
