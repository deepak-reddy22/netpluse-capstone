from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import app_version, backend, cors_origins
from app.db.collections import ensure_indexes
from app.db.mongo import create_client, get_db
from app.routes.devices import router


@asynccontextmanager
async def lifespan(app: FastAPI):
    if backend != "mongodb":
        yield
        return

    client = create_client()
    try:
        db = get_db(client)
        ensure_indexes(db)
        app.state.mongo_db = db
        yield
    finally:
        client.close()


app = FastAPI(
    title="NetPulse",
    description="Network device monitoring API",
    version=app_version,
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
