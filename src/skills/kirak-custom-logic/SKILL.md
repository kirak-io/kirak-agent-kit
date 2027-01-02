---
name: kirak-custom-logic
description: Add behavior to a Kirak app beyond plain CRUD -- when X happens do Y, computed or derived fields, validation rules, side effects after create or update, custom endpoints, reports, or any Python in a Kirak project. Use before writing hooks, custom routes, background code or other Python for a Kirak backend.
---

# Custom logic in a Kirak app, the Kirak way

Most "custom logic" is configuration. Code comes last, and even then it goes
through Kirak so access rules, validation and hooks still apply.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

<!-- kirak:include module-map -->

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
  `create_kirak_app` (the scaffolded `main.py` calls `src.register`).
- A hook receives the payload (`before_*`) or result (`after_*`) and must
  return it (changed or not).
- **To reject an operation**, raise a Kirak exception (for example
  `ValidationError` from `kirak.core.exceptions`) from a `before_*` hook
  (both sync and `async` `before_*` hooks reject; `after_*` hooks run after
  the write).
- **Side effects** (email, webhooks, external calls) go in `after_*` hooks and
  must not break the request: catch errors. For anything that must happen
  reliably, enqueue a scheduler job from the hook instead of doing the work
  in it -- hooks run outside the operation's transaction and are lost if the
  process stops.
- **Transactions & commit hooks:** wrap multi-step writes in
  `async with kirak.transaction():` and register side effects (emails,
  webhooks, jobs) with `kirak.on_commit(...)` so they only run if the
  transaction commits.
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

If a route takes over the path of an endpoint Kirak generates, clients already
call it: keep its request body and its response exactly. Before writing the
route, look both up in the app's `GET /openapi.json`; do not guess the body from
the field names in the request. A `before_*` hook keeps both by itself.

## Settings for custom code

App settings (timeouts, feature flags, external URLs) go in `kirak.json` under
`custom` and are read with `kirak.manifest.custom`. Only secrets (API keys,
passwords) go in `.env`; read them with `os.environ` at the point of use and
never log them.

## Verify

- `kirak validate --strict --code --json` reports no errors.
- The app starts; the behavior works through the API (a test with the
  project's test client, or a request against the running app).
- A route that took over a generated path still accepts the body that
  endpoint took before, and answers in the same shape.
- No new code opens a database connection, runs raw SQL, imports a
  vendor SDK outside a provider class, or reads a non-secret setting from the
  environment.
