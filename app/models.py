import ipaddress
from datetime import UTC, datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class DeviceFields(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    device_type: Literal["router", "switch", "server"]
    ip_address: str
    status: Literal["online", "offline"] = "online"
    location: str | None = None

    @field_validator("ip_address")
    @classmethod
    def validate_ipv4(cls, value: str) -> str:
        try:
            ipaddress.IPv4Address(value)
        except ipaddress.AddressValueError as error:
            raise ValueError("ip_address must be a valid IPv4 address") from error
        return value


class DeviceCreate(DeviceFields):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "device_id": "RTR-101",
                    "name": "Core Router",
                    "device_type": "router",
                    "ip_address": "192.168.1.10",
                    "status": "online",
                }
            ]
        }
    )

    device_id: str | None = Field(default=None, min_length=1, max_length=100)


class DeviceResponse(DeviceFields):
    device_id: str = Field(
        default_factory=lambda: str(uuid4()), min_length=1, max_length=100
    )


class StatusUpdate(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"status": "offline"}]}
    )

    status: Literal["online", "offline"]


class AlertResponse(BaseModel):
    device_id: str = Field(min_length=1, max_length=100)
    message: str
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
