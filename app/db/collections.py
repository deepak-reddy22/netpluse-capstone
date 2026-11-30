from datetime import datetime
from typing import NotRequired, TypedDict

from pymongo import ASCENDING
from pymongo.database import Database

from app.config import alerts_collection, devices_collection
from app.models import AlertResponse, DeviceResponse


class DeviceDocument(TypedDict):
    device_id: str
    name: str
    device_type: str
    ip_address: str
    status: str
    location: NotRequired[str | None]


class AlertDocument(TypedDict):
    device_id: str
    message: str
    timestamp: datetime


def device_document(device: DeviceResponse) -> DeviceDocument:
    return {
        "device_id": device.device_id,
        "name": device.name,
        "device_type": device.device_type.value,
        "ip_address": str(device.ip_address),
        "status": device.status.value,
    }


def alert_document(alert: AlertResponse) -> AlertDocument:
    return {
        "device_id": alert.device_id,
        "message": alert.message,
        "timestamp": alert.timestamp,
    }


def device_from_document(document: dict) -> DeviceResponse:
    return DeviceResponse.model_validate(document)


def alert_from_document(document: dict) -> AlertResponse:
    return AlertResponse.model_validate(document)


def ensure_indexes(db: Database) -> None:
    db[devices_collection].create_index([("device_id", ASCENDING)], unique=True)
    db[alerts_collection].create_index([("device_id", ASCENDING)])
    db[alerts_collection].create_index([("timestamp", ASCENDING)])
