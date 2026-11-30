from datetime import UTC, datetime
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import create_app
from app.models import AlertResponse, DeviceResponse, StatusUpdate
from app.repositories.device_repository import InMemoryDeviceRepository


def test_cors_allows_vite_origin_only() -> None:
    client = TestClient(create_app())
    headers = {
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "POST",
        "Access-Control-Request-Headers": "content-type, authorization",
    }

    preflight = client.options("/devices", headers=headers)
    assert preflight.status_code == 200
    assert preflight.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert preflight.headers["access-control-allow-credentials"] == "true"
    assert "POST" in preflight.headers["access-control-allow-methods"]
    assert preflight.headers["access-control-allow-headers"] == "content-type, authorization"

    response = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers["access-control-allow-credentials"] == "true"

    headers["Origin"] = "http://example.com"
    rejected = client.options("/devices", headers=headers)
    assert rejected.status_code == 400
    assert "access-control-allow-origin" not in rejected.headers


def test_device_lifecycle() -> None:
    client = TestClient(create_app())

    created = client.post(
        "/devices",
        json={
            "device_id": "RTR-101",
            "name": "Router A",
            "device_type": "router",
            "ip_address": "192.168.1.1",
        },
    )
    assert created.status_code == 201
    device = created.json()
    assert device["device_id"]
    assert device["device_id"] == "RTR-101"
    assert device["name"] == "Router A"
    assert device["device_type"] == "router"
    assert device["ip_address"] == "192.168.1.1"
    assert device["status"] == "online"

    fetched = client.get(f"/devices/{device['device_id']}")
    assert fetched.status_code == 200
    assert fetched.json() == device

    duplicate = client.post(
        "/devices",
        json={
            "device_id": "RTR-101",
            "name": "Duplicate Router",
            "device_type": "router",
            "ip_address": "192.168.1.2",
        },
    )
    assert duplicate.status_code == 409

    updated = client.patch(
        f"/devices/{device['device_id']}/status",
        json={"status": "online"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "online"


def test_post_generates_device_id_when_omitted() -> None:
    client = TestClient(create_app())

    response = client.post(
        "/devices",
        json={
            "name": "Generated ID router",
            "device_type": "router",
            "ip_address": "192.168.1.50",
        },
    )

    assert response.status_code == 201
    assert response.json()["device_id"]


def test_device_rejects_invalid_ipv4_and_device_type() -> None:
    client = TestClient(create_app())

    invalid_ip = client.post(
        "/devices",
        json={"name": "Bad IP", "device_type": "server", "ip_address": "999.1.1.1"},
    )
    assert invalid_ip.status_code == 422

    invalid_type = client.post(
        "/devices",
        json={"name": "Bad type", "device_type": "firewall", "ip_address": "192.168.1.2"},
    )
    assert invalid_type.status_code == 422

    invalid_status = client.post(
        "/devices",
        json={
            "name": "Bad status",
            "device_type": "switch",
            "ip_address": "192.168.1.3",
            "status": "maintenance",
        },
    )
    assert invalid_status.status_code == 422


def test_health_and_openapi_endpoint_surface() -> None:
    client = TestClient(create_app())

    health = client.get("/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok"}

    openapi = client.get("/openapi.json").json()
    paths = openapi["paths"]
    operations = {
        (path, method)
        for path, methods in paths.items()
        for method in methods
    }
    assert operations == {
        ("/devices", "get"),
        ("/devices", "post"),
        ("/devices/{device_id}", "get"),
        ("/devices/{device_id}/status", "patch"),
        ("/alerts", "get"),
        ("/health", "get"),
    }

    schemas = openapi["components"]["schemas"]
    assert schemas["DeviceCreate"]["examples"][0]["device_type"] == "router"
    assert schemas["StatusUpdate"]["examples"] == [{"status": "offline"}]
    assert paths["/devices"]["post"]["responses"]["201"]
    assert paths["/devices"]["post"]["responses"]["409"]["description"]
    assert paths["/devices/{device_id}"]["get"]["responses"]["404"]["description"]
    assert (
        paths["/devices/{device_id}/status"]["patch"]["responses"]["404"]["description"]
    )


def test_status_update_and_alert_response_models() -> None:
    device_id = uuid4()
    update = StatusUpdate(status="offline")
    alert = AlertResponse(device_id=str(device_id), message="Device disconnected")

    assert update.status == "offline"
    assert alert.device_id == str(device_id)
    assert alert.message == "Device disconnected"
    assert alert.timestamp.utcoffset().total_seconds() == 0

    with pytest.raises(ValidationError):
        StatusUpdate(status="unknown")


def test_in_memory_repository_returns_copies() -> None:
    repository = InMemoryDeviceRepository()
    device = DeviceResponse(
        name="Server A",
        device_type="server",
        ip_address="192.168.1.10",
    )
    stored_device = repository.add_device(device)
    stored_device.name = "Changed response"

    fetched_device = repository.get_device(device.device_id)
    assert fetched_device is not None
    assert fetched_device.name == "Server A"

    listed_devices = repository.list_devices()
    listed_devices[0].name = "Changed list item"
    assert repository.get_device(device.device_id).name == "Server A"

    updated_device = repository.update_status(device.device_id, "offline")
    assert updated_device is not None
    assert updated_device.status == "offline"

    alert = AlertResponse(device_id=device.device_id, message="Connection lost")
    saved_alert = repository.save_alert(alert)
    saved_alert.message = "Changed response"
    listed_alerts = repository.list_alerts()
    listed_alerts[0].message = "Changed list item"
    assert repository.list_alerts()[0].message == "Connection lost"


def test_offline_transition_creates_one_alert_for_string_device_id() -> None:
    client = TestClient(create_app())
    initially_offline = client.post(
        "/devices",
        json={
            "device_id": "SRV-101",
            "name": "Server Initial Offline",
            "device_type": "server",
            "ip_address": "192.168.1.40",
            "status": "offline",
        },
    )
    assert initially_offline.status_code == 201
    client.patch("/devices/SRV-101/status", json={"status": "offline"})
    assert client.get("/alerts").json() == []

    registered = client.post(
        "/devices",
        json={
            "device_id": "RTR-101",
            "name": "Router 101",
            "device_type": "router",
            "ip_address": "192.168.1.41",
        },
    )
    assert registered.status_code == 201

    first_update = client.patch("/devices/RTR-101/status", json={"status": "offline"})
    second_update = client.patch("/devices/RTR-101/status", json={"status": "offline"})
    assert first_update.status_code == 200
    assert first_update.json()["status"] == "offline"
    assert second_update.status_code == 200
    assert second_update.json()["status"] == "offline"

    alerts = client.get("/alerts")
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1
    alert = alerts.json()[0]
    assert alert["device_id"] == "RTR-101"
    assert "Router 101" in alert["message"]
    timestamp = datetime.fromisoformat(alert["timestamp"].replace("Z", "+00:00"))
    assert timestamp.utcoffset().total_seconds() == 0


