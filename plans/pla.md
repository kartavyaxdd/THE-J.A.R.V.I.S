# OpenClaw-Style Autonomy for J.A.R.V.I.S + New GitHub Repo

## Summary
Build an always-on autonomy system that monitors signals, self-heals errors, and proposes code improvements (with approval), while staying “free” (no new paid APIs). Initialize a new private GitHub repo named THE J.A.R.V.I.S under your personal account, set default branch to main, include full codebase (excluding secrets), and add a README describing the full Jarvis stack and autonomy system. Use MIT license.

## Goals and Success Criteria
- Jarvis runs a continuous autonomy loop:
  - Event-driven: reacts to errors, failed tools, missing configs, log warnings.
  - Periodic: checks every 10–30 minutes.
- Self-heals common issues (e.g., missing env vars, misconfigured paths, tool failures).
- Proposes code changes for improvements:
  - Generates patch + explanation.
  - Waits for approval before applying.
- Uses only existing API keys (Groq, Tavily) and local tools.
- Shows measurable behavior changes over days (logs + history).
- Repo is created and first commit pushed to main with README + MIT license.

## Scope
In scope:
- Autonomy loop daemon
- Error detection + remediation workflows
- Approved patch proposal pipeline
- Telemetry + logs of actions and improvements
- Roadmap-driven improvement queue from ROADMAP.md
- GitHub repo creation + push

Out of scope (phase 1):
- Auto-apply code changes without approval
- Auto-push PRs until GitHub repo exists and auth verified
- Paid external services

## Technical Plan
### 1. Autonomy Service (new background daemon)
Create app/services/autonomy_service.py.

Responsibilities:
- Event ingestion: errors, tool failures, missing configs, health check failures, queued tasks.
- Periodic scan: logs + health endpoints + pending remediation queue.
- Decision policy: choose actions based on safe whitelist and roadmap priority.

Inputs:
- Log file: jarvis_server.log
- Tool results: from ToolExecutorService (hooked)
- Health endpoints: /health/deep or internal health report
- Roadmap: ROADMAP.md

Outputs:
- Remediation tasks: executed via tool executor or automation service
- Proposals: patch+summary for approval
- Notifications: Telegram or UI status (optional)

Cadence:
- Event-driven plus periodic every 15 minutes (configurable)

### 2. Event Hooks
Add lightweight hooks to capture:
- Tool failures in ToolExecutorService
- External service warnings (Tavily, STT, TTS, Telegram)
- Failed background threads from ThreadManager

These events are appended to a small queue (database/autonomy_events.jsonl).

### 3. Self-Heal Playbooks (rule-based)
Implement a simple rules engine with known error patterns:
- Missing TAVILY_API_KEY -> check .env, strip BOM, reload configuration.
- STT format errors -> ensure ffmpeg is available, retry conversion.
- Port 8000 occupied -> stop stale processes (already in start.ps1).
- Missing model files -> trigger download or warn.

Rules are strictly whitelisted and non-destructive.

### 4. Roadmap-Driven Improvements
Use ROADMAP.md as task queue:
- Autonomy picks the next TODO item when idle.
- It generates a patch plan + diff summary and waits for approval.

Store state in:
- database/autonomy_state.json
  - last_run, queue, recently attempted tasks, approvals

### 5. Approval Workflow (no auto-apply)
All code changes are proposed, not applied:
- Generate patch in memory.
- Present patch + summary in chat.
- Only apply if you explicitly approve.

### 6. GitHub Repo Initialization
Create repo under your personal account:
- Name: THE J.A.R.V.I.S
- Visibility: private
- Default branch: main
- MIT license
- Initial commit includes:
  - full repo contents
  - README
  - .gitignore (includes .env, database/, tmp/, secrets)

### 7. README (Full Jarvis Stack)
Sections:
- Overview
- Features (chat, tools, voice, Telegram, autonomy)
- Setup instructions
- Env variables
- Running locally
- Roadmap + Autonomy system behavior
- Safety model / guardrails

## Public Interfaces / APIs
- New AutonomyService class (internal)
- New autonomy_events.jsonl + autonomy_state.json
- Optional health endpoint extension: /health/autonomy

No breaking API changes.

## Testing & Validation
- Unit test the rules engine against known log patterns.
- Simulate a Tavily error and confirm auto-fix proposal.
- Ensure no file mutations without approval.
- Verify daemon health in /health/deep.

## Assumptions
- “MUT” means MIT license.
- GitHub auth is available on this machine.
- “Free” means no new paid APIs, but existing keys are allowed.
- You want the autonomy system to write proposals, not auto-apply.

## Acceptance Criteria
- Autonomy loop runs, reacts to errors, and queues fixes.
- Roadmap items produce proposal summaries.
- GitHub repo exists with first commit and README.
- All changes require approval.
