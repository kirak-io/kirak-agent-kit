---
name: kirak-model-design
description: Design or change Kirak models (models.json or models/*.json). Use when adding a model, table or entity, adding, renaming or removing a field, adding a relationship between models, or deciding field types, required, unique, searchable, soft delete or internal models in a Kirak project.
---

# Design Kirak models

A Kirak model is JSON: `schema` (the data) and `access` (who may do what).
Kirak creates the table, the REST and GraphQL endpoints, validation and
migrations from it. There is no generated code to edit.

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

- `kirak schema --print model` -- every key a model file accepts, with
  its type, default and description: field types, field properties, model
  properties. Read it instead of assuming.
- `kirak info --json` -- the models the project already has and how they are
  laid out (`models/` directory or a single `models.json`).

## Layout and naming

- Prefer one file per model: `models/<name>.json`, named by the model. Keep the
  `"$schema"` key the project's other model files use, so editors validate it.
- Model and table names: plural snake_case (`order_items`). Field names: snake
  case. Relationship fields end in `_id`.
- Do not declare the fields Kirak manages itself (`id`, timestamps, and
  soft-delete); the schema lists them (including `or` and `or_groups`) as
  reserved. Kirak uses UUIDv7 IDs by default, so foreign-key fields take the
  related model's ID type.

## Designing the schema

- **Required vs optional.** Mark a field `required` only when a row is
  meaningless without it. Give optional fields a sensible `default`.
- **Ownership fields** (`user_id`, `organization_id`, ...) are set by the
  access rule's condition on create (ownership injection) -- do not make
  clients send them. Design them together with `kirak-access-control`.
- **Money:** a decimal type with explicit precision and scale, never float.
- **Enumerations:** `enum` on a string field instead of free text when the set
  of values is known (statuses, categories).
- **`unique`** for natural keys (a slug, an SKU, an email in your own table).
- **Indexes (required):** every model must declare at least one `indexes`
  entry (missing it fails validation with `index_missing`). Index the columns
  your queries, access conditions, and `ORDER BY` clauses filter or sort by.
- **`searchable`** only on text the users actually search; it widens full-text
  search, not filtering (every field can be filtered).
- **Relationships:** put the foreign key on the "many" side (`comments.post_id`
  -> `posts`) and declare it with the relationship keys the schema describes,
  so GraphQL can join it. Many-to-many is its own model with two foreign keys.
- **`soft_delete`** for anything users might want back or that other rows
  refer to; hard delete (`destroy`) stays admin-only.
- **`internal: true`** for server-only tables (audit logs, job state, tokens):
  a table with no public endpoints, used from hooks and jobs.
- **Secrets never go in a model** as plain fields readable by users. A
  credential the app must store belongs in `.env`; per-user sensitive data
  gets field-level rules (`access.fields`).
- **Tenant isolation:** set the model's `tenant` key (for example
  `"tenant": "company_id"`) rather than hand-wiring claims; see
  `kirak-access-control`.
- **Computed values** (a count, a total, a word count) are not stored unless
  they must be queried or sorted: compute them in an `after_fetch` hook, or
  aggregate with `kirak.graphql()` (see `kirak-custom-logic`).

## Every model is secured

Write the `access` block in the same edit as the schema -- a model without one
denies everything, and `kirak validate --strict` rejects it. Follow
`kirak-access-control`.

## Changing an existing model

- Adding a nullable or defaulted field is safe. Adding a required field to a
  table with rows needs a default (or a data step) -- say so to the developer.
- Renaming a field: set `renamed_from` on the new field so `makemigrations`
  renames the column in place instead of dropping and re-adding it. Removing
  a field or model drops data; confirm with the developer before doing it, and
  review `data.drops` (`kirak-migrations`).
- Changing a type may fail on existing data; check the dry-run SQL.

## Workflow

1. Draft the model in memory, then check it without writing:
   `kirak validate models --file draft.json --json`,
   `kirak validate --override model:<name>=draft.json --json`, or Dev MCP
   `kirak_validate(drafts={"model:<name>": ...}, strict=True)`.
2. Write the file.
3. `kirak validate --strict --json` -- fix every problem by its `code`.
4. Continue with `kirak-migrations`.

## Verify

- `kirak validate --strict --json` reports no errors.
- `kirak db makemigrations --dry-run --json` shows exactly the change you
  intended (new table, new column) and nothing else.
