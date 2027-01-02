---
disable-model-invocation: true
description: Deploy this Kirak project to Kirak Studio step by step -- pre-flight checks, options/pricing, non-blocking deploy, and log polling.
argument-hint: [instance name or target notes]
---

Deploy this Kirak project: $ARGUMENTS

Use the `kirak-deploy` skill. Steps:

1. Run pre-flight checks: `kirak validate --strict --code --json` and
   `kirak db makemigrations --check --json`. Fix any errors or unmigrated
   models first.
2. For a **first deploy without an account**, skip login and go straight to
   step 3 (creates an unclaimed preview with a `claim_url`). Only if deploying
   to a Studio account or choosing a plan/instance: check login
   (`kirak login --no-wait --json` if needed) and options/pricing
   (`kirak deploy --options --json`).
3. Confirm the target instance/type with the developer, then deploy with
   `kirak deploy --no-input --no-wait --json` (or `kirak_deploy(wait=false)`).
4. Handle any `data.needs` (`HOST_REQUIRED`, `INSTANCE_REQUIRED`,
   `DATA_LOSS_BLOCKED`, `STUDIO_AHEAD`) by showing choices to the developer --
   never confirm data loss or paid purchases yourself.
5. Poll `kirak logs --deploy JOB_ID --json` until the deploy reaches a final
   state.
