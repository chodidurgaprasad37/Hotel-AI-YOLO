# API reference

Base URL: `http://localhost:8000/api/v1` — interactive docs at `/docs`.

Authentication is a JWT bearer token from `POST /auth/login` (OAuth2 password form):

```bash
curl -X POST localhost:8000/api/v1/auth/login \
  -d 'username=admin@hotel.ai&password=admin123'
# -> { "access_token": "...", "token_type": "bearer", "user": {...} }
```

The detector uses `X-API-Key` (shared secret) instead of a user token.

## Auth

| Method | Path | Role | Body |
| ------ | ---- | ---- | ---- |
| POST | `/auth/login` | — | form: `username`, `password` |
| GET | `/auth/me` | any | — |

## Tables

| Method | Path | Role | Notes |
| ------ | ---- | ---- | ----- |
| GET | `/tables` | any | `?status=OCCUPIED\|EMPTY\|DIRTY\|CLEAN` |
| POST | `/tables` | admin | `table_number`, `name`, `capacity`, `section`, `camera_id` |
| PATCH | `/tables/{id}` | admin | metadata only, not status |
| POST | `/tables/{id}/clean` | any | staff confirmation → `CLEAN`, closes open tasks |
| POST | `/tables/{id}/request-cleaning` | any | flags `DIRTY`, creates a task if none open |

Status is never set directly through PATCH — it comes from detections or the two
actions above (see `docs/architecture.md` §3).

## Detections (detector service only)

`POST /detections/batch` — header `X-API-Key`.

```json
{
  "camera_id": 1,
  "captured_at": "2026-12-07T12:00:00Z",
  "tables": [
    { "table_number": "T-01", "people": 2, "plates": 3, "food": true, "confidence": 0.87 }
  ]
}
```

Response:

```json
{
  "camera_id": 1,
  "received": 1,
  "updated": 1,
  "results": [
    { "table_number": "T-01", "table_id": 1, "previous_status": "OCCUPIED", "status": "DIRTY" }
  ]
}
```

Unknown `table_number` values are ignored (counted in `received`, not in `updated`).

`GET /detections/recent?limit=50` — audit trail for any signed-in user.

## Cleaning tasks

| Method | Path | Role | Notes |
| ------ | ---- | ---- | ----- |
| GET | `/tasks?only_open=true` | any | staff see unassigned + own tasks |
| PATCH | `/tasks/{id}` | any | `{ "status": "in_progress" \| "completed" \| "cancelled" }` |
| GET | `/tasks/history?days=7&staff_id=&limit=50` | admin | finished tasks + per-staff aggregates |

Starting a task assigns it to the caller. Completing it sets the table to `CLEAN`.

### Cleaning history (admin)

`GET /tasks/history` aggregates tasks closed (`completed` or `cancelled`) inside the
window. `days` accepts 1–90 (default 7), `staff_id` narrows to one user and `limit`
(1–200, default 50) caps the returned task list.

```json
{
  "days": 7,
  "completed": 12,
  "cancelled": 1,
  "avg_duration_seconds": 312.5,
  "staff": [
    { "user_id": 2, "full_name": "Floor Staff", "completed": 12, "cancelled": 1, "avg_duration_seconds": 312.5 }
  ],
  "tasks": [
    { "id": 8, "table_number": "T-01", "status": "completed", "assigned_to_id": 2,
      "assigned_to_name": "Floor Staff", "notes": "Auto-requested by detections",
      "created_at": "2026-12-07T12:00:00Z", "completed_at": "2026-12-07T12:05:00Z",
      "duration_seconds": 240 }
  ]
}
```

`duration_seconds` is measured from `started_at`, falling back to `created_at` when the
task was never started. Tasks with no assignee are grouped under `Unassigned`
(`user_id: null`).

## Cameras

| Method | Path | Role |
| ------ | ---- | ---- |
| GET | `/cameras` | any |
| POST | `/cameras` | admin |
| PATCH | `/cameras/{id}` | admin |
| DELETE | `/cameras/{id}` | admin |
| GET | `/cameras/{id}/frame` | any (logged in) |
| POST | `/cameras/{id}/frame` | detector (`X-API-Key`) |
| POST | `/cameras/{id}/feed-status` | detector (`X-API-Key`) |

### Live camera feed

The detector uploads the newest annotated frame for a camera to
`POST /cameras/{id}/frame` (JPEG, PNG or SVG body, max 2 MB). The Live view polls
`GET /cameras/{id}/frame` once per second and shows the image.

`GET /cameras/{id}/frame` returns an error when no picture is available:

| Status | Detail | Meaning |
| ------ | ------ | ------- |
| 404 | `No live frame yet...` | The detector has not sent a frame for this camera |
| 503 | message from detector | The detector cannot open the camera (retrying) |
| 503 | `Camera feed is stale...` | No frame arrived for 10 seconds |

The detector reports camera reachability to `POST /cameras/{id}/feed-status`:

```json
{ "available": false, "message": "Camera Main Hall CCTV is unavailable — retrying" }
```

Uploading a new frame clears the error state, so the feed recovers on its own.
Frames are kept in backend memory (one per camera); there is no history.

## Dashboard

`GET /dashboard/summary` → counts per status, active cameras, open tasks.

## WebSocket

```
ws://localhost:8000/api/v1/ws/tables?token=<JWT>
```

Server → client frames:

```json
{ "type": "snapshot", "tables": [ { "id": 1, "table_number": "T-01", "status": "CLEAN", ... } ] }
{ "type": "table_update", "table": { ... } }
{ "type": "task_update", "task": { ... } }
```

`snapshot` is sent once after connecting. Clients send nothing; the server closes
idle/dead sockets on ping failure. A malformed or missing token closes with code
`1008`.
