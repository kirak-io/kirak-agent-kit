---
disable-model-invocation: true
description: Review this Kirak project (models, access rules, Python data access, config, migrations) and report findings without changing anything.
---

Review this Kirak project. If a `kirak-reviewer` subagent is available, hand
the review to it; otherwise do it yourself, reading files and running only
read-only `kirak` commands with `--json`. Do not change any file.

## Kirak review checklist

Run the facts first and include their problems in the report:
`kirak validate --strict --code --json`, `kirak db makemigrations --dry-run --json`,
`kirak db status --json`, `kirak env --json`, `kirak fmt --check`.

**Models and access** (every file in `models/`)
- Every model has an `access` block and at least one `indexes` entry; nothing relies on "no block".
- Every read operation that exposes owned rows (`fetch`, `search`, `count`,
  `exists`) carries the same owner or tenant condition as the writes.
- `create` rules on owned data carry the ownership condition (injection).
- `destroy`, `upsert` and `restore` are admin-only unless there is a reason.
- No write is open to guests or `*`.
- Sensitive fields have `access.fields`; server-only tables are `internal`.
- `system` rules exist only for operations background code actually uses.

**Data access in Python** (hooks, routes, jobs, providers)
- No own database connection, driver or ORM import; no `execute_query` or
  `execute_many` (raw SQL skips access rules). Joins and aggregates use
  `kirak.graphql()`.
- Jobs and scripts set an identity before calling Kirak (`run_as` on the
  task, `user_context(...)` in a script); no route uses `as_system()`; nothing
  opens a model to guests to work around a missing identity.
- Vendor SDKs are used only inside Kirak provider classes; every integration
  goes through a module and a provider.

**Configuration**
- Settings live in `kirak.json` (`custom` for app settings); only secrets in
  `.env`. No secret value in `kirak.json`, code, logs or committed files.
- `kirak env --json` shows every required variable as set.
- Enabled modules have their providers configured and extras installed.

**Migrations**
- The dry run shows no unmigrated changes; nothing pending or modified.
- No applied migration was edited; destructive SQL was confirmed.

**Framework boundary**
- Nothing under the installed `kirak` package was changed or monkeypatched.

Report findings grouped by severity (must fix / should fix / note), each with
the file, what is wrong, and the fix. Change nothing unless asked.

$ARGUMENTS
