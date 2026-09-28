---
name: kirak-custom-provider
description: Write a Kirak provider for a vendor or service that Kirak has no built-in provider for -- a new email or SMS gateway, push or chat service, payment processor, storage backend or job queue. Use when the developer names an integration and kirak providers does not list it.
---

# Write a Kirak provider

When no provider fits, the Kirak way is a provider class behind the module --
not a vendor call inside a hook. The rest of the app then uses the module as
if the provider were built in, and switching to a built-in one later is a
`kirak.json` change.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

## 1. Confirm there is no provider

- `kirak providers MODULE --json` (all kinds) -- built-in, installed
  third-party and installable ones. Check the capabilities too: a generic
  provider (an SMTP server, a generic webhook) may already cover the vendor.
- Ask the developer before writing a provider when a close built-in exists.

## 2. Learn the contract for this module

- `kirak modules MODULE --json` lists the module's provider kinds.
- The guide is https://kirak.io/docs/contributing/adding-a-provider: the base
  class and register call for each module and kind, the constructor contract,
  `SECRET_FIELDS`, error handling, and the credential check. The module's own
  docs page has a worked example and the methods its base class requires.

## 3. Write the class

- One module file (for example `providers/textbridge.py`), a class that
  subclasses the module's provider base class for that kind.
- `TYPE_NAME`: the lowercase type users write in `kirak.json`.
- `SECRET_FIELDS`: every credential; Kirak reads them from the environment
  variables the guide describes and rejects them in `kirak.json`. Settings
  that are not secret (base URL, timeout, sender name) come from the
  instance's `kirak.json` entry through `config`.
- Call `self._require(...)` in the constructor for required fields.
- Implement the base class's methods only. Raise `KirakException` with a
  stable code on failure; never return an error dict.
- The vendor SDK or HTTP client is imported here and nowhere else in the app.
- Implement `check()` so the credentials can be verified.

## 4. Register and configure

1. Register the class in `on_kirak_ready` with the module's
   `register_provider` (the guide shows the exact call per module).
2. Add an instance to the module's section in `kirak.json` with your `type`,
   and make it the default or name it where it is used. Add the module to
   `modules` if it is not enabled.
3. `kirak env --json` now lists the new secret names; put the values in `.env`.

## 5. Use it through the module

Call the module (`kirak.notifications.send_sms`, ...) from hooks and jobs,
exactly as with a built-in provider. Never instantiate the provider class in
application code.

## 6. Test without the real service

Test the provider with its HTTP calls mocked (the project's test setup, e.g.
`pytest` with `httpx` mocking), and never send real messages or charges while
building.

## Verify

- `kirak validate --strict --json` reports no errors (the type resolves, no
  secret in `kirak.json`).
- `kirak env --json` shows the provider's secrets as set.
- The provider's tests pass, and a call through the module reaches it.
- No other project file imports the vendor SDK or calls its API.
