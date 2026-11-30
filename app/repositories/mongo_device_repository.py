from pymongo import ReturnDocument
from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.config import alerts_collection, devices_collection
from app.db.collections import (
    alert_document,
    alert_from_document,
    device_document,
    device_from_document,
)
from app.models import AlertResponse, DeviceResponse, DeviceStatus
from app.services.device_service import DeviceAlreadyExistsError


class MongoDeviceRepository:
    def __init__(self, db: Database) -> None:
        self.devices = db[devices_collection]
        self.alerts = db[alerts_collection]

    def add_device(self, device: DeviceResponse) -> DeviceResponse:
        try:
            self.devices.insert_one(device_document(device))
        except DuplicateKeyError as error:
            raise DeviceAlreadyExistsError(device.device_id) from error
        return device.model_copy(deep=True)

    def list_devices(self) -> list[DeviceResponse]:
        return [
            device_from_document(document)
            for document in self.devices.find({}, {"_id": 0}).sort("device_id", 1)
        ]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        document = self.devices.find_one({"device_id": device_id}, {"_id": 0})
        return device_from_document(document) if document is not None else None

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse | None:
        document = self.devices.find_one_and_update(
            {"device_id": device_id},
            {"$set": {"status": status.value}},
            projection={"_id": 0},
            return_document=ReturnDocument.AFTER,
        )
        return device_from_document(document) if document is not None else None

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        self.alerts.insert_one(alert_document(alert))
        return alert.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        return [
            alert_from_document(document)
            for document in self.alerts.find({}, {"_id": 0}).sort("_id", 1)
        ]
