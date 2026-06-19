"""
FastAPI application entrypoint.

Day 1 goal: prove the container boots, connects to Postgres, and responds
to a request. Real business routes get added in Day 2 via app/api/.
"""

from fastapi import FastAPI
from sqlalchemy import text

from app.db.session import engine

app = FastAPI(
    title="AI-Powered Transaction Processing Pipeline",
    description="Async CSV ingestion, cleaning, anomaly detection, and LLM-powered classification.",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
async def health_check():
    """Confirms the API process is up and can reach Postgres."""
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = "ok"
    except Exception as exc:
        db_status = f"error: {exc}"

    return {
        "api": "ok",
        "database": db_status,
    }
