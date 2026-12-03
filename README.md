# Netpulse Device API

A FastAPI modular monolith for device registration and offline alerts.

The monorepo contains the FastAPI application in `backend/` and the React + Vite application in `frontend/`.

## Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Vite serves the frontend at <http://localhost:5173> by default.
Start the backend separately on port 8000. The frontend lists and registers devices,
updates device status, and displays offline alerts. The API does not expose a delete endpoint.
The default in-memory backend loses its data when the server restarts.

## Contract-First Copilot Prompt

Attach the actual schema and route files in Copilot Chat or Edits, for example:

```text
Read #file:backend/app/models.py and #file:backend/app/routes/devices.py.
Create typed device API functions and a React page to list and register devices,
with loading, validation, and error states. Match the existing FastAPI contract.
```

## Backend

Run the following backend commands from the `backend/` directory:

```bash
cd backend
```

## Run in memory

```bash
python -m pip install -r requirements.txt
uvicorn app.main:app --reload
```

The default `REPOSITORY_BACKEND=memory` stores devices and alerts only in process memory.

## Run with MongoDB

Copy `.env.example` to `.env`, start MongoDB locally or configure Atlas, and set:

```env
REPOSITORY_BACKEND=mongo
MONGODB_URI=mongodb://localhost:27017
MONGODB_DB_NAME=netpulse_db
DEVICES_COLLECTION=devices
ALERTS_COLLECTION=alerts
```

Then start the API:

```bash
uvicorn app.main:app --reload
```

Verify collections and indexes:

```bash
python -c "from app.db.mongo import get_db; from app.db.collections import ensure_indexes; db=get_db(); ensure_indexes(db); print(db.list_collection_names()); print(db.devices.index_information())"
```

The `devices.device_id` index is unique and each collection's indexes are created idempotently at startup.

## Run with MySQL

Create the database and set the MySQL credentials in `.env`, then select the SQL repository:

```env
REPOSITORY_BACKEND=mysql
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_DB=netpulse_db
MYSQL_USER=netpulse_user
MYSQL_PASSWORD=change_me
DATABASE_URL=mysql+pymysql://netpulse_user:change_me@localhost:3306/netpulse_db
```

Apply migrations and start the API:

```bash
alembic upgrade head
uvicorn app.main:app --reload
```

Migration verification:

```bash
alembic current
alembic downgrade -1
alembic upgrade head
```

## Test

```bash
python -m pytest -q
```

Swagger is available at <http://127.0.0.1:8000/docs> and the contract at <http://127.0.0.1:8000/openapi.json>.

## Async SQLAlchemy workbook lab

The separate `backend/fastapi_sqlalchemy_lab.py` module implements the async
FastAPI + SQLAlchemy 2.0 exercise from the workbook. Install the backend
requirements first; the lab uses SQLite by default, so it can be run without a
MySQL server:

```bash
cd backend
python -m pip install -r requirements.txt
uvicorn fastapi_sqlalchemy_lab:app --reload
```

The lab creates `netpulse_lab.db` in the current directory and exposes
`POST /devices`, `GET /devices`, and `PATCH /devices/{device_id}/status`.
It also provides an onboarding saga at `POST /sagas/onboarding`, with status and
compensation recovery endpoints. See [presention.md](presention.md) for the
workflow, examples, tests, and lab limitations.
To use MySQL instead, set `DATABASE_URL` to a SQLAlchemy async MySQL URL using
the `mysql+aiomysql` dialect, with credentials, host, port, database name, and
the `utf8mb4` charset, before starting Uvicorn. Keep real credentials in your
environment rather than source control. Run the lab's SQLite integration tests
from `backend/` with:

```bash
python -m pytest -q tests/test_fastapi_sqlalchemy.py
```

For MySQL integration tests, set `TEST_DATABASE_URL` to a dedicated test
database URL before running the same command; the test fixture recreates that
database's lab tables for each test.

## Architecture

- Routes validate HTTP input and translate service exceptions to 404/409 responses.
- Services enforce duplicate, missing-device, and online-to-offline rules.
- Repositories own storage details. `InMemoryDeviceRepository` is used for tests; `MongoDeviceRepository` and `MySqlDeviceRepository` provide persisted alternatives.
- Events create offline alerts through the repository and do not access storage internals.
- Alembic owns MySQL schema setup and evolution; the MongoDB indexes remain independent of SQL migrations.