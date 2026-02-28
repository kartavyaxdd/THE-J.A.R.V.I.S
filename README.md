# THE J.A.R.V.I.S

Just A Rather Very Intelligent System — a local-first AI assistant with tools, memory, voice, Telegram integration, and a growing autonomy layer.

## What This Is
This repo contains the full Jarvis stack:
- FastAPI backend
- Tool execution + automation
- Document ingestion + RAG
- Voice (STT/TTS)
- Telegram bot + notifications
- Proactive companion services

## Core Capabilities
- Chat + tool use (files, web search, automation)
- Document ingestion and summarization
- Voice mode (STT -> agent -> TTS)
- Telegram interaction (text, voice notes, images)
- Proactive nudges + morning reports

## Autonomy (Planned)
Jarvis will run an always-on autonomy loop that:
- monitors errors, failures, and service health
- self-heals common issues
- proposes code improvements for approval
- uses ROADMAP.md as a task queue

See `pla.md` for the autonomy plan.

## Setup
1. Create and activate a venv
2. Install deps: `pip install -r requirements.txt`
3. Set env vars in `.env`
4. Run: `./start.ps1` (Windows)

## Environment Variables
Key settings live in `.env`:
- `GROQ_API_KEY` (and optional `_2.._6`)
- `TAVILY_API_KEY`
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`
- `VOICE_TTS_VOICE`, `VOICE_STT_MODEL`

## Run
- Backend: `python -m uvicorn app.main:app --host 0.0.0.0 --port 8000`
- Frontend: built in `new frontend/` (optional)

## Safety
- Automation is restricted by allowlist
- Destructive commands are blocked
- Autonomy changes are approval-gated

## Roadmap
See `ROADMAP.md`.

---
MIT License
