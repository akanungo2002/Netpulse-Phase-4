import asyncio
import json
import logging
import random
import traceback
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.sagas.models import SagaDeadLetter, SagaExecution, SagaStepLog
from app.sagas.steps import STEP_NAMES, SagaStepError, SagaSteps

logger = logging.getLogger(__name__)


class TargetOnboardingSaga:
    def __init__(self, sessions: async_sessionmaker[AsyncSession], *, steps=None,
                 retry_base_seconds: float = 0.1):
        self.sessions = sessions
        self.steps = steps or SagaSteps(sessions)
        self.retry_base_seconds = retry_base_seconds

    async def start(self, payload: dict, correlation_id: str | None = None) -> str:
        saga_id = str(uuid4())
        correlation_id = correlation_id or str(uuid4())
        async with self.sessions() as session, session.begin():
            session.add(SagaExecution(saga_id=saga_id, correlation_id=correlation_id,
                                      workflow_type="target_onboarding", status="PENDING",
                                      current_step=0, payload_json=json.dumps(payload)))
        await self._set_status(saga_id, "RUNNING")
        for index, step_name in enumerate(STEP_NAMES):
            try:
                logger.info("saga step", extra={"saga_id": saga_id, "correlation_id": correlation_id,
                                               "step_name": step_name, "direction": "FORWARD"})
                await self.steps.execute(saga_id, index, "FORWARD")
            except Exception as error:
                async with self.sessions() as session:
                    committed = await session.scalar(select(SagaStepLog.id).where(
                        SagaStepLog.idempotency_key == f"{saga_id}:{step_name}:FORWARD"
                    ))
                await self._set_status(saga_id, "COMPENSATING", str(error))
                await self._compensate(saga_id, index if committed is not None else index - 1)
                return saga_id
        return saga_id

    async def _set_status(self, saga_id: str, status: str, error: str | None = None):
        async with self.sessions() as session, session.begin():
            saga = await session.get(SagaExecution, saga_id)
            if saga is None:
                raise SagaStepError(f"Saga {saga_id} not found")
            saga.status = status
            if error is not None:
                saga.error_reason = error

    async def _compensate(self, saga_id: str, start_index: int):
        async with self.sessions() as session:
            saga = await session.get(SagaExecution, saga_id)
            correlation_id = saga.correlation_id
        for index in range(start_index, -1, -1):
            for attempt in range(3):
                try:
                    logger.info("saga step", extra={"saga_id": saga_id, "correlation_id": correlation_id,
                                                   "step_name": STEP_NAMES[index], "direction": "COMPENSATE"})
                    await self.steps.execute(saga_id, index, "COMPENSATE")
                    break
                except Exception:
                    if attempt < 2:
                        await asyncio.sleep(self.retry_base_seconds * (2 ** attempt) * random.uniform(0.5, 1.5))
                        continue
                    async with self.sessions() as session, session.begin():
                        saga = await session.get(SagaExecution, saga_id)
                        saga.status = "COMPENSATION_FAILED"
                        saga.current_step = index
                        session.add(SagaDeadLetter(saga_id=saga_id, step_index=index,
                                                   traceback=traceback.format_exc(),
                                                   payload_json=saga.payload_json))
                        SagaSteps.add_event(session, saga.correlation_id, "SagaInterventionRequired",
                                            {"saga_id": saga_id, "step_index": index, "priority": "high"})
                    return
        await self._set_status(saga_id, "ROLLED_BACK")

    async def resume_failed_compensation(self, saga_id: str):
        async with self.sessions() as session, session.begin():
            saga = await session.get(SagaExecution, saga_id)
            if saga is None or saga.status != "COMPENSATION_FAILED":
                raise SagaStepError("Saga is not awaiting compensation recovery")
            index = saga.current_step
            saga.status = "COMPENSATING"
        await self._compensate(saga_id, index)
        async with self.sessions() as session, session.begin():
            saga = await session.get(SagaExecution, saga_id)
            if saga.status == "ROLLED_BACK":
                letters = (await session.scalars(select(SagaDeadLetter).where(
                    SagaDeadLetter.saga_id == saga_id, SagaDeadLetter.resolved.is_(False)
                ))).all()
                for letter in letters:
                    letter.resolved = True