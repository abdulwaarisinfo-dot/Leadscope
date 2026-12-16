import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy import select, update

from . import security
from .db import SessionLocal, engine
from .models import Base, Lead
from .migrate import add_missing_columns
from .routes import auth, coach, leads, profile, queue, settings
from .services.analysis import get_profile

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(engine)
    add_missing_columns(engine)
    with SessionLocal() as db:
        get_profile(db)
        # An analysis can be interrupted by a restart. Never leave a lead spinning forever.
        db.execute(
            update(Lead)
            .where(Lead.analysis_status == "running")
            .values(analysis_status="failed", analysis_error="Interrupted by a restart. Run the analysis again.")
        )
        db.commit()
    yield


app = FastAPI(title="Leadscope API", version="1.0.0", lifespan=lifespan)

app.include_router(auth.router)
protected = [Depends(security.require_auth)]
for module in (profile, leads, queue, settings, coach):
    app.include_router(module.router, dependencies=protected)


@app.get("/api/health")
def health():
    with SessionLocal() as db:
        db.execute(select(1))
    return {"ok": True}
