import importlib
from datetime import timezone

import mongomock
import pytest
from fastapi.testclient import TestClient

from app.config import alerts_collection, devices_collection
from app.db.collections import ensure_indexes
from app.dependencies import mongo_repository, repository_provider
from app.models import DeviceCreate, DeviceStatus
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def db():
    client = mongomock.MongoClient(tz_aware=True)
    database = client["netpulse_test"]
    ensure_indexes(database)
    yield database
    client.close()


def make_device(device_id: str = "RTR-101", status: str = "online") -> DeviceCreate:
    return DeviceCreate.model_validate(
        {
            "device_id": device_id,
            "name": "Branch Router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
            "status": status,
        }
    )


def test_indexes_are_idempotent_and_unique(db) -> None:
    ensure_indexes(db)
    assert db[devices_collection].index_information()["device_id_1"]["unique"]
    assert "device_id_1" in db[alerts_collection].index_information()
    assert "timestamp_1" in db[alerts_collection].index_information()


def test_mongo_service_contract_and_document_evolution(db) -> None:
    repository = MongoDeviceRepository(db)
    service = DeviceService(repository)
    registered = service.register(make_device())
    assert service.get(registered.device_id) == registered
    assert service.list() == [registered]
    with pytest.raises(DeviceAlreadyExistsError):
        repository.add_device(registered)
    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device())
    with pytest.raises(DeviceNotFoundError):
        service.get("missing")
    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing", DeviceStatus.offline)

    service.register(make_device("RTR-102", "offline"))
    assert repository.list_alerts() == []
    service.update_status("RTR-101", DeviceStatus.offline)
    service.update_status("RTR-101", DeviceStatus.offline)
    alerts = MongoDeviceRepository(db).list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == "RTR-101"
    assert alerts[0].timestamp.utcoffset() == timezone.utc.utcoffset(None)

    db[devices_collection].update_one(
        {"device_id": "RTR-101"}, {"$set": {"location": "Building A"}}
    )
    assert repository.get_device("RTR-101").status == DeviceStatus.offline
    assert repository.get_device("RTR-102") is not None
    assert "_id" not in repository.get_device("RTR-101").model_dump()


def test_mongo_http_flow_and_startup(monkeypatch) -> None:
    main = importlib.import_module("app.main")
    client = mongomock.MongoClient(tz_aware=True)
    monkeypatch.setattr(main, "backend", "mongodb")
    monkeypatch.setattr(main, "create_client", lambda: client)
    main.app.dependency_overrides[repository_provider] = mongo_repository
    try:
        with TestClient(main.app) as http:
            response = http.post("/devices", json=make_device().model_dump(mode="json"))
            assert response.status_code == 201
            assert http.post("/devices", json=make_device().model_dump(mode="json")).status_code == 409
            assert http.get("/devices").json() == [response.json()]
            assert http.patch("/devices/RTR-101/status", json={"status": "offline"}).status_code == 200
            assert http.patch("/devices/RTR-101/status", json={"status": "offline"}).status_code == 200
            alerts = http.get("/alerts").json()
            assert len(alerts) == 1
            assert alerts[0]["device_id"] == "RTR-101"
            assert "_id" not in alerts[0]
            assert http.get("/devices/missing").status_code == 404
    finally:
        main.app.dependency_overrides.clear()
