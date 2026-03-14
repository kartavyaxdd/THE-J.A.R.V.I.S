# J.A.R.V.I.S

Just A Rather Very Intelligent System: a local-first AI assistant with a FastAPI backend, voice features, memory, automation, Telegram integration, and multiple frontend/mobile surfaces.

## Canonical Areas

- `app/`: main FastAPI backend, services, tools, models, and API routes.
- `new frontend/`: current React SPA that the backend serves from `/` after build.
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

### Phone Call Setup

Tier 6.3 inbound calling expects these `.env` values:

- `PUBLIC_BASE_URL`: public HTTPS base URL that Twilio can reach, such as an `ngrok` tunnel
- `TWILIO_ACCOUNT_SID`
- `TWILIO_AUTH_TOKEN`
- `TWILIO_PHONE_NUMBER`
- `TWILIO_CALLER_ALLOWLIST`: comma-separated allowed caller numbers in E.164 format
- `TWILIO_LOOKUP_ENABLED=true` to enable Twilio Lookup enrichment

Configure the Twilio voice webhook to `POST` to:

- `/phone/twilio/voice/incoming`

## Run

- Backend only: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Full local launcher: `./start.ps1`
- Web frontend development: `cd "new frontend"` then `npm install` and `npm run dev`
- Android client: `cd android`, then use `npm run build`, `npm run cap:sync`, or `npm run android:debug`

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
- `android/` is now the single active Android product surface for Jarvis.

MIT License
