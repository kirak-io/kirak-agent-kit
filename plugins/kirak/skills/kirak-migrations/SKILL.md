---
name: kirak-migrations
description: Create, review and apply database migrations in a Kirak project after models change. Use after adding or changing a model or field, when the developer says update the database, migrate, apply the schema, or asks about pending migrations, and before any destructive database command.
---

# Kirak migrations

Kirak generates SQL migrations from the difference between the model files and
the last snapshot in `migrations/`. You review the SQL, then apply it. Never
write the schema change by hand and never connect to the database yourself.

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

## The workflow

1. **Validate first.** `kirak validate --strict --json` must have no errors;
   a migration from invalid models is wrong.
2. **Preview.** `kirak db makemigrations --dry-run --json`. `data.changes`
   says whether anything changed; the SQL for both databases and `notes`
   (new table, new field, dropped field, type change) are listed. Nothing is
   written and no database is needed.
3. **Review the SQL** against what you meant to change. Stop and ask the
   developer when it contains:
   - a dropped table or column, or a rename (which is a drop plus an add) --
     that deletes data;
   - a type change on a column that holds data;
   - a new required column on a table that already has rows, with no
     default.
4. **Generate** with a descriptive name: `kirak db makemigrations add-comments`.
5. **Apply** to the local development database: `kirak db migrate`.
6. **Check:** `kirak db status --json` -- nothing pending, nothing modified.

A brand-new project uses `kirak db init` once instead of steps 4-5; after that,
always `makemigrations` + `migrate`.

## Rules

- **Never edit an applied migration.** `kirak db status` reports it as
  modified. Make a new migration instead.
- **Only the local development database.** Before `kirak db migrate` against
  any database that is not local (staging, production, a shared host), ask the
  developer and show them the SQL.
- **Never run `kirak db reset`** unless the developer explicitly asks for it,
  and only on a local database. It drops every table.
- **No hand-written DDL through Python or a database client.** If a change
  needs custom SQL (a special index, a data backfill), put it in the generated
  migration file before applying it and tell the developer.
- **Keep both engines in mind.** Each migration carries MySQL and PostgreSQL
  SQL; only the one matching `kirak.json` runs. Review the one the project
  uses; if the developer deploys to the other engine too, review both.
- Commit the migration files and `models_snapshot.json` together with the
  model change.

## When something fails

- `no_snapshot` from the dry run: the project has never been initialised; use
  `kirak db init`.
- The database refuses the SQL (for example existing rows violate a new
  constraint): do not edit the applied files; fix the data or the model with
  the developer, then generate a new migration.
- Connection errors: check the `database` section of `kirak.json` and that
  `kirak env --json` shows the database password as set. Do not print it.

## Verify

- `kirak db makemigrations --dry-run --json` reports `"changes": false`.
- `kirak db status --json` reports no pending and no modified migrations.
