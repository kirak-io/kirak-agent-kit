---
name: kirak-migrations
description: Create, review and apply database migrations in a Kirak project after models change. Use after adding or changing a model or field, when the developer says update the database, migrate, apply the schema, or asks about pending migrations, and before any destructive database command.
---

# Kirak migrations

Kirak generates SQL migrations from the difference between the model files and
the last snapshot in `migrations/`. You review the SQL, then apply it. Never
write the schema change by hand and never connect to the database yourself.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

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
