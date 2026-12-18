from fastapi import FastAPI

app = FastAPI(
    title="Native Ads Intelligence Miner API",
    version="0.1.0",
    description="Competitive intelligence API for native advertising research.",
)


@app.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    """Basic process health check; does not imply database connectivity."""
    return {"status": "ok", "service": "native-hunter-api"}
