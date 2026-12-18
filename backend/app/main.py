from fastapi import FastAPI

from app.api.publishers import router as publishers_router
from app.api.routes import router as system_router

app = FastAPI(
    title="Native Ads Intelligence Miner API",
    version="0.2.0",
    description="Competitive intelligence API for native advertising research.",
)

app.include_router(system_router)
app.include_router(publishers_router)
