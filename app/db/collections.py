from datetime import datetime
from typing import Any

from pymongo.database import Database

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION


def ensure_indexes(db: Database) -> None:
    db[DEVICES_COLLECTION].create_index("device_id", unique=True, name="device_id_1")
    db[ALERTS_COLLECTION].create_index("device_id", name="alert_device_id_1")
    db[ALERTS_COLLECTION].create_index("timestamp", name="alert_timestamp_1")


def device_document(device: dict[str, Any]) -> dict[str, Any]:
    document = dict(device)
    document.setdefault("location", None)
    return document


def device_payload(document: dict[str, Any]) -> dict[str, Any]:
    payload = {key: value for key, value in document.items() if key != "_id"}
    payload.setdefault("location", None)
    return payload


def alert_document(alert: dict[str, Any]) -> dict[str, Any]:
    document = dict(alert)
    timestamp = document.get("timestamp")
    if isinstance(timestamp, datetime):
        document["timestamp"] = timestamp
    return document


def alert_payload(document: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in document.items() if key != "_id"}
