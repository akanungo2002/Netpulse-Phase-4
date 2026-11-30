from typing import Literal

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models import Alert, Device
from app.db.session import SessionLocal
from app.models import AlertResponse, DeviceResponse
from app.services.device_service import DeviceAlreadyExistsError


class MySqlDeviceRepository:
    def __init__(self, session_factory=SessionLocal) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _to_device(row: Device) -> DeviceResponse:
        return DeviceResponse(
            device_id=row.device_id,
            name=row.name,
            device_type=row.device_type,
            ip_address=row.ip_address,
            status=row.status,
            location=row.location,
        )

    @staticmethod
    def _to_alert(row: Alert) -> AlertResponse:
        return AlertResponse(
            device_id=row.device_id,
            message=row.message,
            timestamp=row.timestamp,
        )

    def add_device(self, device: DeviceResponse) -> DeviceResponse:
        with self._session_factory() as session:
            try:
                row = Device(
                    device_id=device.device_id,
                    name=device.name,
                    device_type=device.device_type,
                    ip_address=device.ip_address,
                    status=device.status,
                    location=device.location,
                )
                session.add(row)
                session.commit()
                session.refresh(row)
                return self._to_device(row)
            except IntegrityError as error:
                session.rollback()
                raise DeviceAlreadyExistsError(
                    f"Device {device.device_id} already exists"
                ) from error

    def list_devices(self) -> list[DeviceResponse]:
        with self._session_factory() as session:
            rows = session.scalars(select(Device).order_by(Device.id)).all()
            return [self._to_device(row) for row in rows]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        with self._session_factory() as session:
            row = session.scalar(select(Device).where(Device.device_id == device_id))
            return self._to_device(row) if row is not None else None

    def update_status(
        self, device_id: str, status: Literal["online", "offline"]
    ) -> DeviceResponse | None:
        with self._session_factory() as session:
            row = session.scalar(select(Device).where(Device.device_id == device_id))
            if row is None:
                return None
            row.status = status
            session.commit()
            session.refresh(row)
            return self._to_device(row)

    def save_alert(self, alert: AlertResponse) -> AlertResponse:
        with self._session_factory() as session:
            row = Alert(
                device_id=alert.device_id,
                message=alert.message,
                timestamp=alert.timestamp,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            return self._to_alert(row)

    def list_alerts(self) -> list[AlertResponse]:
        with self._session_factory() as session:
            rows = session.scalars(select(Alert).order_by(Alert.timestamp, Alert.id)).all()
            return [self._to_alert(row) for row in rows]
