import pytest

from app.models import DeviceCreate
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def service() -> DeviceService:
    repository = InMemoryDeviceRepository()
    return DeviceService(repository)


def make_device(device_id: str, status: str = "online") -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name=f"Device {device_id}",
        device_type="router",
        ip_address="192.168.10.1",
        status=status,
    )


def test_register_device(service: DeviceService) -> None:
    device = service.register(make_device("RTR-201"))

    assert device.device_id == "RTR-201"
    assert service.get("RTR-201") == device
    assert service.list() == [device]


def test_register_rejects_duplicate_id(service: DeviceService) -> None:
    service.register(make_device("RTR-202"))

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device("RTR-202"))


def test_get_and_update_missing_device_raise_not_found(service: DeviceService) -> None:
    with pytest.raises(DeviceNotFoundError):
        service.get("RTR-missing")

    with pytest.raises(DeviceNotFoundError):
        service.update_status("RTR-missing", "offline")


def test_initial_offline_registration_does_not_create_alert(service: DeviceService) -> None:
    service.register(make_device("SRV-201", status="offline"))

    assert service.list_alerts() == []


def test_online_to_offline_creates_one_alert(service: DeviceService) -> None:
    device = service.register(make_device("RTR-203"))

    updated = service.update_status(device.device_id, "offline")
    alerts = service.list_alerts()

    assert updated.status == "offline"
    assert len(alerts) == 1
    assert alerts[0].device_id == device.device_id


def test_repeated_offline_update_does_not_create_another_alert(
    service: DeviceService,
) -> None:
    device = service.register(make_device("RTR-204"))

    service.update_status(device.device_id, "offline")
    service.update_status(device.device_id, "offline")

    assert len(service.list_alerts()) == 1