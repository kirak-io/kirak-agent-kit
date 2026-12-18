---
applyTo: "kirak.json,kirak.local.json,models/**/*.json,agents/*.json,mcp/*.json,integrations/*.json,src/**/*.py"
---

# Kirak project

This is a Kirak project: the REST API, auth and modules come from `kirak.json`,
`models/*.json`, `agents/*.json` and `mcp/*.json`. Read `AGENTS.md` and
`KIRAK.md` first, and use the `kirak-*` skills for anything you build.

- Run the project's own `kirak` (`uv run kirak`, or the virtual environment's)
  and ask it for facts with `--json` instead of guessing.
- After every edit of a Kirak file: `kirak validate --strict --code --json`, fix
  every problem by its code. After a model change: preview the migration with
  `kirak db makemigrations --dry-run --json` before generating it.
- Kirak first: configuration, models and access rules, modules and providers,
  hooks, then custom routes; plain Python last.
- Data only through the kirak facade and `kirak.graphql()` -- never an own
  database connection or raw SQL. Own routes run as their caller; jobs as
  guest unless the task sets `run_as`. Never use `as_system()` to fix a
  permission error: fix the model's `access` rules.
- Check `kirak providers MODULE --json` before writing integration code; if
  none fits, write a Kirak provider.
- Settings in `kirak.json` (`custom` for app settings), only secrets in `.env`.
- Every model gets an explicit `access` block.
- Never change the installed Kirak package.
