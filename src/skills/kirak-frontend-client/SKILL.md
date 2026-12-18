---
name: kirak-frontend-client
description: Build a frontend, mobile app or API client against a Kirak backend -- React, Vue, Svelte, TypeScript, Flutter or any HTTP client. Use when code must call a Kirak API (often from another repository without Kirak installed), log users in, list, filter, paginate or change records, or handle Kirak's response envelope and errors.
---

# Build a client for a Kirak API

A running Kirak app describes itself: `GET /docs` is Markdown written for
agents, `GET /openapi.json` is the machine contract. Work from those, not
from guesses about URLs or shapes. No Kirak install is needed for this.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

In a client repository without Kirak, "Running Kirak" above does not apply:
use the running app's `GET /docs` and `GET /openapi.json` instead.

## 1. Read the API first

- `GET <base url>/docs` -- conventions, authentication, every model with its
  fields and who may call which operation, modules and custom routes. Read it
  before writing any code. (If it answers 404, `/docs` is turned off in that
  app's `kirak.json`; ask for it or for `/openapi.json`.)
- `GET <base url>/openapi.json` -- generate a typed client with the
  ecosystem's usual generator (for TypeScript, openapi-typescript or similar)
  instead of writing types by hand. The `x-kirak-*` extensions carry access
  rules and rate limits.

## 2. Handle Kirak's conventions

- **Response envelope:** every response, success or error, has the same
  envelope (status code, status, message, data, pagination). Unwrap `data` in
  one place; branch on the envelope's status, not only the HTTP code.
- **Errors:** show the envelope's message; handle validation errors per field
  when the envelope carries them; 401 means refresh or log in again, 403 means
  the role or row rules deny it (do not retry).
- **Auth:** log in through the auth endpoints `/docs` lists (password, email/SMS
  code, or social); access tokens are short-lived (15 minutes by default) and
  refresh uses the refresh token or cookie (`auth.refresh_cookie_name`) before
  expiry. Pass API keys as `Authorization: Bearer kirak_...`. Email verification
  links open a page that `POST`s the token (`POST /auth/verify-email`). Never
  store tokens where scripts from other origins can read them.
- **IDs & Lists:** IDs are UUID strings by default. `fetch` returns 10 rows per
  page by default with `pagination.has_more`; use the pagination and filter
  parameters `/docs` describes (unknown filter keys return `400 VALIDATION_ERROR`)
  and never fetch everything to filter in the browser.
- **Private files:** request signed storage URLs from the backend endpoint
  listed in `/docs` rather than exposing raw bucket paths.
- **Rate limits:** respect the rate-limit headers; back off on 429.
- **Roles:** show or hide actions per role using the access rules in `/docs`,
  but never rely on the UI for security -- the API enforces it.

## 3. Keep the backend boundary

The client never talks to the database or a vendor directly (payments,
uploads, email): it calls the Kirak endpoints for them, as `/docs` lists.
If an endpoint is missing, that is a backend change (a model rule, a hook, a
route) -- tell the developer rather than working around it in the client.

## Verify

- The generated client compiles against the app's current `/openapi.json`.
- Login, one list with pagination and one create succeed against the running
  app; a call the role may not make shows the 403 message.
