---
name: kirak-deploy
description: Deploy a Kirak backend to Kirak Studio or an instance (edge, essential, elastic, dedicated, own-cloud), authenticate with Studio, push secrets, check deploy or app logs, or inspect deployed migrations. Use when the developer asks to deploy, log in to Studio, check deploy status/logs, push .env secrets, claim a preview, or switch an instance type.
---

# Deploy a Kirak project

Kirak deploys to Kirak Studio (and your own cloud through Studio) with
non-blocking commands designed for scripts and agents. Only deploy when the
developer asks, and never choose paid plans, instances, or data loss on their
behalf.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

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
