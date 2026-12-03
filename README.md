# NetPulse

Current full-stack release version: `1.1.0` (see [VERSION](VERSION)).

NetPulse is a small FastAPI modular monolith for registering network devices and
recording an alert when a device changes from online to offline. It simulates
monitoring state only; it does not ping devices. By default, data live in memory
and are cleared on restart. Select MySQL or MongoDB for persistent devices and
alerts.

## Quick start (no database required)

Open the project folder in VS Code and select **Terminal > New Terminal**.
On Linux or macOS, run these commands once from the folder containing
`requirements.txt`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

On Windows PowerShell, use `py -m venv .venv` and `.\.venv\Scripts\Activate.ps1`
for the first two commands. Once the environment is active, start the API:

```bash
python -m uvicorn app.main:app --reload
```

Open the [health check](http://127.0.0.1:8000/health). If the server is running,
you'll see `{"status":"ok"}`. To send requests from your browser, open
[Swagger UI](http://127.0.0.1:8000/docs), expand an endpoint, and select
**Try it out**. FastAPI generates the [OpenAPI schema](http://127.0.0.1:8000/openapi.json)
from the routes and models.

Keep the terminal open while using the API. Press **Ctrl+C** to stop it.
Next time, activate the existing environment and run the start command again.

## API reference

| Method | Path | Result |
| --- | --- | --- |
| POST | `/devices` | Register a device (`201`; `409` if its ID already exists). |
| GET | `/devices` | List registered devices. |
| GET | `/devices/{device_id}` | Get one device (`404` if not found). |
| PATCH | `/devices/{device_id}/status` | Update the device status (`404` if not found). |
| GET | `/alerts` | List recorded offline alerts. |
| GET | `/health` | Check that the API is responding. |

## Try the offline alert flow

1. In `POST /devices`, register:

   ```json
   {
     "device_id": "RTR-101",
     "name": "Branch Router",
     "device_type": "router",
     "ip_address": "192.168.10.1",
     "status": "online"
   }
   ```

2. Call `PATCH /devices/RTR-101/status` with `{"status": "offline"}` twice.
3. Call `GET /alerts`. There should be exactly one alert for `RTR-101`.
4. Registering `RTR-101` again returns HTTP 409. Invalid IPv4 addresses or
   unsupported device types/statuses return HTTP 422.

## Architecture

- **Routes** (`app/routes/devices.py`) define the HTTP API and translate service
  errors into HTTP status codes.
- **Service** (`app/services/device_service.py`) owns device rules, including
  duplicate/missing-device handling and detecting online-to-offline transitions.
- **Repositories** implement a shared interface for reading and writing devices
  and alerts. The SQL repository returns API models, not ORM objects.
- **Events** (`app/events.py`) creates and records an offline alert through the
  repository interface.

The app is one deployable modular monolith: these layers are organized within
one application and process. The route dependencies select a repository without
changing the service's alert rule. In SQL mode each request uses one transaction,
so the status change and its alert commit or roll back together.

MongoDB uses the same service and repository interface. Device and alert writes
are separate operations in MongoDB: unlike SQL mode, a failed alert write cannot
roll back a status change, and simultaneous status updates can generate duplicate
alerts. Use MySQL when atomic transitions are required.

## Run the React dashboard

The React + TypeScript + Vite frontend lives in `frontend/`. It provides a
device inventory, device registration and status controls, health status, and
an alert history view using the API contract above.

1. Start the API using the quick-start instructions above.
2. In a second terminal:

   ```bash
   cd frontend
   npm install
   cp .env.example .env
   npm run dev
   ```

3. Open [http://localhost:5173](http://localhost:5173).

The frontend reads `VITE_API_BASE_URL` from `frontend/.env`, defaulting to
`http://localhost:8000`. The API allows `http://localhost:5173` by default.
Set `NETPULSE_CORS_ORIGINS` in the root `.env` to a comma-separated list when
using another frontend origin. Never commit either `.env` file.

## Run with MySQL

1. Create a dedicated MySQL database (`netpulse_db`) and grant a dedicated
   account permission to manage tables and data in that database only.
2. Copy `.env.example` to `.env`. Set the host, port, database, username and
   password locally. Leave `NETPULSE_BACKEND=mysql`. Alternatively, set
   `DATABASE_URL` to a `mysql+pymysql://` connection URL.
3. From the project root with the virtual environment active, run:

   ```bash
   alembic upgrade head
   alembic current
   alembic history
   uvicorn app.main:app --reload
   ```

4. Try the offline alert flow above, restart Uvicorn, then check `GET /devices`
   and `GET /alerts` again. The rows should still be present.

The two included revisions create `devices` and `alerts`, then add nullable
`devices.location`. Do not regenerate them during setup. For a future model
change, run `alembic revision --autogenerate -m "describe change"` and review
the generated operations. On a **disposable lab database**, test the second
revision with `alembic downgrade -1`, then `alembic upgrade head`; downgrading
discards any values in the location column.

## Run with MongoDB

1. Start a MongoDB server and create a database user with access to the chosen
   database. Local development can use a server at `mongodb://localhost:27017`.
2. Copy `.env.example` to `.env` if needed. Set `NETPULSE_BACKEND=mongodb`,
   `MONGODB_URI`, `MONGODB_DB_NAME`, `DEVICES_COLLECTION`, and
   `ALERTS_COLLECTION`. Keep credentials in the local `.env`, not Git.
3. Install dependencies, then initialize and inspect the collections and indexes:

   ```bash
   python -m pip install -r requirements.txt
   python -m app.db.init_mongo
   ```

   The command creates a unique index on `devices.device_id` and indexes on
   `alerts.device_id` and `alerts.timestamp`. It can safely be run again.
   The API also ensures these indexes at startup and fails to start if MongoDB
   is unreachable or existing data violates the unique index.
4. Start `uvicorn app.main:app --reload`, run the offline alert flow, restart the
   API, and check `GET /devices` and `GET /alerts` to verify persistence.

Existing device documents without a `location` field remain readable; a
`location` field may be stored in MongoDB but is not exposed by the current API.
MongoDB writes status and alerts separately and does not provide the MySQL
transaction guarantees described above.

## Tests

Run the tests from the project root. SQL repository and migration tests use a
temporary SQLite database; MongoDB repository tests use an in-memory mock.
Neither substitutes for verifying against a running MySQL or MongoDB server:

```bash
python -m pytest -q
```

Build and lint the frontend from `frontend/`:

```bash
npm run build
npm run lint
```

## Standalone saga lab

The exercises in `app/sagas/` demonstrate orchestration, compensations,
idempotent step receipts, a transactional outbox, and event choreography.
They are deliberately separate from the main API and its memory, MySQL and
MongoDB repositories. The lab records **simulated** nodes, probe slots and
alert rules in its own tables; it does not provision real devices or send
notifications. It does not change devices shown in the React dashboard.

From the repository root, activate the project virtual environment and run:

```bash
python -m app.sagas init
python -m app.sagas start RTR-101 192.168.10.1 --offline-threshold 3
# Copy the saga_id printed by start:
python -m app.sagas status <saga_id>
```

By default the lab persists to `netpulse_sagas.db` in the current directory.
For another SQLite database or a dedicated MySQL database, specify
`--database-url` **before** the command every time, for example
`python -m app.sagas --database-url sqlite:///./my-lab.db init`. Initialize a
dedicated database before using it. The lab uses `create_all`, not Alembic
migrations; it is intended for learning rather than production schema upgrades.
Do not put database credentials in source control or shell history.

Each successful step commits its simulated change, idempotency receipt, step
log and outbox event together. If a later step fails, completed steps are
compensated in reverse order. After three failed compensation attempts, the
lab records a dead letter and an intervention event. Once the underlying
problem is fixed, run `python -m app.sagas resume <saga_id>` to continue
compensation. Use `continue <saga_id>` to resume a workflow interrupted during
forward execution. Inspect the `saga_dead_letters` and `saga_outbox` tables
for diagnostics; tracebacks can contain sensitive data.

`app.sagas.outbox.publish_pending` is a single-worker, at-least-once publisher
hook: provide a publisher callback and deduplicate downstream by the supplied
event key. No background publisher is started automatically. The choreography
example uses an in-process bus, in-memory incident state and an injected
notification callback; it is not connected to the existing alert pipeline,
and its deduplication state does not survive process restarts. Its
`NotificationError` triggers up to three attempts and then a compensating
event. The lab assumes one worker per saga and is not a distributed lock,
durable broker, real probe allocator or production notification service.

Run the exercises' automated checks with:

```bash
python -m pytest tests/sagas -q
```

## Versioning and releases

`VERSION` is the release source of truth; keep the version in
`frontend/package.json` synchronized. The backend baseline is tagged
`v1.0.0-backend`. After reviewing and committing a complete full-stack release,
create an annotated tag and push the branch and tags:

```bash
git tag -a v1.1.0 -m "Release v1.1.0: NetPulse full-stack dashboard"
git push origin main --tags
```

Use semantic versioning: PATCH for compatible fixes, MINOR for compatible
features, and MAJOR for breaking API changes. Commit version metadata and the
release implementation before creating the release tag.
