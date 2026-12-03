import asyncio
from datetime import datetime, timezone
from typing import Callable
from uuid import uuid4

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.sagas.models import Incident, ProcessedEvent, SagaOutbox


class EventEnvelope(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid4()))
    correlation_id: str
    causation_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ProbeMarkedOffline(EventEnvelope):
    device_id: int


class IncidentOpened(EventEnvelope):
    device_id: int
    incident_id: str


class EscalationNotified(EventEnvelope):
    incident_id: str


class EscalationFailed(EventEnvelope):
    incident_id: str
    reason: str


class InProcessEventBus:
    def __init__(self):
        self.handlers: dict[type[EventEnvelope], list[Callable]] = {}
        self.published: list[EventEnvelope] = []

    def subscribe(self, event_type: type[EventEnvelope], handler: Callable):
        self.handlers.setdefault(event_type, []).append(handler)

    async def publish(self, event: EventEnvelope):
        self.published.append(event)
        for handler in self.handlers.get(type(event), []):
            await handler(event)


def store_event(session: AsyncSession, event: EventEnvelope):
    session.add(SagaOutbox(event_id=event.event_id, correlation_id=event.correlation_id,
                           event_type=type(event).__name__, payload_json=event.model_dump_json()))


async def already_processed(session: AsyncSession, consumer: str, event_id: str) -> bool:
    return await session.scalar(select(ProcessedEvent.id).where(
        ProcessedEvent.consumer == consumer, ProcessedEvent.event_id == event_id
    )) is not None


class IncidentService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], bus: InProcessEventBus):
        self.sessions = sessions
        self.bus = bus
        bus.subscribe(ProbeMarkedOffline, self.open_incident)
        bus.subscribe(EscalationFailed, self.escalation_failed)

    async def open_incident(self, event: ProbeMarkedOffline):
        async with self.sessions() as session, session.begin():
            if await already_processed(session, "incident.open", event.event_id):
                return
            incident_id = str(uuid4())
            session.add(Incident(id=incident_id, correlation_id=event.correlation_id,
                                 device_id=event.device_id, status="OPEN"))
            session.add(ProcessedEvent(consumer="incident.open", event_id=event.event_id))
            outgoing = IncidentOpened(correlation_id=event.correlation_id, causation_id=event.event_id,
                                      incident_id=incident_id, device_id=event.device_id)
            store_event(session, outgoing)
        await self.bus.publish(outgoing)

    async def escalation_failed(self, event: EscalationFailed):
        async with self.sessions() as session, session.begin():
            if await already_processed(session, "incident.failure", event.event_id):
                return
            incident = await session.get(Incident, event.incident_id)
            if incident is None:
                raise ValueError(f"Incident {event.incident_id} not found")
            incident.status = "ESCALATION_UNDELIVERED"
            session.add(ProcessedEvent(consumer="incident.failure", event_id=event.event_id))


class NotificationService:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], bus: InProcessEventBus,
                 send: Callable, *, retry_base_seconds: float = 0.1):
        self.sessions = sessions
        self.bus = bus
        self.send = send
        self.retry_base_seconds = retry_base_seconds
        bus.subscribe(IncidentOpened, self.notify)

    async def notify(self, event: IncidentOpened):
        async with self.sessions() as session:
            if await already_processed(session, "notification", event.event_id):
                return
        error = None
        for attempt in range(3):
            try:
                await self.send(event)
                error = None
                break
            except Exception as exc:
                error = exc
                if attempt < 2:
                    await asyncio.sleep(self.retry_base_seconds * (2 ** attempt))
        common = {"correlation_id": event.correlation_id, "causation_id": event.event_id,
                  "incident_id": event.incident_id}
        outgoing = EscalationFailed(**common, reason=str(error)) if error else EscalationNotified(**common)
        async with self.sessions() as session, session.begin():
            if await already_processed(session, "notification", event.event_id):
                return
            session.add(ProcessedEvent(consumer="notification", event_id=event.event_id))
            store_event(session, outgoing)
        await self.bus.publish(outgoing)