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
- **Repository** owns in-memory device and alert storage behind repository methods.
- **Events** creates and records an offline alert through the repository.

These modules run together in one FastAPI application and one deployable process, so this is a modular monolith rather than a set of independently deployed services.

## Swagger UI Note

The six operations were verified from the live `/openapi.json` document. In this environment `/docs` could not initialize its Swagger renderer because external JavaScript CDN resources timed out; the API and OpenAPI document were reachable directly.
