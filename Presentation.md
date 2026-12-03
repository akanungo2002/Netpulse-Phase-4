# Netpulse: Project Workflow and SQLAlchemy Lab

## 1. Project overview

Netpulse is a device-management application. It lets a user register network
devices, view them, update their status, and see alerts. The project contains:

- A React frontend, which provides the device and alert pages.
- A FastAPI backend, which validates requests and applies business rules.
- Storage implementations for devices and alerts.

The project is a **modular monolith**: the main backend's routes, services,
repositories, and event logic are separate modules, but run in one application.

## 2. Default project workflow

By default, the main API uses an in-memory repository. Its request flow is:

```text
React frontend or API client
    -> FastAPI route validates the request
    -> Device service applies business rules
    -> Repository reads or writes data
    -> Route returns an HTTP response
```

For example:

1. A user registers a device with a name, type, and IPv4 address. The main API
   assigns a device ID if one is not supplied and defaults its status to
   `online`.
2. The service checks that the device ID is not already in use, and the
   repository stores the device.
3. If the device changes from `online` to `offline`, the service creates an
   offline alert. Setting an already-offline device to `offline` again does not
   create another alert.
4. The frontend or an API client can retrieve the devices and alerts.

The default repository keeps data **in process memory**, so data is lost when
the backend restarts. The main API also supports MongoDB and MySQL repositories
when configured. Its MySQL repository already used SQLAlchemy before the lab was
added; Alembic manages the main MySQL schema.

### Main API endpoints

| Endpoint | Purpose |
|---|---|
| `POST /devices` | Register a device; a duplicate device ID returns `409`. |
| `GET /devices` | List devices. |
| `GET /devices/{device_id}` | Get one device; an unknown ID returns `404`. |
| `PATCH /devices/{device_id}/status` | Update status using a JSON body containing `online` or `offline`. |
| `GET /alerts` | List offline alerts. |
| `GET /health` | Check API health. |

## 3. What changed after adding the SQLAlchemy lab?

We added [fastapi_sqlalchemy_lab.py](./backend/fastapi_sqlalchemy_lab.py) as a
**separate FastAPI application** for the workbook. It demonstrates asynchronous
SQLAlchemy operations with a device-to-alert relationship. It does **not**
replace the main API, connect the main API to SQLite, or change the main API's
existing endpoints.

In our demonstration, the main API runs on **port 8000**, and the lab runs on
**port 8001**. The ports are startup choices, not fixed properties of the apps.
The apps use different data models and do not share their device records in
this setup.

SQLAlchemy is a Python library that maps Python classes to relational database
tables and translates operations on those objects into SQL. The lab uses SQLite
by default, storing data in `netpulse_lab.db` in the directory from which it is
started. Unlike the main API's default in-memory data, this file persists across
restarts when the same database file is used.

The lab can instead use MySQL by setting `DATABASE_URL` to an async
`mysql+aiomysql` connection URL and providing a running, configured MySQL
server. SQLite testing does not verify MySQL-specific connectivity or behavior.

## 4. How API behavior differs

These are differences between **two separate apps**, not changes to the main
API's behavior:

| Aspect | Main API: port 8000 | SQLAlchemy lab: port 8001 |
|---|---|---|
| Default storage | In-memory repository | SQLite database file |
| Device identity | String `device_id`, optionally supplied by the user | Auto-generated integer `id` |
| Create input | `name`, `device_type`, `ip_address`, plus optional fields | `hostname` and `ip_address` |
| Duplicate check | Duplicate `device_id` returns `409` | Duplicate `hostname` returns `409` |
| Initial status | `online` | `ACTIVE` |
| Status update | JSON body, e.g. `{"status":"offline"}` | Query parameter, e.g. `?new_status=MAINTENANCE` |
| Alerts | An alert is created on an `online` to `offline` transition and returned by `GET /alerts` | An `INFO` alert is created at registration and a `WARNING` alert on each successful status update; alerts are nested in device responses |
| Other reads | List devices, get one device, and list alerts | List devices with alerts; no separate single-device or alerts endpoint |

The lab accepts a string for `new_status`; it does not restrict it to the main
API's `online` and `offline` values. It adds a warning on every successful
status update, even if the status value is unchanged.

## 5. What the lab file does

1. **Database configuration:** Reads `DATABASE_URL`, defaulting to async
   SQLite, and creates an asynchronous SQLAlchemy engine and session factory.
   MySQL connections use pooling settings such as connection health checks.
2. **Database models:** Maps `DeviceNode` to `device_nodes` and `AlertEvent`
   to `alert_events`. The alert's foreign key links each alert to its device;
   one device can have multiple alerts.
3. **Request and response schemas:** Pydantic validates incoming device data
   and formats responses, including nested alerts.
4. **Application lifecycle:** Creates the lab tables if they do not exist at
   startup and disposes of the engine on shutdown. This is separate from the
   main application's Alembic migrations.
5. **Session dependency:** Gives requests an async database session and rolls
   back on errors.
6. **Endpoints:** Implements the following operations:
   - **POST:** Creates a device and its initial `INFO` alert in one transaction.
     `flush()` obtains the device ID before the alert is inserted. A duplicate
     hostname causes a rollback and a `409` response.
   - **GET:** Returns devices and their alerts. `selectinload` loads the related
     alerts ahead of response serialization, avoiding per-device lazy loads.
   - **PATCH:** Loads the device, changes its status, and adds a `WARNING`
     alert in one transaction. A missing device returns `404`.

A transaction groups related database changes: if an error occurs before
commit, the changes are rolled back instead of leaving a partial operation.
The `async`/`await` database calls allow the server to do other work while
waiting for database I/O.

## 6. Suggested demonstration

From the [backend](./backend/) directory, after installing dependencies from
the [project README](./README.md), start the apps in **separate terminals**:

```bash
.venv/bin/uvicorn app.main:app --port 8000
```

```bash
.venv/bin/uvicorn fastapi_sqlalchemy_lab:app --port 8001
```

Open the main API at <http://127.0.0.1:8000/docs> and the lab at
<http://127.0.0.1:8001/docs>. In the lab:

1. Use `POST /devices` with a **new** hostname and an IP address:

   ```json
   {"hostname": "edge-sw-01", "ip_address": "192.168.10.1"}
   ```

   Show the `201` response, generated ID, `ACTIVE` status, and `INFO` alert.
   If the hostname already exists in the SQLite database, choose a new one.
2. Submit the same payload again and show the `409` duplicate response.
3. Use `PATCH /devices/{device_id}/status` with the returned ID and
   `new_status=MAINTENANCE`. Show the updated status and `WARNING` alert.
4. Use `GET /devices` to show the device and its associated alerts.

The lab integration tests cover creation, duplicate handling, status updates,
listing, and missing devices. Run them from [backend](./backend/) with:

```bash
.venv/bin/python -m pytest -q tests/test_fastapi_sqlalchemy.py
```

## 7. Closing statement

> "Netpulse's main API separates HTTP routes, business rules, and storage. The
> SQLAlchemy lab is a separate application that demonstrates how devices and
> alerts can be stored in relational tables, connected through a relationship,
> and updated safely using transactions. We tested the lab with SQLite; a live
> MySQL server is required to verify its MySQL configuration."
