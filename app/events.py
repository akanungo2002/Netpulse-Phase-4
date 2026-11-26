from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TypeVar

from app.models import AlertResponse, DeviceResponse
from app.repositories.device_repository import InMemoryDeviceRepository


@dataclass(frozen=True)
class DeviceCreated:
    device: DeviceResponse


@dataclass(frozen=True)
class DeviceDeleted:
    device_id: str


Event = TypeVar("Event")
EventHandler = Callable[[Event], None]


class EventBus:
    def __init__(self) -> None:
        self._handlers: dict[type, list[Callable[[object], None]]] = {}

    def subscribe(self, event_type: type[Event], handler: EventHandler[Event]) -> None:
        self._handlers.setdefault(event_type, []).append(handler)

    def publish(self, event: object) -> None:
        for handler in self._handlers.get(type(event), []):
            handler(event)


def create_offline_alert(repository: InMemoryDeviceRepository, device_id: str) -> None:
    device = repository.get_device(device_id)
    device_name = device.name if device is not None else str(device_id)
    alert = AlertResponse(
        device_id=device_id,
        message=f"Device {device_name} went offline.",
        timestamp=datetime.now(UTC),
    )
    repository.save_alert(alert)
