# Access patterns

Worked `access` blocks for the common cases. Check the keys against
`kirak schema --print model --json` for the installed Kirak version.

## Owner-only (users see and change only their own rows)

```json
"access": {
  "fetch":   [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "search":  [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "count":   [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "create":  [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "update":  [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "delete":  [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "destroy": [{ "role": "admin" }],
  "restore": [{ "role": "admin" }]
}
```

The `create` condition makes Kirak inject `user_id` from the token; a client
that sends another `user_id` is refused.

## Shared read, owner write (comments, posts in a community)

```json
"access": {
  "fetch":   [{ "role": "user" }, { "role": "admin" }],
  "search":  [{ "role": "user" }, { "role": "admin" }],
  "create":  [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "update":  [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "delete":  [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }],
  "destroy": [{ "role": "admin" }]
}
```

## Public read, admin write (catalogs, public content)

```json
"access": {
  "fetch":   [{ "role": "*" }],
  "search":  [{ "role": "*" }],
  "count":   [{ "role": "*" }],
  "create":  [{ "role": "admin" }],
  "update":  [{ "role": "admin" }],
  "delete":  [{ "role": "admin" }],
  "destroy": [{ "role": "admin" }]
}
```

`*` matches everyone, including requests without a token. Use the guest role
instead when only anonymous callers need a rule of their own.

## Tenant isolation (multi-tenant SaaS)

Every operation carries the tenant condition, for users and tenant admins
alike; only platform staff (a separate role) sees across tenants.

```json
"access": {
  "fetch":   [{ "role": "user", "condition": "organization_id = {organization_id}" }, { "role": "platform_admin" }],
  "search":  [{ "role": "user", "condition": "organization_id = {organization_id}" }, { "role": "platform_admin" }],
  "count":   [{ "role": "user", "condition": "organization_id = {organization_id}" }, { "role": "platform_admin" }],
  "create":  [{ "role": "user", "condition": "organization_id = {organization_id}" }, { "role": "platform_admin" }],
  "update":  [{ "role": "user", "condition": "organization_id = {organization_id}" }, { "role": "platform_admin" }],
  "delete":  [{ "role": "user", "condition": "organization_id = {organization_id}" }, { "role": "platform_admin" }],
  "destroy": [{ "role": "platform_admin" }]
}
```

### Getting the claim into the token

`{organization_id}` is read from the caller's access token. Kirak's standard
claims do not include it; add it at login with an `after_login` auth hook that
reissues the access token with the extra claim (Kirak's docs: "Enrich JWT
Claims at Login" in the common patterns guide). Look the membership up with the
facade (`kirak.fetch`), never with SQL. Until the claim is present the
condition matches no rows, which is safe.

## Field-level visibility

```json
"access": {
  "fetch": [{ "role": "user" }, { "role": "admin" }],
  "fields": {
    "salary":      { "read": ["admin", "hr"], "write": ["admin"] },
    "internal_notes": { "read": ["admin"], "write": ["admin"] },
    "api_token":   { "read": [], "write": [] }
  }
}
```

A field not listed is unrestricted; `[]` hides it from everyone (the `system`
role still sees it).

## Background and server-only access

Jobs and scripts run as guest unless they set an identity (`run_as` on a
scheduler task, `user_context(...)` in a script). For work no user owns, use
`run_as="system"` and grant `system` exactly what the job does:

```json
"fetch": [{ "role": "user", "condition": "user_id = {user_id}" }, { "role": "admin" }, { "role": "system" }]
```

To act for one user (a per-user report), set that user's identity instead,
so their own rules apply and no `system` rule is needed.
