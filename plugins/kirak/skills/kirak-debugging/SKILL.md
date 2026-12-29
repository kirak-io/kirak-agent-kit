---
name: kirak-debugging
description: Debug a Kirak app -- startup failures, configuration errors, 4xx/5xx responses, permission denied, failing hooks, jobs or webhooks, slow requests, AI agent failures. Use when something in a Kirak project does not work or the developer pastes a Kirak error or problem code.
---

# Debug a Kirak app

Kirak reports problems with stable codes. Read the code, ask Kirak for the
facts, reproduce, then fix it in the project -- never in Kirak itself.

## Running Kirak

Needs Kirak 1.1.0 or later: check `kirak --version`. On an older Kirak,
tell the developer which step needs a newer version and continue without it.

Always run the project's own `kirak`, so every answer matches the Kirak
version the project runs on -- never one installed elsewhere:

- a uv project (has `uv.lock`): `uv run kirak ...`
- otherwise the virtual environment's: `.venv/bin/kirak`
  (Windows: `.venv\Scripts\kirak.exe`), or `python -m kirak` with that
  environment's Python

Ask Kirak for facts instead of guessing them. `--json` gives one document:
`{"kirak_version", "command", "ok", "data", "problems"}`; exit code 0 means
no errors, 1 means `problems` has errors (each with a stable `code`), 2 means
the command was used wrongly. When the `kirak-dev` MCP tools are available (`kirak_project_info`,
`kirak_catalog`, `kirak_validate`, `kirak_fmt`, ...), call them instead: they
return the same JSON, and `kirak_validate` can check `drafts` in memory before
writing files. The plugin's bundled launcher starts `kirak dev mcp` with
`--read-only --features facts,debug` by default (13 tools); for `deploy` tools
or `kirak_fmt`, use the CLI or register `kirak dev mcp` without `--read-only`.

| Group | Dev MCP tools | CLI equivalent |
|---|---|---|
| `facts` | `kirak_project_info`, `kirak_catalog`, `kirak_schema`, `kirak_validate`, `kirak_env`, `kirak_migration_status`, `kirak_migration_preview`, `kirak_upgrade_check`, `kirak_fmt` | `info`, `modules`/`providers`/`catalog`, `schema --print`, `validate`, `env`, `db status`, `db makemigrations --dry-run`, `upgrade check`, `fmt` |
| `debug` | `kirak_recent_errors`, `kirak_recent_requests`, `kirak_request_trace`, `kirak_recent_agent_runs`, `kirak_api_docs` | monitoring store / `kirak.log` / `GET /docs` |
| `deploy` | `kirak_deploy`, `kirak_deploy_options`, `kirak_claim_code`, `kirak_login`, `kirak_logout`, `kirak_env_push`, `kirak_logs` | `deploy`, `deploy --options`, `deploy claim-code`, `login`, `logout`, `env push`, `logs` |

## Kirak first (always)

1. **Build with Kirak before writing Python**, in this order: `kirak.json`
   configuration; models and their `access` blocks; a module and its
   providers; a hook; a custom route; a custom provider or module. Plain
   Python is the last resort -- when you use it, tell the developer why.
2. **Data only through Kirak.** Clients use the HTTP API. Project Python uses
   `kirak.fetch`, `kirak.create`, `kirak.update` and the other operations, and
   `kirak.graphql()` for joins, sums, counts and grouping. Never open your own
   database connection or ORM session, never read the database URL to
   connect, and never write raw SQL (`execute_query`): it skips the access
   rules. If the data layer seems unable to do something, stop and ask the
   developer.
3. **Know who a call runs as.** In any HTTP route, Kirak's or your own, and
   in its hooks, it runs as the caller (take `caller: Caller` from `kirak` to
   get it, or `Depends(kirak.auth.requires("User"))` to require sign-in). A
   scheduler task runs as guest unless it is registered with
   `run_as="system"` or `run_as="caller"`; a script or startup code as guest
   unless it uses `with user_context(user):` (from `kirak`). `system` needs a
   `{"role": "system"}` rule in the model's `access` block for each operation
   it uses. Never use `as_system()` to fix a permission error: fix the
   model's `access` rules (`kirak validate --code` warns on it in a route).
4. **Provider before code.** Before writing any integration (email, SMS,
   payments, files, jobs, vectors, LLMs, social login), list the providers:
   `kirak providers MODULE --json`, or `kirak catalog --json` for social login
   and AI model providers. If one fits, configure it in `kirak.json` and
   install its extra; never call the vendor's SDK or API directly.
5. **No provider fits: write a Kirak provider** following
   https://kirak.io/docs/contributing/adding-a-provider -- configure it in
   `kirak.json` like a built-in one and call it through the module.
6. **Settings in `kirak.json`** (per-environment values in
   `kirak.local.json`). **Only secrets go in `.env`**, under the names
   `kirak env --json` lists. Never read a setting from the environment; never
   write, print or commit a secret value.
7. **Every model is secured.** Give each new or changed model an explicit
   `access` block: deny by default, only the roles and operations the app
   needs, owner or tenant conditions where rows belong to someone -- on
   `create` too (`user_id = {user_id}` there makes Kirak fill in the owner,
   so clients cannot create rows for someone else) and on every read,
   `access.fields` for sensitive fields, `destroy` for admins only. Check with
   `kirak validate --strict --code --json`.
8. **Never change the installed Kirak package** (no edits, patches or
   monkeypatching). If Kirak itself lacks something, tell the developer.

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
