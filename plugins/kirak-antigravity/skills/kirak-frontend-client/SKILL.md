---
name: kirak-frontend-client
description: Build a frontend, mobile app or API client against a Kirak backend -- React, Vue, Svelte, TypeScript, Flutter or any HTTP client. Use when code must call a Kirak API (often from another repository without Kirak installed), log users in, list, filter, paginate or change records, or handle Kirak's response envelope and errors.
---

# Build a client for a Kirak API

A running Kirak app describes itself: `GET /docs` is Markdown written for
agents, `GET /openapi.json` is the machine contract. Work from those, not
from guesses about URLs or shapes. No Kirak install is needed for this.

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

In a client repository without Kirak, "Running Kirak" above does not apply:
use the running app's `GET /docs` and `GET /openapi.json` instead.

## 1. Read the API first

- `GET <base url>/docs` -- conventions, authentication, every model with its
  fields and who may call which operation, modules and custom routes. Read it
  before writing any code. (If it answers 404, `/docs` is turned off in that
  app's `kirak.json`; ask for it or for `/openapi.json`.)
- `GET <base url>/openapi.json` -- generate a typed client with the
  ecosystem's usual generator (for TypeScript, openapi-typescript or similar)
  instead of writing types by hand. The `x-kirak-*` extensions carry access
  rules and rate limits.

## 2. Handle Kirak's conventions

- **Response envelope:** every response, success or error, has the same
  envelope (status code, status, message, data, pagination). Unwrap `data` in
  one place; branch on the envelope's status, not only the HTTP code.
- **Errors:** show the envelope's message; handle validation errors per field
  when the envelope carries them; 401 means refresh or log in again, 403 means
  the role or row rules deny it (do not retry).
- **Auth:** log in through the auth endpoints `/docs` lists (password, email/SMS
  code, or social); access tokens are short-lived (15 minutes by default) and
  refresh uses the refresh token or cookie (`auth.refresh_cookie_name`) before
  expiry. Pass API keys as `Authorization: Bearer kirak_...`. Email verification
  links open a page that `POST`s the token (`POST /auth/verify-email`). Never
  store tokens where scripts from other origins can read them.
- **IDs & Lists:** IDs are UUID strings by default. `fetch` returns 10 rows per
  page by default with `pagination.has_more`; use the pagination and filter
  parameters `/docs` describes (unknown filter keys return `400 VALIDATION_ERROR`)
  and never fetch everything to filter in the browser.
- **Private files:** request signed storage URLs from the backend endpoint
  listed in `/docs` rather than exposing raw bucket paths.
- **Rate limits:** respect the rate-limit headers; back off on 429.
- **Roles:** show or hide actions per role using the access rules in `/docs`,
  but never rely on the UI for security -- the API enforces it.

## 3. Keep the backend boundary

The client never talks to the database or a vendor directly (payments,
uploads, email): it calls the Kirak endpoints for them, as `/docs` lists.
If an endpoint is missing, that is a backend change (a model rule, a hook, a
route) -- tell the developer rather than working around it in the client.

## Verify

- The generated client compiles against the app's current `/openapi.json`.
- Login, one list with pagination and one create succeed against the running
  app; a call the role may not make shows the 403 message.
