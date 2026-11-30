import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL, make_url

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

app_version = (
    Path(__file__).resolve().parent.parent.joinpath("VERSION")
    .read_text(encoding="utf-8")
    .strip()
)
if not app_version:
    raise ValueError("VERSION must not be empty")

backend = os.getenv("NETPULSE_BACKEND", "memory")
if backend not in {"memory", "mysql", "mongodb"}:
    raise ValueError("NETPULSE_BACKEND must be memory, mysql or mongodb")

mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
mongodb_db_name = os.getenv("MONGODB_DB_NAME", "netpulse_db")
devices_collection = os.getenv("DEVICES_COLLECTION", "devices")
alerts_collection = os.getenv("ALERTS_COLLECTION", "alerts")

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "NETPULSE_CORS_ORIGINS", "http://localhost:5173"
    ).split(",")
    if origin.strip()
]


def database_url() -> URL:
    if value := os.getenv("DATABASE_URL"):
        return make_url(value)
    return URL.create(
        "mysql+pymysql",
        username=os.getenv("MYSQL_USER", "netpulse_user"),
        password=os.getenv("MYSQL_PASSWORD"),
        host=os.getenv("MYSQL_HOST", "localhost"),
        port=int(os.getenv("MYSQL_PORT", "3306")),
        database=os.getenv("MYSQL_DB", "netpulse_db"),
    )
