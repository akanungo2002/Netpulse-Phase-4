import pytest
from sqlalchemy import func, select

from app.sagas.choreography import (EscalationFailed, EscalationNotified, IncidentOpened,
                                    IncidentService, InProcessEventBus, NotificationService,
                                    ProbeMarkedOffline)
from app.sagas.models import Incident, ProcessedEvent, SagaOutbox


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_escalation_flow_and_duplicate_failure(sessions, fail):
    bus = InProcessEventBus()
    IncidentService(sessions, bus)
    attempts = []

    async def send(event):
        attempts.append(event.event_id)
        if fail:
            raise RuntimeError("webhook unavailable")

    NotificationService(sessions, bus, send, retry_base_seconds=0)
    offline = ProbeMarkedOffline(correlation_id="trace-1", device_id=1)
    await bus.publish(offline)
    assert len(bus.published) == 3
    assert all(event.correlation_id == offline.correlation_id for event in bus.published)
    assert isinstance(bus.published[1], IncidentOpened)
    assert bus.published[1].causation_id == offline.event_id
    assert bus.published[2].causation_id == bus.published[1].event_id
    assert isinstance(bus.published[2], EscalationFailed if fail else EscalationNotified)
    assert len(attempts) == (3 if fail else 1)
    if fail:
        await bus.publish(bus.published[2])
    async with sessions() as session:
        assert (await session.scalar(select(Incident))).status == ("ESCALATION_UNDELIVERED" if fail else "OPEN")
        assert await session.scalar(select(func.count(SagaOutbox.id))) == 2
        assert await session.scalar(select(func.count(ProcessedEvent.id)).where(
            ProcessedEvent.consumer == "incident.failure")) == (1 if fail else 0)