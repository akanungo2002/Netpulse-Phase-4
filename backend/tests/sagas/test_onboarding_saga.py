import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.sagas.models import AlertRule, ProbeSlot, SagaDeadLetter, SagaExecution, SagaOutbox, SagaStepLog
from app.sagas.orchestrator import TargetOnboardingSaga
from app.sagas.steps import SagaStepError, SagaSteps
from fastapi_sqlalchemy_lab import DeviceNode, app, get_saga_sessions


PAYLOAD = {"hostname": "core-01", "ip_address": "10.0.0.1"}


class FailingSteps(SagaSteps):
    def __init__(self, sessions, compensation_failures=0):
        super().__init__(sessions)
        self.compensation_failures = compensation_failures

    async def execute(self, saga_id, step_index, direction):
        if step_index == 2 and direction == "FORWARD":
            raise SagaStepError("alert service unavailable")
        if step_index == 1 and direction == "COMPENSATE" and self.compensation_failures:
            self.compensation_failures -= 1
            raise SagaStepError("temporary lock")
        return await super().execute(saga_id, step_index, direction)


@pytest.mark.asyncio
async def test_happy_path_and_api(sessions):
    app.dependency_overrides[get_saga_sessions] = lambda: sessions
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post("/sagas/onboarding", json=PAYLOAD)
            assert response.status_code == 201
            assert response.json()["status"] == "COMPLETED"
            assert (await client.get(f"/sagas/onboarding/{response.json()['saga_id']}")).status_code == 200
    finally:
        app.dependency_overrides.pop(get_saga_sessions, None)
    async with sessions() as session:
        assert (await session.scalar(select(DeviceNode))).status == "ACTIVE"
        assert (await session.scalar(select(ProbeSlot))).active
        assert (await session.scalar(select(AlertRule))).enabled


@pytest.mark.asyncio
async def test_failure_compensates_in_reverse_order(sessions):
    saga_id = await TargetOnboardingSaga(sessions, steps=FailingSteps(sessions)).start(PAYLOAD)
    async with sessions() as session:
        assert (await session.get(SagaExecution, saga_id)).status == "ROLLED_BACK"
        assert (await session.scalar(select(DeviceNode))).status == "DEPROVISIONED"
        assert not (await session.scalar(select(ProbeSlot))).active
        logs = (await session.scalars(select(SagaStepLog).where(
            SagaStepLog.direction == "COMPENSATE").order_by(SagaStepLog.id))).all()
        assert [log.step_name for log in logs] == ["assign_probe_slot", "register_node"]


@pytest.mark.asyncio
async def test_timeout_after_commit_compensates_committed_step(sessions):
    class TimeoutAfterCommit(SagaSteps):
        async def execute(self, saga_id, step_index, direction):
            result = await super().execute(saga_id, step_index, direction)
            if step_index == 1 and direction == "FORWARD":
                raise SagaStepError("response lost after commit")
            return result

    saga_id = await TargetOnboardingSaga(sessions, steps=TimeoutAfterCommit(sessions)).start(PAYLOAD)
    async with sessions() as session:
        assert (await session.get(SagaExecution, saga_id)).status == "ROLLED_BACK"
        assert not (await session.scalar(select(ProbeSlot))).active
        logs = (await session.scalars(select(SagaStepLog).where(
            SagaStepLog.direction == "COMPENSATE").order_by(SagaStepLog.id))).all()
        assert [log.step_name for log in logs] == ["assign_probe_slot", "register_node"]


@pytest.mark.asyncio
async def test_transient_compensation_failure_retries(sessions):
    steps = FailingSteps(sessions, compensation_failures=2)
    saga_id = await TargetOnboardingSaga(sessions, steps=steps, retry_base_seconds=0).start(PAYLOAD)
    async with sessions() as session:
        assert (await session.get(SagaExecution, saga_id)).status == "ROLLED_BACK"
        assert steps.compensation_failures == 0


@pytest.mark.asyncio
async def test_dead_letter_and_recovery(sessions):
    steps = FailingSteps(sessions, compensation_failures=3)
    orchestrator = TargetOnboardingSaga(sessions, steps=steps, retry_base_seconds=0)
    saga_id = await orchestrator.start(PAYLOAD)
    async with sessions() as session:
        assert (await session.get(SagaExecution, saga_id)).status == "COMPENSATION_FAILED"
        letter = await session.scalar(select(SagaDeadLetter))
        assert letter.step_index == 1 and "temporary lock" in letter.traceback
        assert (await session.scalar(select(SagaOutbox).where(
            SagaOutbox.event_type == "SagaInterventionRequired"))) is not None
    await orchestrator.resume_failed_compensation(saga_id)
    async with sessions() as session:
        assert (await session.get(SagaExecution, saga_id)).status == "ROLLED_BACK"
        assert (await session.scalar(select(SagaDeadLetter))).resolved
        assert not (await session.scalar(select(ProbeSlot))).active
        assert (await session.scalar(select(DeviceNode))).status == "DEPROVISIONED"