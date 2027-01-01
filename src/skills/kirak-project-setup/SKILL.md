---
name: kirak-project-setup
description: Start or open a Kirak backend project. Use when the developer asks for a new Kirak API or backend, when a folder should become a Kirak project, when there is a kirak.json but no working environment yet, or when you need to know how to run this project's kirak, set up .env, or run it locally.
---

# Set up a Kirak project

Kirak serves a REST API (plus auth, GraphQL and modules) from JSON files:
`kirak.json` for configuration, `models/*.json` for data and access rules,
`agents/*.json` for AI agents. Python is only for the logic that is really the
app's own (hooks, custom routes, custom providers).

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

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
