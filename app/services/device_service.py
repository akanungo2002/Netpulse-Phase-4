from __future__ import annotations

from typing import Literal

from app.events import create_offline_alert
from app.models import AlertResponse, DeviceCreate, DeviceResponse, StatusUpdate
from app.repositories.device_repository import DeviceRepository


class DeviceNotFoundError(Exception):
    pass


class DeviceAlreadyExistsError(Exception):
    pass


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self._repository = repository

    def register(self, device: DeviceCreate | DeviceResponse) -> DeviceResponse:
        if isinstance(device, DeviceCreate):
            device_data = device.model_dump(exclude={"device_id"})
            if device.device_id is not None:
                device_data["device_id"] = device.device_id
            device = DeviceResponse(**device_data)
        if self._repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(f"Device {device.device_id} already exists")
        return self._repository.add_device(device)

    def list(self) -> list[DeviceResponse]:
        return self._repository.list_devices()

    def list_alerts(self) -> list[AlertResponse]:
        return self._repository.list_alerts()

    def get(self, device_id: str) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(f"Device {device_id} not found")
        return device

    def update_status(
        self,
        device_id: str,
        status: StatusUpdate | Literal["online", "offline"],
    ) -> DeviceResponse:
        current_device = self.get(device_id)
        new_status = status.status if isinstance(status, StatusUpdate) else status
        updated_device = self._repository.update_status(device_id, new_status)
        if updated_device is None:
            raise DeviceNotFoundError(f"Device {device_id} not found")
        if current_device.status == "online" and updated_device.status == "offline":
            create_offline_alert(self._repository, device_id)
        return updated_device

