---
name: kirak-deploy
description: Deploy a Kirak backend to Kirak Studio or an instance (edge, essential, elastic, dedicated, own-cloud), authenticate with Studio, push secrets, check deploy or app logs, or inspect deployed migrations. Use when the developer asks to deploy, log in to Studio, check deploy status/logs, push .env secrets, claim a preview, or switch an instance type.
---

# Deploy a Kirak project

Kirak deploys to Kirak Studio (and your own cloud through Studio) with
non-blocking commands designed for scripts and agents. Only deploy when the
developer asks, and never choose paid plans, instances, or data loss on their
behalf.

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

## 1. Login only when deploying to an account

- **First deploy without an account (unclaimed preview)**: `kirak deploy --no-input --no-wait --json` works **without logging in** and returns a temporary live URL plus `claim_url` (`kirak deploy claim-code` prints the code). Do **not** run `kirak login` or `kirak deploy --options` first unless the user asks to deploy to their Studio account, choose a paid instance/plan, or already has a linked `.kirak/project.json`.
- **Account login (non-blocking)**: when login *is* needed, `kirak login --no-wait --json` (or Dev MCP `kirak_login`) starts a browser login and returns `verification_uri` and `user_code`. Show both to the developer, then run `kirak login --wait --json` (or `kirak_login(wait=true)`) until status is `authenticated`. Never run plain `kirak login` in an agent shell (it blocks for up to 15 minutes).

## 2. Pre-flight before deploying

1. `kirak validate --strict --code --json` -- no errors.
2. `kirak db makemigrations --check --json` -- `kirak deploy` stops with
   `models_not_migrated` if models changed without a migration.
3. For Edge targets, check `kirak catalog --json` (`workers.supported` on
   configured providers) and ensure the scheduler is not in a socket-based
   mode.
4. Check available places and pricing first when creating a new instance:
   `kirak deploy --options --json` (or `kirak_deploy_options`).

## 3. Deploy and handle stops

Run non-interactively with `--no-input --no-wait --json` (or Dev MCP
`kirak_deploy(wait=false)`):

- Returns `data.job_id`: poll `kirak logs --deploy JOB_ID --json` (or
  `kirak_logs(deploy_id=...)`) until the state is final (`validated`,
  `rejected`, or `failed`).
- If a problem carries `next`, run that exact command next.
- **Never retry a refusal as-is.** If Studio returns `data.needs`
  (`HOST_REQUIRED`, `INSTANCE_REQUIRED`, `DATA_LOSS_BLOCKED`, `STUDIO_AHEAD`):
  show the developer `data.needs.question` and `data.needs.choices` (with
  prices and `run_first`), and wait for their choice.
- **`DATA_LOSS_BLOCKED`**: list every dropped table/column to the developer;
  pass `--allow-data-loss` (`allow_data_loss=true`) only after an explicit yes.
- **`STUDIO_AHEAD` / `DEPLOY_AHEAD`**: run `git pull` (let the user merge any
  Studio PR first) and redeploy; pass `--discard-studio-changes` only when
  asked.
- **Unclaimed preview**: share `claim_url` with the developer and tell them
  `kirak deploy claim-code` prints their claim code (`kirak_claim_code`). Do
  not redeploy custom Python until claimed (answers `403 INSTANCE_NOT_CLAIMED`).

## 4. Instances, secrets, and logs

- Target an instance with `--instance NAME` and set a new instance's tier with
  `--type` (and `--size`, `--cloud`, `--region` when applicable).
- Push secrets when needed: `kirak env push --instance NAME --json` (or
  `kirak_env_push`); relay any `MISSING_KEYS` names verbatim without printing
  values.
- Read live app logs: `kirak logs --app --instance NAME --json` (or
  `kirak_logs(app=true, instance=...)`).
- Check deployed migrations: `kirak db status --deployed --instance NAME --json`.
- Switch an existing paid instance's size/type: `kirak instance-type`.

## Verify

- `kirak logs --deploy JOB_ID --json` reports a final live state.
- `kirak db status --deployed --instance NAME --json` shows no pending or
  modified migrations.
