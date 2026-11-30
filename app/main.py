from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import app_version, cors_origins
from app.routes.devices import router

app = FastAPI(
    title="NetPulse",
    description="Network device monitoring API",
    version=app_version,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router)
