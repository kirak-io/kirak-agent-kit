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

## 1. Existing project or new one?

- A `kirak.json` somewhere at or above the current folder: this is a Kirak
  project. Read its `AGENTS.md`, then run `kirak info --json` for the version,
  modules, models and whether the exported schemas in `.kirak/` are current.
  Skip to step 4.
- No `kirak.json`: create the project in step 2 and 3.

## 2. Environment and Kirak

Create the project's own environment and install Kirak into it, never
globally. Ask the developer which database they use; Kirak supports
PostgreSQL and MySQL.

- uv: `uv init --bare`, then `uv add "kirak[postgres]"` (or `kirak[mysql]`).
- venv: `python -m venv .venv`, then install with the venv's pip:
  `.venv/bin/pip install "kirak[postgres]"` (Windows:
  `.venv\Scripts\pip install "kirak[postgres]"`).

Modules and providers need pip extras. Do not guess them: after the first
install, `kirak modules --json` and `kirak providers MODULE TYPE --json` give
the `install_hint` for each, and `kirak validate` reports a missing extra.

## 3. Create the project in this folder

```
kirak new --here --database postgres
```

`--here` keeps existing files and writes `kirak.json`, a sample model,
`hooks/`, `migrations/`, `AGENTS.md`, `.kirak/` schemas, `.env.example` and
editor settings. Read the generated `AGENTS.md`: it is written by this Kirak
version and is the project's baseline for every agent.

The sample model is a starting point, not a pattern to copy: apply the
`kirak-access-control` rules to it before building on it.

## 4. Secrets and settings

- Settings go in `kirak.json`: database host, port, name and user, module
  sections, provider instances. App-specific settings go under `custom`
  (read at runtime as `kirak.manifest.custom`).
- Only secrets go in `.env` (never committed). Run `kirak env --json`: it lists
  every variable this project needs, what it is for, whether it is required
  and whether it is set -- never its value. Create `.env` from
  `.env.example` and fill in the missing names. Generate keys locally; never
  print a secret back to the developer.

## 5. Database and first run

1. Make sure the database named in `kirak.json` exists and the password is in
   `.env`.
2. `kirak db init` -- generates and applies the first migration (only once;
   later changes use the `kirak-migrations` workflow).
3. Wire hooks: `main.py` passes `on_kirak_ready=...` to `create_kirak_app` and
   that callback registers the hooks in `hooks/`.
4. Run the app with the environment's uvicorn: `uvicorn main:app --reload`.
5. `GET /docs` on the running app describes its API for agents and frontends.

## 6. Optional: faster facts in the coding tool

- Read-only `kirak` commands (`info`, `modules`, `providers`, `catalog`,
  `schema --print`, `env`, `validate`, `db status`,
  `db makemigrations --dry-run`) never change anything. The developer may
  allow them in the coding tool's permission settings so they run without a
  prompt. Never allow `db migrate`, `db reset` or `db init` that way.
- The dev MCP server (`kirak dev mcp`, extra `kirak[dev-mcp]`) exposes the same
  facts as tools, plus the running app's recent errors and request traces.
  Offer it; if the developer agrees, install the extra in the project's
  environment and add the server to the tool's MCP config with the project's
  own command (`uv run kirak dev mcp`, or the venv's
  `python -m kirak dev mcp`). A server added during this session needs one
  reconnect (or a new session) before its tools appear.

## Verify

- `kirak validate --strict --json` has no errors.
- `kirak env --json` shows every required variable as set.
- `kirak db status --json` shows nothing pending.
- The app starts and `GET /docs` answers.
