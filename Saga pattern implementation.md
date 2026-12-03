# NetPulse Saga Patterns

## 1. Why a Saga?

A saga coordinates a workflow made up of separately committed transactions.
When a later step fails, compensating actions semantically undo earlier steps in
reverse order. Unlike a database rollback, compensation is itself a new operation
and can fail or need retrying. Other observers may see intermediate state.

This lab extends the separate async SQLAlchemy application, not the main NetPulse
API. It uses SQLite by default and is implemented on the existing feature branch.

## 2. Onboarding: Orchestration

The `TargetOnboardingSaga` directs three local transactions:

1. Register a device as `PROVISIONING`.
2. Reserve a probe slot for its IP address.
3. Enable an offline alert rule and mark the device `ACTIVE`.

Each step commits before the next begins. If a later step fails, the orchestrator
disables a committed rule, releases a committed slot, and marks the device
`DEPROVISIONED`, in reverse order. The device is retained for audit rather than
deleted. A committed step is still compensated if its response is lost.

The saga record stores its ID, correlation ID, status, progress, input, and error.
Step records show the forward and compensation outcomes. Status transitions are
`PENDING` -> `RUNNING` -> `COMPLETED`, or `COMPENSATING` -> `ROLLED_BACK` after
a failure. Exhausted compensation retries lead to `COMPENSATION_FAILED`.

## 3. Idempotency and Outbox

Every step uses the key `{saga_id}:{step_name}:{direction}`. Its business change,
step result, and outbox event are committed together in one SQLAlchemy
transaction. Repeating a completed step returns its stored result without another
allocation or event. Compensating a missing reservation records
`NO_OP_COMPENSATED`.

The outbox stores `StepCompleted`, `StepCompensated`, `ProbeSlotAssigned`, and
`SagaInterventionRequired` events. It demonstrates atomic event recording; it
does not yet deliver events to a broker.

## 4. Choreography: Offline Escalation

The independent in-process subscribers use typed event envelopes:

```text
ProbeMarkedOffline -> IncidentOpened -> EscalationNotified
                                    -> EscalationFailed -> incident marked
                                       ESCALATION_UNDELIVERED
```

The incident service opens a ticket record; the notification service calls an
injected async sender and retries up to three times. Failure produces an event
that the incident service handles as a compensation. Downstream events retain
the correlation ID and point their causation ID to the preceding event. Consumer
records ignore repeated deliveries of the same event ID.

## 5. Compensation Recovery

The orchestrator retries each failed compensation up to three times with bounded
exponential backoff and jitter. If all attempts fail, it records the failed step,
input, and traceback in a dead letter and records a high-priority intervention
event. After the underlying issue is fixed, an operator can call the resume
endpoint; compensation restarts at the failed step and continues in reverse order.
Resolved dead letters remain available for audit.

## 6. Run and Demonstrate

From the repository's `backend` directory, install `requirements.txt` and run:

```bash
uvicorn fastapi_sqlalchemy_lab:app --reload --port 8001
```

The default database is `sqlite+aiosqlite:///./netpulse_lab.db` relative to the
working directory. The lab creates its tables at startup. Existing lab endpoints
are unchanged. Swagger is at `http://127.0.0.1:8001/docs`.

Create a saga:

```bash
curl -X POST http://127.0.0.1:8001/sagas/onboarding \
  -H 'Content-Type: application/json' \
  -d '{"hostname":"edge-01","ip_address":"10.0.0.1","offline_threshold":3}'
```

The response contains the saga ID, correlation ID, status, progress, and any
error. Read it with `GET /sagas/onboarding/{saga_id}`. After resolving a failed
compensation, call `POST /sagas/onboarding/{saga_id}/resume`. A repeated hostname
will produce a rolled-back saga with an error in its response.

Run the workbook checks and existing lab tests:

```bash
python -m pytest -q tests/sagas tests/test_fastapi_sqlalchemy.py
```

The tests cover successful onboarding, reverse compensation, a timeout after
commit, duplicate steps, no-op compensation, transient and persistent failures,
dead-letter recovery, and success/failure choreography with trace propagation.

## 7. Files and Boundaries

- `backend/app/sagas/models.py`: SQLAlchemy saga, resource, outbox, dead-letter,
  incident, and consumer records.
- `backend/app/sagas/steps.py`: transactional steps and compensations.
- `backend/app/sagas/orchestrator.py`: execution, retries, and operator recovery.
- `backend/app/sagas/choreography.py`: typed events and in-process subscribers.
- `backend/fastapi_sqlalchemy_lab.py`: schema initialization and saga endpoints.
- `backend/tests/sagas/`: isolated SQLite workflow tests.

This is an instructional single-process implementation: probe reservations and
alert rules are database records, not real network provisioning; notification
delivery is an injected callable, not a configured email or webhook provider.
The choreography is not wired to the main API's offline alerts. The in-process
bus does not automatically replay the outbox, and notification side effects are
not exactly-once across crashes or concurrent deliveries. Process crashes can
leave a running saga or an undelivered outbox event requiring manual attention;
there is no background recovery worker, broker, distributed lock, authentication,
or production migration for these lab tables. SQLite tests do not establish
MySQL behavior. Add those facilities before treating this as a distributed
production workflow.
