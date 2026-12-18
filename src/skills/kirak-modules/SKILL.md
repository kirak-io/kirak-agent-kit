---
name: kirak-modules
description: Use Kirak's modules -- payments, notifications (email, SMS, push, chat, webhooks), file storage, background jobs and schedules, AI, vector search, monitoring -- and pick and configure their providers. Use when the app needs to charge, email, text, upload, schedule, call an LLM or search embeddings, before writing any integration code.
---

# Kirak modules and providers

Kirak ships the integrations most apps need as modules. Each module has
**providers** (Stripe, SMTP, S3, Redis, ...) configured as named **instances**
in `kirak.json`. Using them keeps secrets, retries, webhooks, hooks and access
rules consistent -- which is why you never call a vendor SDK directly.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

<!-- kirak:include module-map -->

## 1. Find the module and its providers

- `kirak modules --json` -- every module, whether it is installed and enabled.
- `kirak modules NAME --json` -- one module in full: its `kirak.json` section,
  operations, hook events and what each receives, provider kinds, API notes.
  Each operation has its `params` (a JSON Schema: types, `required`, allowed
  values, defaults), its `effect` (`read`, `write`, `destructive`) and
  `providers` (the provider types that support it; `null` means all).
- `kirak providers NAME --json` -- its providers: built-in, installed
  third-party, and not-yet-installed ones with an install hint.
- `kirak providers NAME TYPE --json` -- one provider: settings (type, default,
  required), secrets and the environment variable each is read from, its pip
  extra, capabilities, and a ready `kirak.json` example.

## 2. Choose a provider

- Choose by **capabilities** and the developer's accounts, not by name. If the
  developer named a vendor, check that it exists as a provider type.
- A vendor with no provider: do not call it from a hook. Write a Kirak
  provider (`kirak-custom-provider`), configure it like a built-in one, and use
  the module.

## 3. Configure it

1. Add the module to `modules` in `kirak.json` (auth is always on).
2. Add an instance under the module's section, from the provider's
   `kirak.json` example: `"providers": {"<instance>": {"type": "<type>", ...}}`
   and point `default_provider` at it (note: `integrations` has no
   `default_provider` and infers `type` from `profile`). Instance names are
   yours (`main`, `transactional`); code and requests select an instance by
   that name.
3. Install the provider's pip extra into the project's environment (the
   `install_hint` from `kirak providers`).
4. Secrets: `kirak env --json` now lists the new variables. Put the values in
   `.env` under exactly those names. Never in `kirak.json`, never in code.
5. Per-environment differences (test keys, a local SMTP catcher) go in
   `kirak.local.json`, not in code branches.
6. **Migrate.** Enabling a module can add Kirak's own tables for it (an inbox,
   job queue, payment records). Run the `kirak-migrations` workflow after
   changing `modules`: `kirak db makemigrations --dry-run --json` shows them.

## 4. Use it

- From Python: the module on the facade (`kirak.notifications.send_email`,
  `kirak.payments.initiate_payment`, `kirak.storage.upload_image`,
  `kirak.scheduler.enqueue`, ...), with one params dict. Build that dict from
  the operation's `params` in `kirak modules NAME --json`, never from memory
  or a vendor's API docs: send every `required` key with the declared type
  (amounts are integers in the smallest currency unit). A key marked
  `x-kirak-providers` is read only by those provider types; use it only when
  the instance you call is one of them.
- Check the operation's `providers` against the configured instance's type
  before relying on it; an unsupported operation answers `NOT_SUPPORTED`.
- The running app's `GET /docs` shows the module's endpoints with their body
  fields, and `openapi.json` their request schemas.
- React to module events with hooks (`@kirak.payments.hook("after_webhook")`,
  `@kirak.auth.hook("after_register")`), not by polling.
- Notifications use declared event types and `send_inbox` for in-app inbox
  messages; auth provides `kirak.auth.issue_code` / `consume_code` for step-up
  verification in custom routes; payments provides `ensure_plan` for billing
  plans. Expect lowercase status values in module responses.
- Payment webhooks are verified by the module; handle the provider-neutral
  event in `after_webhook` and update your models with the facade. Code that
  runs there acts as `system`, so the models it writes need a `system` rule.
- Anything slow or that must not be lost (emails after an action, external
  syncs) goes through the scheduler: enqueue a job from the hook.
- Jobs run as guest unless the task sets `run_as="system"` or
  `run_as="caller"` (guardrail 3).

## Verify

- `kirak validate --strict --json` reports no errors (unknown modules or
  provider types, missing extras, secrets in `kirak.json` all show here).
- `kirak env --json` shows every required variable as set.
- `kirak db makemigrations --dry-run --json` reports no changes (migrations
  generated and applied).
- No project code imports the vendor's SDK outside a provider class.
