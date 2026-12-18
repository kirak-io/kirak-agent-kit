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
   says whether anything changed; `data.drops` lists removed tables/columns,
   `data.refused` lists unsafe changes (`unsafe_change`), and `notes` summarizes
   the diff. Nothing is written and no database is needed (even on a brand-new
   project).
3. **Review the SQL** against what you meant to change. Stop and ask the
   developer when it contains:
   - `data.drops` (a dropped table or column -- pass `--allow-data-loss` only
     after the developer agrees to lose that data);
   - a field rename without `renamed_from` (which drops and re-adds instead of
     renaming in place);
   - `data.refused` / `unsafe_change` (type change, nullability/default/unique
     change): use `--review` to write a `-- kirak: needs review` file and
     finish the data migration by hand.
4. **Generate** with a descriptive name: `kirak db makemigrations add-comments`
   (or `kirak db makemigrations` on a new project for `initial`).
5. **Apply** to the local development database: `kirak db migrate` (or start
   with `kirak run --migrate`).
6. **Check:** `kirak db status --json` -- nothing pending, nothing modified.
   For a deployed instance: `kirak db status --deployed --instance NAME --json`.

In CI, `kirak db makemigrations --check --json` exits 1 (`models_not_migrated`)
if models changed without a migration.

## Rules

- **Never edit an applied migration.** `kirak db migrate` refuses modified
  applied migrations (`migration_modified`) and transaction control statements
  (`migration_statement_refused`). Make a new migration instead.
- **Only the local development database.** Before `kirak db migrate` against
  any database that is not local (staging, production, a shared host), ask the
  developer and show them the SQL.
- **Never run `kirak db reset`** unless the developer explicitly asks for it,
  and only on a local database. It drops every table.
- **Custom SQL uses `--empty`.** For data fixes, extra indexes, or constraints
  models cannot express, run `kirak db makemigrations NAME --empty` instead of
  editing a generated model migration.
- **Keep all engines in mind.** Each migration carries MySQL, PostgreSQL, and
  SQLite SQL; only the one matching `kirak.json` runs.
- Commit the migration files and `models_snapshot.json` together with the
  model change. If git conflicts on `migrations/models_snapshot.json`, run
  `kirak db makemigrations --merge`.

## When something fails

- `no_snapshot` from the dry run: migration files exist without their
  `migrations/models_snapshot.json`; restore the snapshot from git rather than
  regenerating.
- `drops_need_confirmation`: confirm each item in `data.drops` with the
  developer before re-running with `--allow-data-loss`.
- `unsafe_change`: use `--review`, write the data backfill/transition, and
  remove the `-- kirak: needs review` marker before migrating.
- The database refuses the SQL (for example existing rows violate a new
  constraint): do not edit the applied files; fix the data or the model with
  the developer, then generate a new migration.
- Connection errors: check the `database` section of `kirak.json` and that
  `kirak env --json` shows the database password as set. Do not print it.

## Verify

- `kirak db makemigrations --dry-run --json` reports `"changes": false`.
- `kirak db status --json` reports no pending and no modified migrations.
