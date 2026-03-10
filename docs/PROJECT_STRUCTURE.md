# Project Structure

## Active Application Areas

- `app/`
  Main FastAPI backend. This is the core of the project.

- `new frontend/`
  Current React SPA. The backend and launcher both point here as the primary web frontend.

- `desktop/`
  Native Electron shell for Tier 6.1. This wraps `new frontend/`, launches a local FastAPI child process, and adds tray/hotkey/native desktop bridges.

- `android/`
  Canonical Android client. This contains the Capacitor app plus the generated native Android shell used for Tier 6 call work.

- `database/`
  Local JSON and other persisted app data.

- `tests/`
  Automated test suite for backend and browser-agent flows.

## Support Directories

- `docs/`
  Documentation, references, and stored assets.

- `scripts/`
  Utility scripts, diagnostics, and one-off helpers.

- `runtime/`
  Disposable runtime output such as logs.

- `archive/`
  Legacy or retired code that is intentionally kept out of the active runtime paths.

- `memory/`
  Product and planning context.

- `plans/`
  Implementation plans and roadmap notes.

## Experimental Or Parallel UI Tracks

- `frontend/`
  Legacy or alternate frontend track.

- `archive/legacy/android-jarvis-client/`
  Legacy native Android client retained only as a reference while the call platform migration settles.

- `docs/prototypes/workflow-builder-concept/`
  Archived workflow-builder frontend concept.

- `docs/prototypes/email-draft-review-modal/`
  Archived isolated UI prototype.

These have been moved out of the active application paths so the repo root and live frontends stay easier to navigate.

## Root-Level Conventions

The repo root should stay limited to:

- project entry points such as `start.ps1`
- top-level config such as `.env`, `.gitignore`, `requirements.txt`
- high-signal docs such as `README.md`
- major application directories

Loose scripts, screenshots, prompts, and logs should go into `scripts/`, `docs/`, or `runtime/` instead of accumulating at the root.
