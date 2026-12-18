---
name: kirak-integrations
description: Connect users' third-party SaaS accounts (GitHub, Slack, Jira, Google, HubSpot, etc.) using Kirak's integrations module -- OAuth2, client credentials, API-key integrations, multi-site connections, and webhooks. Use when users connect their own external accounts or when calling external REST/GraphQL APIs via profile-driven integrations.
---

# Kirak integrations module

Use `integrations` when your app connects to **users' own third-party accounts**
or profile-driven external APIs (OAuth2, client credentials, API keys,
webhooks). Use a module provider (`payments`, `notifications`, `storage`) when
the app itself has one configured service account (see `kirak-modules`).

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

## 1. Check built-in profiles and module facts

- `kirak modules integrations --json` -- settings, operations, hooks, and
  webhook handling.
- `kirak catalog --json` -- bundled `integration_profiles` and their declared
  `secrets` (`label` and `where` to get them).
- `kirak integrations list --json` -- declared integration instances and
  whether their secrets are set.

## 2. Configure in `kirak.json`

1. Add `"integrations"` to `modules` in `kirak.json`.
2. Add named instances under `integrations.providers.<name>` referencing a
   `profile` (for example `"github": {"profile": "github", "client_id": "..."}`).
   - Do **not** set `integrations.default_provider` (`kirak validate` rejects it).
   - Do **not** repeat `type` when `profile` is set (Kirak infers `oauth2` or
     `api_key` from the profile).
   - For app-level OAuth tokens without a user, set `"grant": "client_credentials"`
     (when the profile supports it).
3. Put client secrets, private keys, and webhook secrets in `.env` under the
   names `kirak env --json` lists.
4. Run `kirak-migrations` after enabling `integrations` (adds
   `integration_connections` and `integration_webhook_events`).

## 3. Use in Python and routes

- Call `kirak.integrations.client(name)` (with `caller` / user context for
  per-user OAuth2, or no user for `client_credentials` / `api_key`).
- Built-in routes handle `/integrations/{name}/connect`, OAuth callbacks,
  multi-site selection (`/connections/{id}/site`), and verified webhooks.
- Webhook handlers run via `run_webhook_handlers()` and retry failed events
  via `retry_webhook_events()` in a scheduled job; keep handlers idempotent.

## Verify

- `kirak validate integrations --json` and `kirak validate --strict --code --json`
  report no errors.
- `kirak env --json` shows all integration secrets as set.
- `kirak integrations check NAME --json` succeeds for configured credentials.
