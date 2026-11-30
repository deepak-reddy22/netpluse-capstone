from pymongo import MongoClient
from pymongo.database import Database

from app.config import mongodb_db_name, mongodb_uri


def create_client() -> MongoClient:
    return MongoClient(mongodb_uri, tz_aware=True, serverSelectionTimeoutMS=5000)


def get_db(client: MongoClient) -> Database:
    return client[mongodb_db_name]
