import json

import pytest
from sqlalchemy import func, select

from app.sagas.models import ProbeSlot, SagaExecution, SagaOutbox, SagaStepLog
from app.sagas.orchestrator import TargetOnboardingSaga
from app.sagas.steps import SagaSteps


@pytest.mark.asyncio
async def test_duplicate_step_does_not_duplicate_effects(sessions):
    saga_id = await TargetOnboardingSaga(sessions).start({"hostname": "edge-01", "ip_address": "10.0.0.2"})
    steps = SagaSteps(sessions)
    first = await steps.execute(saga_id, 1, "FORWARD")
    second = await steps.execute(saga_id, 1, "FORWARD")
    assert first == second
    async with sessions() as session:
        assert await session.scalar(select(func.count(ProbeSlot.id))) == 1
        assert await session.scalar(select(func.count(SagaOutbox.id)).where(
            SagaOutbox.event_type == "ProbeSlotAssigned")) == 1


@pytest.mark.asyncio
async def test_unexecuted_compensation_is_a_no_op(sessions):
    async with sessions() as session, session.begin():
        session.add(SagaExecution(saga_id="test", correlation_id="correlation", workflow_type="test",
                                  status="COMPENSATING", current_step=1, payload_json=json.dumps({})))
    result = await SagaSteps(sessions).execute("test", 1, "COMPENSATE")
    assert result == {"no_op": True}
    async with sessions() as session:
        assert (await session.scalar(select(SagaStepLog))).status == "NO_OP_COMPENSATED"