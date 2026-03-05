# Jarvis Browser VNext AI Agent Plan

## Summary
Build a full-autonomy AI web agent on top of existing browser primitives, expose it through both API and tool interfaces, and deliver it in gated steps so each step can be reviewed before moving forward.

## Step-by-Step TODO (Execution Order)
1. **Lock V1 contract**
- Finalize action schema: `goto`, `click`, `type`, `select`, `wait_for`, `extract`, `screenshot`, `download`, `pdf`, `scroll`, `evaluate_js`, `end`.
- Finalize run controls: `max_steps`, `max_duration_ms`, `headless`, `session_mode`, `trace`.
- Finalize statuses/errors: `queued`, `running`, `succeeded`, `failed`, `canceled` + stable error codes.

2. **Add models**
- Add Pydantic models for agent run/plan/status/step logs and artifact metadata.

3. **Implement `BrowserAgentService`**
- Add `plan -> execute -> observe -> replan` loop.
- Add retries, per-step timeout, run timeout, cancellation token.

4. **Implement action executor**
- Map each action type to browser service primitives.
- Add selector fallbacks and wait strategy handling.
- Normalize step results for logs/replanning.

5. **Persist runs/artifacts**
- Store under `database/browser_runs/<run_id>/`:
  - `plan.json`
  - `steps.jsonl`
  - `final_result.json`
  - generated files (screenshots/downloads/pdfs)

6. **Add APIs**
- `POST /browser/agent/run`
- `POST /browser/agent/plan`
- `GET /browser/agent/runs/{run_id}`
- `POST /browser/agent/runs/{run_id}/cancel`

7. **Add tool integration**
- New tool: `run_browser_agent_task`
- Return concise summary + structured run data.

8. **Guardrails**
- Keep URL safety/private-local restrictions.
- Keep filename sanitization.
- Enforce caps on runtime, steps, and artifact/download size.

9. **Tests**
- Unit: schema, state machine, retry/cancel/timeout/error mapping.
- Integration: multi-step end-to-end run with extraction + artifacts.
- Regression: existing one-shot browser endpoints/tools remain stable.

10. **Hardening**
- Add metrics: step latency, retry count, replan count, terminal failure class.
- Ensure no orphan sessions/pending loop tasks after stress tests.

## Review Gates
1. Review after Steps 1-2.
2. Review after Steps 3-5.
3. Review after Steps 6-7.
4. Final review after Steps 8-10.

## Assumptions
- Backend + tool scope only (no frontend changes in V1).
- Existing `/browser/*` one-shot endpoints remain backward compatible.
- Full autonomy stays enabled with technical guardrails.
