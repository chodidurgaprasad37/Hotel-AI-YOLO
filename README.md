# Smart Hotel Management System using YOLO & PyTorch

An AI-powered restaurant/hotel management system. Live CCTV footage is analysed by a
YOLO (PyTorch) detector that recognises **people, tables, plates and leftover food**.
Each table is classified as **Occupied**, **Empty**, **Dirty** or **Clean**, and staff
receive cleaning tasks through their dashboard in real time.

## Services

```
┌────────────────────┐   detections (REST + API key)   ┌──────────────────────┐
│  detector/         │ ──────────────────────────────► │  backend/            │
│  PyTorch + YOLO    │                                 │  FastAPI + SQLAlchemy│
│  reads cameras     │                                 │  PostgreSQL          │
└────────────────────┘                                 └──────────┬───────────┘
                                                                  │ WebSocket
                                                                  │ /ws/tables
                                                       ┌──────────▼───────────┐
                                                       │  frontend/           │
                                                       │  React + Vite + TW   │
                                                       │  admin & staff UI    │
                                                       └──────────────────────┘
```

| Folder      | Stack                                          | Port |
| ----------- | ---------------------------------------------- | ---- |
| `backend/`  | FastAPI, SQLAlchemy 2, PostgreSQL, JWT, WebSocket | 8000 |
| `detector/` | Python, PyTorch, Ultralytics YOLO, OpenCV      | —    |
| `frontend/` | React 18, Vite, TypeScript, Tailwind CSS       | 5173 |

The three services are independent processes. See **[docs/architecture.md](docs/architecture.md)**
for the full data flow, table-state machine and API contract, and
**[docs/api.md](docs/api.md)** for the endpoint reference.

## Quick start

### 1. Database

```bash
docker compose up -d db
```

### 2. Backend

```bash
cd backend
python -m venv .venv
source .venv/Scripts/activate     # Windows Git Bash; use .venv/bin/activate on Linux/macOS
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

Tables are created and demo data seeded on first start.

| Role  | Email             | Password   |
| ----- | ----------------- | ---------- |
| Admin | `admin@hotel.ai`  | `admin123` |
| Staff | `staff@hotel.ai`  | `staff123` |

API docs: http://localhost:8000/docs

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173.

### 4. Detector (optional but that's the point)

```bash
cd detector
python -m venv .venv
source .venv/Scripts/activate
pip install -r requirements.txt      # downloads PyTorch + Ultralytics (~2 GB)
cp .env.example .env
python -m detector.main --mock       # no camera / GPU needed
python -m detector.main              # real cameras from config/cameras.yaml
```

`--mock` emits synthetic detections for the seeded tables so the dashboard can be
developed and demoed without hardware. Real mode needs `weights/best.pt` for accurate
plate/food detection — see the note in [detector/README.md](detector/README.md).

## Training the model

The stock COCO weights cannot see plates or leftover food. `docs/training.md` is a
nine-step plan: scope, frame collection, labeling rules, dataset split, training,
evaluation gates, integration, and field tuning.

## Deployment

- **Frontend** → Vercel (static SPA; `frontend/vercel.json` already configures the build)
- **Backend** → Render web service (FastAPI + WebSockets)
- **Database** → Neon PostgreSQL (Render's free database expires after 30 days)
- **Detector** stays on-premise beside the cameras and posts to the public backend

Step-by-step instructions, environment variables and a verification checklist are in
**[docs/deployment.md](docs/deployment.md)**.

> Vercel cannot run the FastAPI backend or the YOLO detector: serverless functions
> don't support long-lived WebSockets or access to your CCTV network.

## Repository layout

```
backend/app/
  api/routes/     auth, tables, cameras, detections, tasks, dashboard, websocket
  core/           settings, password hashing, JWT
  db/             engine, session, base
  models/         User, Camera, RestaurantTable, DetectionEvent, CleaningTask
  schemas/        Pydantic request/response models
  services/       realtime hub, table state machine, seeding

detector/detector/
  main.py         CLI loop over cameras
  inference.py    YOLO wrapper + COCO/custom class mapping
  zones.py        table ROIs per camera
  status.py       per-table object counting -> raw status
  api_client.py   batched POST to backend
  mock.py         synthetic detections

frontend/src/
  api/            REST client + WebSocket hook
  components/     layout, table card, status badge, stats
  pages/          login, admin dashboard, staff board, camera management

docs/
  architecture.md data flow, state machine, WebSocket protocol
  api.md          endpoint reference
  training.md     dataset + YOLO fine-tuning plan
  deployment.md   Vercel + Render + Neon setup
```

## Contributing

New to the project? Read **[CONTRIBUTING.md](CONTRIBUTING.md)** for first-time setup,
the day-to-day dev loop, coding conventions, branch/PR rules and common recipes
(adding endpoints, tables, cameras and status rules).

CI runs on every push and PR: backend lint (Ruff), backend tests on SQLite and
PostgreSQL, detector tests, and the frontend build.

## Roadmap

- [ ] Custom YOLO dataset for `plate` / `leftover_food` classes
- [x] Cleaning history analytics per staff member (`/history`, admin only)
- [ ] Kafka/Redis queue between detector and backend for multi-camera scale
- [ ] Snapshot thumbnails stored in object storage
