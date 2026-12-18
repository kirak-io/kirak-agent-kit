---
name: kirak-upgrade
description: Upgrade a Kirak project to a newer installed version of Kirak -- check version compatibility, preview file diffs, update kirak_version, and check for new Kirak tables to migrate. Use when kirak_version in kirak.json is behind the installed Kirak or after upgrading the kirak package.
---

# Upgrade a Kirak project

When the installed `kirak` package is newer than `kirak_version` in
`kirak.json`, Kirak computes the exact config and schema upgrades without
touching your database or running project code.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

## 1. Check what needs upgrading

Run `kirak upgrade check --json` (or Dev MCP `kirak_upgrade_check`). It reports:

- `kirak_version` in `kirak.json` vs. the installed Kirak version;
- ordered upgrade steps and their file edits as diffs;
- problems that remain after those edits;
- Kirak built-in tables not yet in `migrations/` and stale `.kirak/` schemas.

Nothing is written by `upgrade check`.

## 2. Preview and apply

1. Review the diffs with the developer: `kirak upgrade --json` (dry run) or
   `kirak upgrade check --json`.
2. Apply the file updates (with developer confirmation): `kirak upgrade --apply`.
3. Re-export schemas if stale: `kirak schema`.
4. If Kirak added built-in tables, run the `kirak-migrations` workflow
   (`kirak db makemigrations --dry-run --json`, then `makemigrations` +
   `migrate`).

## Verify

- `kirak upgrade check --json` reports the project is current.
- `kirak validate --strict --code --json` and `kirak db makemigrations --check --json`
  report no errors.
