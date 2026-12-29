---
name: kirak-custom-provider
description: Write a Kirak provider for a vendor or service that Kirak has no built-in provider for -- a new email or SMS gateway, push or chat service, payment processor, storage backend or job queue. Use when the developer names an integration and kirak providers does not list it.
---

# Write a Kirak provider

When no provider fits, the Kirak way is a provider class behind the module --
not a vendor call inside a hook. The rest of the app then uses the module as
if the provider were built in, and switching to a built-in one later is a
`kirak.json` change.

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

## 1. Confirm there is no provider

- `kirak providers MODULE --json` (all kinds) -- built-in, installed
  third-party and installable ones. Check the capabilities too: a generic
  provider (an SMTP server, a generic webhook) may already cover the vendor.
- Ask the developer before writing a provider when a close built-in exists.

## 2. Learn the contract for this module

- `kirak modules MODULE --json` lists the module's provider kinds.
- The guide is https://kirak.io/docs/contributing/adding-a-provider: the base
  class and register call for each module and kind, the constructor contract,
  `SECRET_FIELDS`, error handling, and the credential check. The module's own
  docs page has a worked example and the methods its base class requires.

## 3. Write the class

- One module file (for example `providers/textbridge.py`), a class that
  subclasses the module's provider base class for that kind.
- `TYPE_NAME`: the lowercase type users write in `kirak.json`.
- `SECRET_FIELDS`: every credential; Kirak reads them from the environment
  variables the guide describes and rejects them in `kirak.json`. Settings
  that are not secret (base URL, timeout, sender name) come from the
  instance's `kirak.json` entry through `config`.
- Call `self._require(...)` in the constructor for required fields.
- Implement the base class's methods only. Raise `KirakException` with a
  stable code on failure; never return an error dict.
- The vendor SDK or HTTP client is imported here and nowhere else in the app.
- Implement `check()` so the credentials can be verified.

## 4. Register and configure

1. Register the class in `on_kirak_ready` with the module's
   `register_provider` (the guide shows the exact call per module).
2. Add an instance to the module's section in `kirak.json` with your `type`,
   and make it the default or name it where it is used. Add the module to
   `modules` if it is not enabled.
3. `kirak env --json` now lists the new secret names; put the values in `.env`.

## 5. Use it through the module

Call the module (`kirak.notifications.send_sms`, ...) from hooks and jobs,
exactly as with a built-in provider. Never instantiate the provider class in
application code.

## 6. Test without the real service

Test the provider with its HTTP calls mocked (the project's test setup, e.g.
`pytest` with `httpx` mocking), and never send real messages or charges while
building.

## Verify

- `kirak validate --strict --json` reports no errors (the type resolves, no
  secret in `kirak.json`).
- `kirak env --json` shows the provider's secrets as set.
- The provider's tests pass, and a call through the module reaches it.
- No other project file imports the vendor SDK or calls its API.
