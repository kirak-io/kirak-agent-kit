---
name: kirak-access-control
description: Write or review who can read and change data in a Kirak project -- the access block of a model, roles, row-level conditions like owner-only or tenant isolation, public read, admin-only, field-level visibility, and custom JWT claims. Use whenever a model is created or changed, or the developer says who should see or edit something.
---

# Secure Kirak models with access rules

Every Kirak model carries its own security policy in `access`. It is enforced
on every REST, GraphQL and in-process call, for the identity the call runs as.
Getting it right here is the whole security of the app's data.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

## Get the facts first

`kirak schema --print model` describes the `access` block: the
operations, the rule keys, the condition grammar and `access.fields`.

## Rules of thumb

1. **Deny by default.** List only the operations and roles the app needs. An
   operation that is not listed is denied to everyone, admins included.
2. **Least privilege per operation.** Decide `fetch`, `search`, `count`,
   `exists`, `create`, `update`, `upsert`, `delete`, `destroy`, `restore`
   separately. Reads are often wider than writes; `destroy` (hard delete) is
   admin-only; `upsert` and `restore` are usually admin-only too.
3. **Rows that belong to someone get a condition.** Owner-only is
   `user_id = {user_id}` on `fetch`/`update`/`delete` (and `create`, which also
   injects the owner so clients cannot set it).
4. **Tenant isolation:** set the model's `tenant` key (e.g.
   `"tenant": "company_id"`) and mark the tenant model `"self": true` instead
   of wiring custom JWT claims at login. See `references/access-patterns.md`.
5. **Public means explicit.** Use the guest role for "without logging in" and
   `*` for "anyone, logged in or not". Never use `*` for writes.
6. **Sensitive fields** (salary, phone, internal notes) get `access.fields`
   with the roles that may read or write them; `[]` hides a field from
   everyone, and `write_error` gives a custom 400 message when a role tries to
   write a restricted field. `users.email` and `users.phone_number` are
   `admin`/`system`-only (users update them via the verified email/phone
   routes).
7. **Server-only data** is an `internal` model (no endpoints), or gets no
   public rules at all; background code reaches it as `system`, which needs a
   `{"role": "system"}` rule for exactly the operations it uses.
8. **Admins** get their own rule (without a condition when they may see all
   rows). Do not rely on a wildcard to cover them.

The worked patterns -- owner-only, admin sees all, public read with
authenticated write, tenant isolation, field-level visibility, custom claims
-- are in `references/access-patterns.md`.

## Pitfalls

- Protecting `update` and `delete` but forgetting `fetch` or `search`: other
  users' rows leak through reads.
- A condition on `fetch` but not on `search`, `count` or `exists`: the same
  leak through the other read operations. GraphQL aggregates use the
  `search` rules.
- A `create` rule without the ownership condition: clients can create rows
  owned by someone else.
- Background jobs: a task without `run_as` runs as guest and is denied (guardrail
  3 above). Custom routes run as their caller. Do not "fix" a denial by opening
  the model to guests or by wrapping the call in `as_system()`.
- Putting access decisions in hooks instead of rules: rules are enforced on
  every path (REST, GraphQL, in-process); a hook covers only what you remember.

## Workflow

1. Write down, per operation, which roles may do it and on which rows.
2. Encode it in `access` (and `access.fields`).
3. `kirak validate --strict --json` and fix every problem by its `code`.
4. On a running app, read the model's section of `GET /docs`: it lists the
   rules as the API applies them.

## Verify

- `kirak validate --strict --code --json` reports no errors.
- For each model you touched: every read operation that exposes owned rows
  has the same condition as the writes; `destroy` is admin-only; no write is
  open to guests or `*`.
