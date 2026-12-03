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

## 4. Earlier limitations and what the lab demonstrates

These are limitations of the **default in-memory workflow** or areas the
workbook asked us to explore. They were not necessarily defects in the main
API: persistent MongoDB and MySQL options already existed there.

| Earlier limitation or learning need | What the lab provides |
|---|---|
| Default in-memory data is lost when the main backend restarts. | SQLite stores lab data in a file, so it remains when the lab restarts using the same file. This does not change the main API's default storage. |
| The default workflow does not demonstrate relational tables and foreign keys. | Separate device and alert tables demonstrate a one-to-many relationship using a device foreign key. |
| Device creation and an initial alert were not an operation in the main API. | The lab creates the device and its onboarding alert in one transaction, so an error rolls both changes back. |
| Duplicate protection in the main API is based on device ID, not hostname. | A database uniqueness constraint rejects duplicate lab hostnames, producing a `409` response. |
| The main API's MySQL repository uses SQLAlchemy, but the new workbook specifically calls for async operations. | The lab demonstrates async sessions, `async`/`await`, and eager loading of related alerts. |

We also corrected an issue in the workbook's example: after a status update,
the response could omit the newly created alert because the alert list had
already been loaded. The lab adds the alert to the loaded relationship, so the
response includes it.

**Remaining limitations:** The lab is a learning application, not a replacement
for the main API. Its status parameter is not limited to specific values, and
its IP address field checks length but does not validate the address format.
The lab's MySQL connection has not been verified against a live server.

## 5. How API behavior differs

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

## 6. What the lab file does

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

## 7. Suggested demonstration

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

## 8. Exact request workflows

The following diagrams show the two applications in the demonstrated setup.
The frontend defaults to the main API on port 8000; Swagger or `curl` can call
either API. The frontend is designed for the main API's contract, not the lab's.

### Main API: register and update a device

```text
Frontend / Swagger / curl
            |
            | POST /devices: name, device_type, ip_address, ...
            v
FastAPI route + Pydantic validation
            |
            v
Device service: generate ID if needed; check for duplicate ID
       |                         |
  Duplicate ID                 New ID
       |                         |
       v                         v
   409 Conflict          Configured repository saves device
                                 |
                                 v
                         201 + device response

Frontend / Swagger / curl
            |
            | PATCH /devices/{device_id}/status
            | JSON: {"status": "offline"}
            v
FastAPI route + Pydantic validation
            |
            v
Device service: look up device and update status
       |                         |
  Not found                    Found
       |                         |
       v                         v
   404 Not Found       Was the change online -> offline?
                          |                 |
                         Yes                No
                          |                 |
                          v                 |
                Create and save alert       |
                          |                 |
                          +--------+--------+
                                   v
                          200 + device response
                                   |
               GET /alerts reads saved alerts separately
```

By default, the configured repository is in memory. MongoDB or MySQL can be
selected instead; the diagram does not imply that the main API's status update
and alert creation are a single database transaction.

### SQLAlchemy lab: create, update, and list

```text
Swagger / curl
      |
      | POST /devices: hostname, ip_address
      v
FastAPI validates request and supplies an async database session
      |
      v
BEGIN transaction
      |
      +--> Add DeviceNode and flush to obtain its integer ID
      |        |
      |        +--> Duplicate hostname: rollback -> 409 Conflict
      |
      +--> Add linked INFO AlertEvent
      |
      v
COMMIT device + alert together
      |
      v
Reload device with alerts -> 201 + device and nested alerts

Swagger / curl
      |
      | PATCH /devices/{id}/status?new_status=MAINTENANCE
      v
BEGIN transaction -> load device and its alerts
      |                         |
  Not found                    Found
      |                         |
      v                         v
 rollback -> 404       Set status + append WARNING alert
                                |
                                v
                       COMMIT both changes
                                |
                                v
                    200 + device and nested alerts

GET /devices -> SELECT devices + eager-load alerts -> 200 + device list
```

Both lab tables are stored in the same configured database: SQLite by default,
or MySQL when explicitly configured. The `selectinload` step loads alerts for
the selected devices before the response is serialized.

## 9. Closing statement

> "Netpulse's main API separates HTTP routes, business rules, and storage. The
> SQLAlchemy lab is a separate application that demonstrates how devices and
> alerts can be stored in relational tables, connected through a relationship,
> and updated safely using transactions. We tested the lab with SQLite; a live
> MySQL server is required to verify its MySQL configuration."

## 10. Key points: what we did

1. Kept the existing Netpulse API unchanged and added a separate FastAPI
   SQLAlchemy lab.
2. Used SQLite by default so the lab can persist data without a MySQL server.
3. Defined device and alert tables with a one-to-many relationship.
4. Used asynchronous SQLAlchemy sessions and database operations.
5. Created devices and their initial alerts together in a transaction.
6. Prevented duplicate hostnames and returned `409 Conflict`.
7. Added status updates that create warning alerts, and ensured the new alert
   appears in the response.
8. Loaded devices with their alerts and returned `404` for missing devices.
9. Added integration tests and verified the SQLite lab; live MySQL testing
   remains to be done.
