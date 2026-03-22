# Agent Instructions

The canonical repo instruction file is:

- [`.codex/AGENTS.md`](C:/Users/karta/OneDrive/Documents/My%20project/Jarvis%20-%20Main/.codex/AGENTS.md)

Read that file before starting work in this repository.

Key current learned rule:

1. Always use the full `AGENT TEAM` structure for substantial J.A.R.V.I.S work.

## Verified Workflows And Commands

- Primary local launcher (backend + frontend build + optional tunnel): `./start.ps1`
- Backend-only run: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Web frontend dev flow: `cd "new frontend"` then `npm install` and `npm run dev`
- Android flow: `cd android` then `npm run build`, `npm run cap:sync`, or `npm run android:debug`
- Workflow Builder E2E test: `python scripts/test_workflow.py`
- Notion roadmap sync: `python scripts/notion_roadmap_sync.py`
- Deep health check helper: `python scripts/check_health.py`
- Telegram API smoke helper: `python scripts/check_tg.py`
- Desktop screenshot helper: `powershell -ExecutionPolicy Bypass -File scripts/take_screenshot.ps1`

TODO:
- Confirm whether `check_tg.py` is only a local debug helper or part of any required routine before promoting it to a default workflow.
