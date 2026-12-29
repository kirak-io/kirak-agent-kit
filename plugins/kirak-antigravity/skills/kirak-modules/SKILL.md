---
name: kirak-modules
description: Use Kirak's modules -- payments, notifications (email, SMS, push, chat, webhooks), file storage, background jobs and schedules, AI, vector search, monitoring -- and pick and configure their providers. Use when the app needs to charge, email, text, upload, schedule, call an LLM or search embeddings, before writing any integration code.
---

# Kirak modules and providers

Kirak ships the integrations most apps need as modules. Each module has
**providers** (Stripe, SMTP, S3, Redis, ...) configured as named **instances**
in `kirak.json`. Using them keeps secrets, retries, webhooks, hooks and access
rules consistent -- which is why you never call a vendor SDK directly.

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
| connect users' third-party accounts (OAuth2, API keys, webhooks) | `integrations`: `kirak integrations list --json` |
| request metrics, errors, audit, AI run records | `monitoring` |
| give AI agents (own or external) the API's operations as tools | `mcp`: one file per server in `mcp/`, checked by `kirak validate mcp` |

## 1. Find the module and its providers

- `kirak modules --json` -- every module, whether it is installed and enabled.
- `kirak modules NAME --json` -- one module in full: its `kirak.json` section,
  operations, hook events and what each receives, provider kinds, API notes.
  Each operation has its `params` (a JSON Schema: types, `required`, allowed
  values, defaults), its `effect` (`read`, `write`, `destructive`) and
  `providers` (the provider types that support it; `null` means all).
- `kirak providers NAME --json` -- its providers: built-in, installed
  third-party, and not-yet-installed ones with an install hint.
- `kirak providers NAME TYPE --json` -- one provider: settings (type, default,
  required), secrets and the environment variable each is read from, its pip
  extra, capabilities, and a ready `kirak.json` example.

## 2. Choose a provider

- Choose by **capabilities** and the developer's accounts, not by name. If the
  developer named a vendor, check that it exists as a provider type.
- A vendor with no provider: do not call it from a hook. Write a Kirak
  provider (`kirak-custom-provider`), configure it like a built-in one, and use
  the module.

## 3. Configure it

1. Add the module to `modules` in `kirak.json` (auth is always on).
2. Add an instance under the module's section, from the provider's
   `kirak.json` example: `"providers": {"<instance>": {"type": "<type>", ...}}`
   and point `default_provider` at it (note: `integrations` has no
   `default_provider` and infers `type` from `profile`). Instance names are
   yours (`main`, `transactional`); code and requests select an instance by
   that name.
3. Install the provider's pip extra into the project's environment (the
   `install_hint` from `kirak providers`).
4. Secrets: `kirak env --json` now lists the new variables. Put the values in
   `.env` under exactly those names. Never in `kirak.json`, never in code.
5. Per-environment differences (test keys, a local SMTP catcher) go in
   `kirak.local.json`, not in code branches.
6. **Migrate.** Enabling a module can add Kirak's own tables for it (an inbox,
   job queue, payment records). Run the `kirak-migrations` workflow after
   changing `modules`: `kirak db makemigrations --dry-run --json` shows them.

## 4. Use it

- From Python: the module on the facade (`kirak.notifications.send_email`,
  `kirak.payments.initiate_payment`, `kirak.storage.upload_image`,
  `kirak.scheduler.enqueue`, ...), with one params dict. Build that dict from
  the operation's `params` in `kirak modules NAME --json`, never from memory
  or a vendor's API docs: send every `required` key with the declared type
  (amounts are integers in the smallest currency unit). A key marked
  `x-kirak-providers` is read only by those provider types; use it only when
  the instance you call is one of them.
- Check the operation's `providers` against the configured instance's type
  before relying on it; an unsupported operation answers `NOT_SUPPORTED`.
- The running app's `GET /docs` shows the module's endpoints with their body
  fields, and `openapi.json` their request schemas.
- React to module events with hooks (`@kirak.payments.hook("after_webhook")`,
  `@kirak.auth.hook("after_register")`), not by polling.
- Notifications use declared event types and `send_inbox` for in-app inbox
  messages; auth provides `kirak.auth.issue_code` / `consume_code` for step-up
  verification in custom routes; payments provides `ensure_plan` for billing
  plans. Expect lowercase status values in module responses.
- Payment webhooks are verified by the module; handle the provider-neutral
  event in `after_webhook` and update your models with the facade. Code that
  runs there acts as `system`, so the models it writes need a `system` rule.
- Anything slow or that must not be lost (emails after an action, external
  syncs) goes through the scheduler: enqueue a job from the hook.
- Jobs run as guest unless the task sets `run_as="system"` or
  `run_as="caller"` (guardrail 3).

## Verify

- `kirak validate --strict --json` reports no errors (unknown modules or
  provider types, missing extras, secrets in `kirak.json` all show here).
- `kirak env --json` shows every required variable as set.
- `kirak db makemigrations --dry-run --json` reports no changes (migrations
  generated and applied).
- No project code imports the vendor's SDK outside a provider class.
