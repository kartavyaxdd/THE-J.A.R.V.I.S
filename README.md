# J.A.R.V.I.S

Just A Rather Very Intelligent System: a local-first AI assistant with a FastAPI backend, voice features, memory, automation, Telegram integration, and multiple frontend/mobile surfaces.

## Canonical Areas

- `app/`: main FastAPI backend, services, tools, models, and API routes.
- `new frontend/`: current React SPA that the backend serves from `/` after build.
- `desktop/`: native Electron desktop shell that embeds the React frontend and manages a local FastAPI backend service.
- `android/`: canonical Android client built with Capacitor plus a generated native Android shell.
- `database/`: local persistence.
- `tests/`: backend and browser-agent tests.
- `docs/`: project docs, structure notes, reference material, and assets.
- `scripts/`: utility scripts and local diagnostics.
- `runtime/`: local logs and other disposable runtime output.
- `archive/`: legacy code retained for reference but not used by the active runtime.

Detailed layout notes live in `docs/PROJECT_STRUCTURE.md`.

## Frontend Status

This repo currently contains more than one web UI track:

- `new frontend/`: canonical web app, referenced by `app/main.py` and `start.ps1`.
- `frontend/`: legacy/generated UI track.
- `android/`: canonical Capacitor Android app with the Tier 6 call surface.

Archived or prototype material has been moved out of the hot path:

- `archive/legacy/android-jarvis-client/`: legacy native Android client kept only for reference.
- `docs/prototypes/`: isolated UI prototypes that are not part of the active builds.
- `runtime/bin/`: local tunnel binaries such as `ngrok.exe` or `cloudflared.exe`.
- `runtime/logs/`: disposable local logs.

## Core Capabilities

- Chat plus tool use
- Document ingestion and summarization
- Voice mode with STT and TTS
- Telegram interaction
- Proactive reminders and reports
- Workflow and automation primitives

## Setup

1. Create and activate a virtual environment.
2. Install Python dependencies with `pip install -r requirements.txt`.
3. Fill in `.env`.
4. Run `./start.ps1` on Windows.

## Run

- Backend only: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Full local launcher: `./start.ps1`
- Web frontend development: `cd "new frontend"` then `npm install` and `npm run dev`
- Android client: `cd android`, then use `npm run build`, `npm run cap:sync`, or `npm run android:debug`
- Desktop shell: `cd desktop`, then `npm install` and `npm run dev` for development or `npm run start` for a packaged local-shell style run

## Utility Files

- Diagnostics and helper scripts now live in `scripts/`.
- Local logs now live in `runtime/logs/`.
- Local tunnel binaries belong in `runtime/bin/`.
- Reference files and loose artifacts now live in `docs/reference/` and `docs/assets/`.

## Planning Docs

- Product direction: `memory/PRD.md`
- Autonomy plan: `plans/pla.md`
- Other implementation notes: `plans/`

## Notes

- The backend currently serves `new frontend/dist` when present and falls back to the older `frontend/` shell if that build is missing.
- `desktop/` runs the backend as a managed local service on `127.0.0.1:18400` and exposes tray, hotkey, clipboard, notifications, and file bridge features to the desktop frontend.
- `android/` is now the single active Android product surface for Jarvis.

MIT License
