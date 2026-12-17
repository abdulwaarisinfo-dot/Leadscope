import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from .legacy_import import import_legacy_sql
from .routes import auth, coach, leads, profile, queue, settings
from .store import ensure_indexes, get_database

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    d = get_database()
    ensure_indexes(d)
    import_legacy_sql(d)
    # An analysis can be interrupted by a restart. Never leave a lead spinning forever.
    d.leads.update_many(
        {"analysis_status": "running"},
        {"$set": {"analysis_status": "failed", "analysis_error": "Interrupted by a restart. Run the analysis again."}},
    )
    yield


app = FastAPI(title="Leadscope API", version="1.0.0", lifespan=lifespan)

app.include_router(auth.router)
for module in (profile, leads, queue, settings, coach):
    app.include_router(module.router)


@app.get("/api/health")
def health():
    try:
        get_database().command("ping")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(503, "Database is not reachable.") from e
    return {"ok": True}
