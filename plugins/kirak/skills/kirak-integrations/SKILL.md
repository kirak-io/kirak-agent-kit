---
name: kirak-integrations
description: Connect users' third-party SaaS accounts (GitHub, Slack, Jira, Google, HubSpot, etc.) using Kirak's integrations module -- OAuth2, client credentials, API-key integrations, multi-site connections, and webhooks. Use when users connect their own external accounts or when calling external REST/GraphQL APIs via profile-driven integrations.
---

# Kirak integrations module

Use `integrations` when your app connects to **users' own third-party accounts**
or profile-driven external APIs (OAuth2, client credentials, API keys,
webhooks). Use a module provider (`payments`, `notifications`, `storage`) when
the app itself has one configured service account (see `kirak-modules`).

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

## 1. Check built-in profiles and module facts

- `kirak modules integrations --json` -- settings, operations, hooks, and
  webhook handling.
- `kirak catalog --json` -- bundled `integration_profiles` and their declared
  `secrets` (`label` and `where` to get them).
- `kirak integrations list --json` -- declared integration instances and
  whether their secrets are set.

## 2. Configure in `kirak.json`

1. Add `"integrations"` to `modules` in `kirak.json`.
2. Add named instances under `integrations.providers.<name>` referencing a
   `profile` (for example `"github": {"profile": "github", "client_id": "..."}`).
   - Do **not** set `integrations.default_provider` (`kirak validate` rejects it).
   - Do **not** repeat `type` when `profile` is set (Kirak infers `oauth2` or
     `api_key` from the profile).
   - For app-level OAuth tokens without a user, set `"grant": "client_credentials"`
     (when the profile supports it).
3. Put client secrets, private keys, and webhook secrets in `.env` under the
   names `kirak env --json` lists.
4. Run `kirak-migrations` after enabling `integrations` (adds
   `integration_connections` and `integration_webhook_events`).

## 3. Use in Python and routes

- Call `kirak.integrations.client(name)` (with `caller` / user context for
  per-user OAuth2, or no user for `client_credentials` / `api_key`).
- Built-in routes handle `/integrations/{name}/connect`, OAuth callbacks,
  multi-site selection (`/connections/{id}/site`), and verified webhooks.
- Webhook handlers run via `run_webhook_handlers()` and retry failed events
  via `retry_webhook_events()` in a scheduled job; keep handlers idempotent.

## Verify

- `kirak validate integrations --json` and `kirak validate --strict --code --json`
  report no errors.
- `kirak env --json` shows all integration secrets as set.
- `kirak integrations check NAME --json` succeeds for configured credentials.
