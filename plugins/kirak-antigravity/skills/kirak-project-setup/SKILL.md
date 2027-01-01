---
name: kirak-project-setup
description: Start or open a Kirak backend project. Use when the developer asks for a new Kirak API or backend, when a folder should become a Kirak project, when there is a kirak.json but no working environment yet, or when you need to know how to run this project's kirak, set up .env, or run it locally.
---

# Set up a Kirak project

Kirak serves a REST API (plus auth, GraphQL and modules) from JSON files:
`kirak.json` for configuration, `models/*.json` for data and access rules,
`agents/*.json` for AI agents. Python is only for the logic that is really the
app's own (hooks, custom routes, custom providers).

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

## 1. Existing project or new one?

- A `kirak.json` somewhere at or above the current folder: this is a Kirak
  project. Read its `AGENTS.md` and `KIRAK.md`, then run `kirak info --json`
  for the version, modules, models and whether the exported schemas in
  `.kirak/` are current. Skip to step 4.
- No `kirak.json`: create the project in step 2 and 3.

## 2. Environment and Kirak

Create the project's own environment and install Kirak into it, never
globally. SQLite is the default for local development (`kirak`); ask the
developer if they want PostgreSQL or MySQL instead (and add the `postgres` or
`mysql` extra).

- uv: `uv init --bare`, then `uv add kirak` (or `uv add "kirak[postgres]"` /
  `"kirak[mysql]"`).
- venv: `python -m venv .venv`, then install with the venv's pip:
  `.venv/bin/pip install kirak` (or `"kirak[postgres]"` / `"kirak[mysql]"`;
  Windows: `.venv\Scripts\pip install ...`).

Modules and providers need pip extras. Do not guess them: after the first
install, `kirak catalog --json` reports `project.required_extras`,
`kirak modules --json` and `kirak providers MODULE TYPE --json` give the
`install_hint` for each, and `kirak validate` reports a missing extra.

## 3. Create the project in this folder

```
kirak new --here
```

Pass `--database postgres` or `--database mysql` when using a server database.
`--here` keeps existing files and writes `kirak.json`, a sample model, `src/`
(`main.py` runs `src.register`), `migrations/`, `.gitattributes`, `AGENTS.md`,
`KIRAK.md`, `.kirak/` schemas, `.env`, `.env.example` and editor settings. Read
the generated `AGENTS.md` and `KIRAK.md`: they are written by this Kirak
version and are the project's baseline for every agent.

The sample model is a starting point, not a pattern to copy: apply the
`kirak-access-control` rules to it before building on it.

## 4. Secrets and settings

- Settings go in `kirak.json`: database host, port, name and user, module
  sections, provider instances. App-specific settings go under `custom`
  (read at runtime as `kirak.manifest.custom`).
- Only secrets go in `.env` (never committed). `kirak new` writes `.env` with
  generated development secrets so the app starts immediately. Run
  `kirak env --json`: it lists every variable this project needs, what it is
  for, whether it is required and whether it is set -- never its value. Fill
  in any missing names after enabling modules or providers; never print a
  secret back to the developer.

## 5. Database and first run

1. Make sure the database named in `kirak.json` exists (for PostgreSQL/MySQL)
   and the password is in `.env`.
2. Generate and apply the first migration: `kirak db makemigrations` then
   `kirak db migrate` (or `kirak run --migrate`; later changes use the
   `kirak-migrations` workflow).
3. Wire hooks and custom code: `main.py` passes `on_kirak_ready=register` to
   `create_kirak_app`, registering everything under `src/`.
4. Run the app: `kirak run` (warns if the database is behind; `kirak run --migrate`
   applies pending migrations first).
5. `GET /docs` on the running app describes its API for agents and frontends.

## 6. Optional: faster facts in the coding tool

- Read-only `kirak` commands (`info`, `modules`, `providers`, `catalog`,
  `schema --print`, `env`, `validate`, `db status`,
  `db makemigrations --dry-run`, `db makemigrations --check`, `upgrade check`)
  never change anything. The developer may allow them in the coding tool's
  permission settings so they run without a prompt. Never allow `db migrate`,
  `db reset`, `env push`, `deploy`, or `upgrade --apply` that way.
- In Claude Code, suggest this plugin's option "Run read-only kirak commands
  without asking" (in `/config`) instead of permission rules. On Windows without
  Git Bash, a rule does not match `.venv\Scripts\kirak.exe`. The developer turns
  the option on; never change it for them.
- The plugin bundles a `kirak-dev` MCP launcher (`--read-only --features
  facts,debug` by default: 13 read-only facts and debugging tools). Installing
  `kirak[dev-mcp]` in the project's environment activates it after a reconnect
  (or new session). For `deploy` tools or `kirak_fmt`, register
  `kirak dev mcp` manually (`uv run kirak dev mcp` or `python -m kirak dev mcp`)
  without `--read-only`.

## Verify

- `kirak validate --strict --json` has no errors.
- `kirak env --json` shows every required variable as set.
- `kirak db status --json` shows nothing pending.
- The app starts and `GET /docs` answers.
