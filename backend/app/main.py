from fastapi import FastAPI

from app.api.routes import router

app = FastAPI(
    title="Native Ads Intelligence Miner API",
    version="0.1.0",
    description="Competitive intelligence API for native advertising research.",
)

app.include_router(router)
