---
name: kirak-debugging
description: Debug a Kirak app -- startup failures, configuration errors, 4xx/5xx responses, permission denied, failing hooks, jobs or webhooks, slow requests, AI agent failures. Use when something in a Kirak project does not work or the developer pastes a Kirak error or problem code.
---

# Debug a Kirak app

Kirak reports problems with stable codes. Read the code, ask Kirak for the
facts, reproduce, then fix it in the project -- never in Kirak itself.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

## 1. Configuration and startup

- `kirak validate --strict --code --json` -- the same checks startup runs
  problem at once, each with a `code`, `file` and `path`. Fix by code.
- `kirak env --json` -- a required variable that is not set.
- `kirak info --json` -- stale `.kirak/` schemas, missing migrations folder.
- `kirak db status --json` -- pending or modified migrations.

## 2. A failing request

1. Read the response envelope: its error code and message usually say it.
2. **403 / permission denied:** check who the call runs as. Any HTTP route
   runs as the token's user; a job or a script runs as guest unless it sets the
   identity (guardrail 3). Then check the model's `access` rule for that
   operation and role. Fix the identity or the rule -- never open a model to
   guests or wrap the call in `as_system()` to make an error go away.
3. **400 validation:** compare the payload with `kirak schema --print model`
   and the model file.
4. **500:** get the traceback (below) and find the project code in it.

## 3. Find what happened

- **With the dev MCP server** (`kirak-dev` tools available):
  `kirak_recent_errors` (errors with tracebacks and the failing request),
  `kirak_request_trace` (one request: hooks, database and provider calls with
  timings), `kirak_recent_requests` (filter by status or route, slowest first),
  `kirak_recent_agent_runs` (AI runs with their tool calls).
- **Without it:** the log file named by `log_path` in `kirak.json`; each line
  carries the request id (also returned in the `X-Request-ID` header).
- For request and AI-run history, turn the `monitoring` module on in
  development through `kirak.local.json` (lists there replace `kirak.json`'s,
  so repeat the other modules).

## 4. Reproduce and fix

- Write a failing test that calls the endpoint (the project's test client) or
  the hook's path, then fix, then run it again.
- Hooks: a `before_*` hook (sync or `async`) that raises rejects the request;
  an `after_*` hook's exception is logged and skipped, so a missing side
  effect usually means an exception in the log.
- Jobs: failures fire `on_job_failure` and are retried; read the error in the
  job record or the log.
- A real bug in Kirak (not the project): describe it to the developer with the
  evidence; do not patch the installed package.

## Verify

- The failing request or job now succeeds, and a test covers it.
- `kirak validate --strict --code --json` reports no errors.
