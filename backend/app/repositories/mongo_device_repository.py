from typing import Literal

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.db.collections import (
    alert_document,
    alert_payload,
    device_document,
    device_payload,
)
from app.models import AlertResponse, DeviceResponse
from app.services.device_service import DeviceAlreadyExistsError


class MongoDeviceRepository:
    def __init__(self, db) -> None:
        self._db = db
        self._devices = db[DEVICES_COLLECTION]
        self._alerts = db[ALERTS_COLLECTION]

    def add_device(self, device: DeviceResponse) -> DeviceResponse:
        try:
            self._devices.insert_one(device_document(device.model_dump(mode="json")))
        except DuplicateKeyError as error:
            raise DeviceAlreadyExistsError(f"Device {device.device_id} already exists") from error
        return device.model_copy(deep=True)

    def list_devices(self) -> list[DeviceResponse]:
        return [
            DeviceResponse.model_validate(device_payload(document))
            for document in self._devices.find({})
        ]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        document = self._devices.find_one({"device_id": device_id})
        return DeviceResponse.model_validate(device_payload(document)) if document else None

    def update_status(
        self, device_id: str, status: Literal["online", "offline"]
    ) -> DeviceResponse | None:
        document = self._devices.find_one_and_update(
            {"device_id": device_id},
            {"$set": {"status": status}},
            return_document=ReturnDocument.AFTER,
        )
        return DeviceResponse.model_validate(device_payload(document)) if document else None

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        self._alerts.insert_one(alert_document(alert.model_dump(mode="json")))
        return alert.model_copy(deep=True)

    def list_alerts(self) -> list[AlertResponse]:
        return [
            AlertResponse.model_validate(alert_payload(document))
            for document in self._alerts.find({}).sort("timestamp", 1)
        ]
