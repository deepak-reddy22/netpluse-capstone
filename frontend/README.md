# NetPulse frontend

React + TypeScript + Vite dashboard for the NetPulse FastAPI API.

From the repository root, start the backend in one terminal:

```bash
source .venv/bin/activate
uvicorn app.main:app --reload
```

In another terminal:

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). Set
`VITE_API_BASE_URL` in `frontend/.env` if the API is not at
`http://localhost:8000`. Configure allowed browser origins with
`NETPULSE_CORS_ORIGINS` in the root `.env`; separate multiple origins with
commas. The API defaults to allowing `http://localhost:5173`.

The dashboard uses only the existing API contract: device registration and
status updates, device and alert lists, and the health endpoint.
