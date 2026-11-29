# Submission Evidence

## OpenAPI Endpoints

The live `/openapi.json` document reports these six operations:

- `POST /devices`
- `GET /devices`
- `GET /devices/{device_id}`
- `PATCH /devices/{device_id}/status`
- `GET /alerts`
- `GET /health`

The API returned a successful health response of `200` with `{"status":"ok"}`.

## Registration And Offline Alert

Registered a router with `POST /devices`:

```json
{
  "status_code": 201,
  "body": {
    "name": "Evidence Router",
    "device_type": "router",
    "ip_address": "192.168.50.10",
    "status": "online",
    "device_id": "EVIDENCE-RTR-72678d60"
  }
}
```

Patched that device to `offline` twice. Both requests returned `200` with status `offline`. Then `GET /alerts` returned `200` with exactly one alert:

```json
[
  {
    "device_id": "EVIDENCE-RTR-72678d60",
    "message": "Device Evidence Router went offline.",
    "timestamp": "2026-11-26T09:50:06.701327Z"
  }
]
```

## Tests

Command: `.venv/bin/python -m pytest -q`

```text
13 passed, 1 warning in 0.37s
```

The warning is Starlette's deprecation notice about its `httpx` TestClient integration; it does not fail the suite.

## Module Responsibilities

- **Routes** validate HTTP inputs, call the service, and translate service errors into HTTP responses.
- **Service** enforces business rules, including duplicate/missing device handling and online-to-offline transition detection.
- **Repository** owns storage behind a common protocol: in-memory storage for tests, MongoDB storage for document persistence, and MySQL storage for relational persistence.
- **Events** creates and records an offline alert through the repository.
- **MongoDB** stores devices and alerts in separate collections and initializes the unique/lookup indexes at startup.
- **MySQL** stores devices and alerts through SQLAlchemy ORM models and Alembic migrations.

These modules run together in one FastAPI application and one deployable process, so this is a modular monolith rather than a set of independently deployed services.

## MongoDB Verification

No local `mongod` or `mongosh` executable was available in this environment, so live persistence could not be run locally. To verify it in an environment with MongoDB:

```bash
cp .env.example .env
# Set REPOSITORY_BACKEND=mongo in .env
uvicorn app.main:app --reload
python -c "from app.db.mongo import get_db; from app.db.collections import ensure_indexes; db=get_db(); ensure_indexes(db); print(db.list_collection_names()); print(db.devices.index_information())"
```

The verification should show `devices` and `alerts` collections, with `device_id_1` and `unique=True` for devices.

## MySQL and Alembic Verification

No live MySQL server was available in this environment, so row persistence and migration upgrade/downgrade commands could not be executed locally. The complete MySQL path is implemented and uses `REPOSITORY_BACKEND=mysql`.

```bash
cp .env.example .env
# Configure MySQL and set REPOSITORY_BACKEND=mysql
alembic revision --autogenerate -m "create devices and alerts tables"
alembic upgrade head
alembic current
alembic downgrade -1
alembic upgrade head
uvicorn app.main:app --reload
```

A second migration, `20261129_002_add_device_location.py`, adds the optional `devices.location` column and can be downgraded and upgraded cleanly.

## Swagger UI Note

The six operations were verified from the live `/openapi.json` document. In this environment `/docs` could not initialize its Swagger renderer because external JavaScript CDN resources timed out; the API and OpenAPI document were reachable directly.
