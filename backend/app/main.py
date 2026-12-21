from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.capture_pipeline import require_pipeline_token
from app.core.config import get_settings

from app.api.agent_logs import router as agent_logs_router
from app.api.ingestion import router as ingestion_router
from app.api.asset_uploads import router as asset_uploads_router
from app.api.assets import router as assets_router
from app.api.capture_jobs import router as capture_jobs_router
from app.api.capture_runs import router as capture_runs_router
from app.api.capture_pipeline import router as capture_pipeline_router
from app.api.capture_scheduler import router as capture_scheduler_router
from app.api.dashboard import router as dashboard_router
from app.api.landing_pages import router as landing_pages_router
from app.api.ad_creatives import router as ad_creatives_router
from app.api.ad_networks import router as ad_networks_router
from app.api.ad_observations import router as ad_observations_router
from app.api.ads import router as ads_router
from app.api.advertisers import router as advertisers_router
from app.api.offers import router as offers_router
from app.api.publishers import router as publishers_router
from app.api.publisher_pages import router as publisher_pages_router
from app.api.routes import router as system_router

_settings = get_settings()
_is_production = _settings.app_env.strip().lower() == "production"
app = FastAPI(
    title="Native Ads Intelligence Miner API",
    version="1.0.0",
    description="Competitive intelligence API for native advertising research.",
    docs_url=None if _is_production else "/docs",
    redoc_url=None if _is_production else "/redoc",
    openapi_url=None if _is_production else "/openapi.json",
)
_cors_origins = [o.strip() for o in _settings.cors_origins.split(",") if o.strip()]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Pipeline-Token"],
    )
# Every non-system router requires the pipeline token (fail-closed when the
# server token is unset). Only GET /health stays public; database/redis
# health checks carry their own token dependency in routes.py.
_auth = [Depends(require_pipeline_token)]

app.include_router(system_router)
app.include_router(dashboard_router, dependencies=_auth)
app.include_router(agent_logs_router, dependencies=_auth)
app.include_router(ingestion_router, dependencies=_auth)
app.include_router(publishers_router, dependencies=_auth)
app.include_router(publisher_pages_router, dependencies=_auth)
app.include_router(ad_networks_router, dependencies=_auth)
app.include_router(offers_router, dependencies=_auth)
app.include_router(advertisers_router, dependencies=_auth)
app.include_router(ads_router, dependencies=_auth)
app.include_router(ad_creatives_router, dependencies=_auth)
app.include_router(ad_observations_router, dependencies=_auth)
app.include_router(capture_jobs_router, dependencies=_auth)
app.include_router(capture_runs_router, dependencies=_auth)
app.include_router(capture_pipeline_router, dependencies=_auth)
app.include_router(capture_scheduler_router, dependencies=_auth)
app.include_router(landing_pages_router, dependencies=_auth)
app.include_router(asset_uploads_router, dependencies=_auth)
app.include_router(assets_router, dependencies=_auth)
