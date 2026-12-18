---
disable-model-invocation: true
description: One-screen status of this Kirak project -- version, modules, models, env vars set or missing, migrations, validation problems.
---

Give a short status of this Kirak project. Run the project's own `kirak`
(read-only commands only, each with `--json`): `info`, `env`, `db status`,
`db makemigrations --check`, `upgrade check`, `validate --strict --code`. Report
in one screen:

- Kirak version (`kirak_version` vs installed; any `upgrade check` steps),
  enabled modules, models, agents, MCP servers; stale `.kirak/` schemas.
- Environment variables: which required ones are missing (names only, never
  values).
- Migrations: applied, pending, modified; whether models have unmigrated
  changes (`db makemigrations --check --json`).
- Validation: errors and warnings with their codes.

End with the next action to take, if any. Change nothing.
