# Architecture

## 1. Service boundaries

| Service    | Responsibility | Talks to |
| ---------- | -------------- | -------- |
| **detector** | Opens camera streams, runs YOLO inference, aggregates detections per table ROI, posts batches | backend (outbound REST, `X-API-Key`) |
| **backend**  | Auth, persistence, state machine, cleaning workflow, fan-out of live updates | PostgreSQL, detector (inbound REST), frontend (inbound REST + WS) |
| **frontend** | Renders dashboards, subscribes to live table updates, sends staff actions | backend (REST + WS) |

The detector never talks to the browser. The browser never talks to the detector.
This keeps camera credentials and the YOLO process off the public network and lets
every layer be restarted/scaled independently.

## 2. Detection flow

```
Camera (RTSP / file / webcam)
   │ frames
   ▼
detector/capture  ──► YOLO (PyTorch) ──► per-ROI object counts
                                              │
                          POST /api/v1/detections/batch  (batched every ~1 s)
                                              ▼
                          backend: validate API key → map table → state machine
                                              │
                        ┌─────────────────────┴─────────────────────┐
                        ▼                                           ▼
              persist table + DetectionEvent              WS broadcast "table_update"
                        │                                           ▼
                        ▼                                   admin / staff dashboards
                   PostgreSQL
```

Detection payload (one batch per camera per cycle):

```json
{
  "camera_id": 1,
  "captured_at": "2026-12-07T12:00:00Z",
  "tables": [
    { "table_number": "T-01", "people": 2, "plates": 3, "food": true, "confidence": 0.87 }
  ]
}
```

Only tables visible in the frame are sent; omitted tables keep their current status.

### Live camera feed

The detector also draws the table ROIs, table labels (`T-01`, ...) and every
detection box with class and confidence onto each processed frame. It uploads the
annotated frame as JPEG to `POST /api/v1/cameras/{id}/frame` with the same
`X-API-Key`. When a camera cannot be opened or loses its stream, the detector posts
the error to `/api/v1/cameras/{id}/feed-status`.

The backend keeps only the newest frame per camera in memory and serves it to the
browser at `GET /api/v1/cameras/{id}/frame` (JWT required). The Live view polls this
endpoint and shows the detector's error message when no frame is available. The
browser still never talks to the detector, and camera streams stay off the public
network. In `--mock` mode the detector uploads an SVG placeholder with the same
table labels, so the UI works without a camera.

## 3. Table state machine

Statuses: `OCCUPIED`, `EMPTY`, `DIRTY`, `CLEAN`.

```
                 people > 0
   EMPTY/DIRTY/CLEAN ────────────────► OCCUPIED
                                            │
                           people == 0      │
                     ┌──────────────────────┤
                     ▼                      ▼
            plates>0 or food            nothing in ROI
                     │                      │
                     ▼                      ▼
                  DIRTY                   EMPTY
                     │                      │
     staff "mark cleaned" ─────────────────►│
                     ▼                      │
                  CLEAN ◄────staff confirms─┘
```

Rules (implemented in `backend/app/services/table_state.py`):

1. `people > 0` → `OCCUPIED` (sets `occupied_since` on entry).
2. `people == 0` and (`plates > 0` or `food`) → `DIRTY`, and an open `CleaningTask` is
   requested automatically.
3. `people == 0` and no debris → `EMPTY` (awaiting staff confirmation).
4. `CLEAN` is only ever set by a **staff action** (`POST /tables/{id}/clean` or
   completing a cleaning task). It means "verified ready for the next customer".

This split is deliberate: the model can prove a table *needs* cleaning, but a human
should confirm it *is* clean.

## 4. Real-time channel

`WS /api/v1/ws/tables?token=<JWT>`

Server pushes JSON frames:

```json
{ "type": "table_update", "table": { "id": 3, "table_number": "T-01", "status": "OCCUPIED", "people_count": 2, ... } }
{ "type": "task_update",  "task":  { "id": 8, "table_number": "T-01", "status": "completed", ... } }
{ "type": "snapshot",     "tables": [ ...all tables... ] }
```

A `snapshot` is sent immediately after connect so the client is consistent before
incremental updates arrive. Clients keep a local map keyed by table id; a
`table_update` replaces one entry.

Because FastAPI runs a single asyncio loop per worker, the in-process
`ConnectionManager` is sufficient for one backend instance. To run multiple backend
replicas, replace `app/services/realtime.py` with Redis pub/sub fan-out — the rest of
the code only calls `await manager.broadcast(...)`.

## 5. Data model

- **User** — `role` is `admin` or `staff`, bcrypt-hashed password, JWT auth.
- **Camera** — `source` is anything OpenCV accepts: `0` (webcam), a file path, or an
  `rtsp://` URL. `is_active` lets the detector skip a camera.
- **RestaurantTable** — `table_number` is the join key used by detector config.
  Stores current status, `people_count`, `plate_count`, `food_present`,
  `occupied_since`, `last_detection_at`.
- **DetectionEvent** — append-only audit trail per camera/table, including raw JSON.
- **CleaningTask** — `pending → in_progress → completed` (or `cancelled`), assignment
  to a staff user, timestamps.

## 6. Configurable camera sources

`detector/config/cameras.yaml`:

```yaml
cameras:
  - id: 1
    name: Main Hall CCTV
    source: "rtsp://user:pass@192.168.1.64:554/Streaming/Channels/101"
    fps: 2
    tables:
      T-01: [[0.10, 0.20], [0.45, 0.20], [0.48, 0.75], [0.12, 0.75]]
```

`source` accepts an integer-like string (`"0"` = webcam), a local video path, or an
RTSP/HTTP stream. Coordinates are normalised (0–1) polygons so the same config works
at any resolution; a detection is assigned to a table when the detection's bottom-centre
point falls inside the polygon.

## 7. Security notes

- Detector authenticates with a shared `X-API-Key`, not a user JWT.
- JWT is required for every REST endpoint except `/health`, `/auth/login` and
  `/detections/batch`.
- WebSocket auth uses a query-param token (browsers cannot set headers on WS).
- CORS is restricted to `CORS_ORIGINS`.
- Demo credentials and keys in `.env.example` must be changed before any deployment.
