---
name: kirak-access-control
description: Write or review who can read and change data in a Kirak project -- the access block of a model, roles, row-level conditions like owner-only or tenant isolation, public read, admin-only, field-level visibility, and custom JWT claims. Use whenever a model is created or changed, or the developer says who should see or edit something.
---

# Secure Kirak models with access rules

Every Kirak model carries its own security policy in `access`. It is enforced
on every REST, GraphQL and in-process call, for the identity the call runs as.
Getting it right here is the whole security of the app's data.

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

## Get the facts first

`kirak schema --print model` describes the `access` block: the
operations, the rule keys, the condition grammar and `access.fields`.

## Rules of thumb

1. **Deny by default.** List only the operations and roles the app needs. An
   operation that is not listed is denied to everyone, admins included.
2. **Least privilege per operation.** Decide `fetch`, `search`, `count`,
   `exists`, `create`, `update`, `upsert`, `delete`, `destroy`, `restore`
   separately. Reads are often wider than writes; `destroy` (hard delete) is
   admin-only; `upsert` and `restore` are usually admin-only too.
3. **Rows that belong to someone get a condition.** Owner-only is
   `user_id = {user_id}` on `fetch`/`update`/`delete` (and `create`, which also
   injects the owner so clients cannot set it).
4. **Tenant isolation:** set the model's `tenant` key (e.g.
   `"tenant": "company_id"`) and mark the tenant model `"self": true` instead
   of wiring custom JWT claims at login. See `references/access-patterns.md`.
5. **Public means explicit.** Use the guest role for "without logging in" and
   `*` for "anyone, logged in or not". Never use `*` for writes.
6. **Sensitive fields** (salary, phone, internal notes) get `access.fields`
   with the roles that may read or write them; `[]` hides a field from
   everyone, and `write_error` gives a custom 400 message when a role tries to
   write a restricted field. `users.email` and `users.phone_number` are
   `admin`/`system`-only (users update them via the verified email/phone
   routes).
7. **Server-only data** is an `internal` model (no endpoints), or gets no
   public rules at all; background code reaches it as `system`, which needs a
   `{"role": "system"}` rule for exactly the operations it uses.
8. **Admins** get their own rule (without a condition when they may see all
   rows). Do not rely on a wildcard to cover them.

The worked patterns -- owner-only, admin sees all, public read with
authenticated write, tenant isolation, field-level visibility, custom claims
-- are in `references/access-patterns.md`.

## Pitfalls

- Protecting `update` and `delete` but forgetting `fetch` or `search`: other
  users' rows leak through reads.
- A condition on `fetch` but not on `search`, `count` or `exists`: the same
  leak through the other read operations. GraphQL aggregates use the
  `search` rules.
- A `create` rule without the ownership condition: clients can create rows
  owned by someone else.
- Background jobs: a task without `run_as` runs as guest and is denied (guardrail
  3 above). Custom routes run as their caller. Do not "fix" a denial by opening
  the model to guests or by wrapping the call in `as_system()`.
- Putting access decisions in hooks instead of rules: rules are enforced on
  every path (REST, GraphQL, in-process); a hook covers only what you remember.

## Workflow

1. Write down, per operation, which roles may do it and on which rows.
2. Encode it in `access` (and `access.fields`).
3. `kirak validate --strict --json` and fix every problem by its `code`.
4. On a running app, read the model's section of `GET /docs`: it lists the
   rules as the API applies them.

## Verify

- `kirak validate --strict --code --json` reports no errors.
- For each model you touched: every read operation that exposes owned rows
  has the same condition as the writes; `destroy` is admin-only; no write is
  open to guests or `*`.
