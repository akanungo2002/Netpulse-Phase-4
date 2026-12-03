import json
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.sagas.models import AlertRule, ProbeSlot, SagaExecution, SagaOutbox, SagaStepLog
from fastapi_sqlalchemy_lab import DeviceNode


class SagaStepError(Exception):
    pass


STEP_NAMES = ("register_node", "assign_probe_slot", "enable_alert_rule")


class SagaSteps:
    def __init__(self, sessions: async_sessionmaker[AsyncSession]):
        self.sessions = sessions

    async def execute(self, saga_id: str, step_index: int, direction: str) -> dict:
        if direction not in ("FORWARD", "COMPENSATE") or not 0 <= step_index < len(STEP_NAMES):
            raise ValueError("Invalid saga step or direction")
        step_name = STEP_NAMES[step_index]
        key = f"{saga_id}:{step_name}:{direction}"
        try:
            async with self.sessions() as session, session.begin():
                previous = await session.scalar(
                    select(SagaStepLog).where(SagaStepLog.idempotency_key == key)
                )
                if previous is not None:
                    return json.loads(previous.result_json)
                saga = await session.get(SagaExecution, saga_id)
                if saga is None:
                    raise SagaStepError(f"Saga {saga_id} not found")
                payload = json.loads(saga.payload_json)
                result = await self._apply(session, saga, payload, step_index, direction)
                result_json = json.dumps(result)
                step_status = "NO_OP_COMPENSATED" if result.get("no_op") else "SUCCEEDED"
                session.add(SagaStepLog(saga_id=saga_id, step_name=step_name,
                                        direction=direction, status=step_status,
                                        idempotency_key=key, result_json=result_json))
                saga.current_step = step_index + 1 if direction == "FORWARD" else step_index - 1
                if direction == "FORWARD" and step_index == len(STEP_NAMES) - 1:
                    saga.status = "COMPLETED"
                event_type = "StepCompleted" if direction == "FORWARD" else "StepCompensated"
                self.add_event(session, saga.correlation_id, event_type,
                               {"saga_id": saga_id, "step_name": step_name, "result": result})
                if step_name == "assign_probe_slot" and direction == "FORWARD":
                    self.add_event(session, saga.correlation_id, "ProbeSlotAssigned",
                                   {"saga_id": saga_id, **result})
                return result
        except IntegrityError:
            async with self.sessions() as session:
                previous = await session.scalar(
                    select(SagaStepLog).where(SagaStepLog.idempotency_key == key)
                )
                if previous is not None:
                    return json.loads(previous.result_json)
            raise

    @staticmethod
    def add_event(session: AsyncSession, correlation_id: str, event_type: str, payload: dict):
        session.add(SagaOutbox(event_id=str(uuid4()), correlation_id=correlation_id,
                               event_type=event_type, payload_json=json.dumps(payload)))

    async def _apply(self, session, saga, payload, step_index, direction):
        if step_index == 0 and direction == "FORWARD":
            node = DeviceNode(hostname=payload["hostname"], ip_address=payload["ip_address"],
                              status="PROVISIONING")
            session.add(node)
            await session.flush()
            return {"device_id": node.id}

        registration = await session.scalar(select(SagaStepLog).where(
            SagaStepLog.idempotency_key == f"{saga.saga_id}:register_node:FORWARD"
        ))
        device_id = json.loads(registration.result_json)["device_id"] if registration else None
        node = await session.get(DeviceNode, device_id) if device_id else None

        if direction == "COMPENSATE":
            if step_index == 0:
                if node is None or node.status == "DEPROVISIONED":
                    return {"no_op": True}
                node.status = "DEPROVISIONED"
            elif step_index == 1:
                slot = await session.scalar(select(ProbeSlot).where(ProbeSlot.saga_id == saga.saga_id))
                if slot is None or not slot.active:
                    return {"no_op": True}
                slot.active = False
            else:
                rule = await session.scalar(select(AlertRule).where(AlertRule.saga_id == saga.saga_id))
                if rule is None or not rule.enabled:
                    return {"no_op": True}
                rule.enabled = False
            return {"device_id": device_id}

        if node is None:
            raise SagaStepError("Node registration is missing")
        if step_index == 1:
            session.add(ProbeSlot(saga_id=saga.saga_id, device_id=device_id,
                                  ip_address=payload["ip_address"]))
        else:
            session.add(AlertRule(saga_id=saga.saga_id, device_id=device_id,
                                  offline_threshold=payload.get("offline_threshold", 3)))
            node.status = "ACTIVE"
        return {"device_id": device_id}