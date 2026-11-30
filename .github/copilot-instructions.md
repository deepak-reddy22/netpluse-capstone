# NetPulse Project Guidance

## Architecture

- Backend: FastAPI in the repository root, under `app/`; development server is `http://localhost:8000`.
- Frontend: React + TypeScript + Vite under `frontend/`; development server is `http://localhost:5173`.
- Keep API calls in `frontend/src/api/` and use `VITE_API_BASE_URL` from `frontend/.env`.
- Match frontend request and response types to the Pydantic models in `app/models.py`.
- The existing API supports device registration, listing, status updates, health checks, and alert listing. Do not invent unsupported API operations.
- Preserve the memory, MySQL, and MongoDB repository backends and their shared service contract. SQL status and alert writes share a transaction; MongoDB writes do not.

## Frontend conventions

- Use functional React components and hooks.
- Give each API flow explicit loading, success, and error states.
- Do not hardcode the backend URL in UI components.
- Keep secrets and local `.env` files out of Git; update the relevant `.env.example` when adding variables.
- Validate API behavior against the FastAPI OpenAPI schema at `/openapi.json` or Swagger UI at `/docs`.

## Delivery

- Keep changes focused and use atomic commits after a working feature slice.
- Run `npm run build` in `frontend/` and `python -m pytest -q` from the repository root before release.
