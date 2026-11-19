---
name: kirak-custom-logic
description: Add behavior to a Kirak app beyond plain CRUD -- when X happens do Y, computed or derived fields, validation rules, side effects after create or update, custom endpoints, reports, or any Python in a Kirak project. Use before writing hooks, custom routes, background code or other Python for a Kirak backend.
---

# Custom logic in a Kirak app, the Kirak way

Most "custom logic" is configuration. Code comes last, and even then it goes
through Kirak so access rules, validation and hooks still apply.

## Running Kirak

Needs Kirak 1.0.0 or later: check `kirak --version`. On an older Kirak,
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
the command was used wrongly. When the `kirak-dev` MCP tools are available
(`kirak_project_info`, `kirak_catalog`, `kirak_validate`, ...), call them
instead: they return the same JSON.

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
   `kirak validate --strict --json`.
8. **Never change the installed Kirak package** (no edits, patches or
   monkeypatching). If Kirak itself lacks something, tell the developer.

## Which module does what

Route a need to a module, then ask Kirak for the details
(`kirak modules NAME --json`) and the providers
(`kirak providers NAME --json`). The installed Kirak's list is the
authority; this map only points the way.

| Need | Module |
|---|---|
| sign-up, login, social login, MFA, API keys, roles | `auth` (always on) |
| CRUD API, filters, search, GraphQL | core: models and their `access` blocks |
| charges, subscriptions, refunds, payouts, payment webhooks | `payments` |
| email, SMS, push, chat messages, outgoing webhooks, in-app inbox | `notifications` |
| file and image uploads | `storage` |
| background jobs, retries, recurring tasks | `scheduler` |
| LLM prompts, AI agents with tools | `ai` |
| embeddings, retrieval (RAG) | `vector` |
| request metrics, errors, audit, AI run records | `monitoring` |
| give AI agents (own or external) the API's operations as tools | `mcp`: one file per server in `mcp/`, checked by `kirak validate mcp` |

## Choose the lowest rung that works

Walk `references/custom-logic-ladder.md` from the top and stop at the first
rung that solves the need:

1. **Configuration** in `kirak.json` (module settings, providers, rate
   limits, `custom` app settings).
2. **Models and access rules** -- a new field with a default, an `enum`, a
   relationship, a row condition.
3. **A module and its providers** -- payments, notifications, storage,
   scheduler, AI, vector. Ask `kirak modules NAME --json` what it does.
4. **A hook** -- validation, enrichment, side effects around an operation.
5. **A custom route** -- an endpoint that is not CRUD on one model.
6. **A custom provider or module** -- a new integration behind a module.
7. **Plain Python** -- only when nothing above fits. Tell the developer why.

## Hooks

- Facts: `kirak modules NAME --json` lists a module's hook events and what each
  receives; CRUD events are `before_*`/`after_*` of every operation.
- Register hooks in the `on_kirak_ready` callback passed to
  `create_kirak_app` (the scaffolded `main.py` and `hooks/` show where).
- A hook receives the payload (`before_*`) or result (`after_*`) and must
  return it (changed or not).
- **To reject an operation**, raise a Kirak exception (for example
  `ValidationError` from `kirak.core.exceptions`) from a **sync** `before_*`
  hook. An `async` hook cannot reject: its errors are logged and skipped.
- **Side effects** (email, webhooks, external calls) go in `after_*` hooks and
  must not break the request: catch errors. For anything that must happen
  reliably, enqueue a scheduler job from the hook instead of doing the work
  in it -- hooks run outside the operation's transaction and are lost if the
  process stops.
- **Computed fields** that are not stored: add them to each record in
  `after_fetch` (and `after_search`), not in the database.

## Data access from Python

- Use the facade: `kirak.fetch`, `kirak.search`, `kirak.count`,
  `kirak.exists`, `kirak.create`, `kirak.update`, `kirak.upsert`,
  `kirak.delete`, `kirak.restore`. Joins, sums, counts and grouping go
  through `kirak.graphql()` (relationships and `<model>_aggregate` with
  `groupBy`; aggregates follow the model's `search` rules).
- Each call takes the model, then the filters dict, then the fields dict,
  then options as keyword arguments - never one combined dict:
  `kirak.fetch("orders", {"status": "open"}, limit=20, order_by="-created_at")`,
  `kirak.update("orders", {"id": order_id}, {"status": "paid"})`,
  `kirak.create("orders", {"total": 10})`,
  `kirak.upsert("settings", {"key": "theme"}, {"value": "dark"})` (the
  filters name the row's primary key or unique field). A misplaced key such
  as `{"status": "open", "limit": 20}` is refused with `VALIDATION_ERROR`.
- **Identity** (guardrail 3): any HTTP route, Kirak's or your own, runs its
  Kirak calls as the caller. Take the caller as a dependency when the route
  needs it, or to require sign-in first:

  ```python
  from fastapi import Depends
  from kirak import Caller

  @app.get("/my-orders")
  async def my_orders(caller: Caller):
      return await kirak.fetch("orders", {"status": "pending"})

  @app.post("/reports")
  async def report(caller: dict = Depends(kirak.auth.requires("User"))):
      ...
  ```

  Scheduler tasks set `run_as="system"` (needs `{"role": "system"}` rules on
  the models it touches) or `run_as="caller"` (the user who enqueued the job);
  scripts use `with user_context(user):` from `kirak`.
- A hook of a call made under `user_context(...)` keeps that identity; one of
  a call made as system does not (system never leaks into hooks).

## Custom routes

Add them to the app `create_kirak_app` returns, in their own module. Keep them
thin: resolve the caller, call the facade or a module, return Kirak's response
envelope shape. Never duplicate what a CRUD endpoint already does.

## Settings for custom code

App settings (timeouts, feature flags, external URLs) go in `kirak.json` under
`custom` and are read with `kirak.manifest.custom`. Only secrets (API keys,
passwords) go in `.env`; read them with `os.environ` at the point of use and
never log them.

## Verify

- `kirak validate --strict --json` reports no errors.
- The app starts; the behavior works through the API (a test with the
  project's test client, or a request against the running app).
- No new code opens a database connection, runs raw SQL, imports a
  vendor SDK outside a provider class, or reads a non-secret setting from the
  environment.
