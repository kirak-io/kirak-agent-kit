---
name: kirak-mcp-servers
description: Expose a Kirak app's own models, modules, and GraphQL queries as MCP servers (mcp/*.json) for external AI agents and clients. Use when the developer wants to build an MCP server in their Kirak app, declare MCP tools, scope API keys to an MCP server, or inspect MCP tool schemas and token cost.
---

# App MCP servers in Kirak

Kirak's `mcp` module serves declarative MCP servers from `mcp/<name>.json` so
external AI clients (Claude Code, Grok Build / Cursor, VS Code, Codex) can call your app's
operations under Kirak's access control and rate limits.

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

## 1. Get the facts first

- `kirak schema --print mcp` -- every key an `mcp/<name>.json` file accepts.
- `kirak modules mcp --json` -- `mcp` module settings, prefixes, and hooks.
- `kirak mcp inspect NAME --json` -- tool list as clients see it, estimated
  context token cost, and ready-to-paste client configs.

## 2. Declare the server and tools

1. Enable `"mcp"` in `modules` in `kirak.json` and install the `mcp` extra.
2. Create `mcp/<name>.json` with `name`, `access` (roles or scoped API keys;
   avoid `Guest` for write/confirmation tools), and a `tools` map keyed by tool
   name.
3. Each entry in `tools` requires `operation` (for example `"orders.fetch"`,
   `"payments.refund_payment"`, or `"graphql"`), plus:
   - `fixed`: values pinned by the server that the client cannot override
     (required for `integrations.*` and `graphql.query`).
   - `params`: JSON Schema constraints on the remaining parameters.
   - `requires_confirmation`: defaults to `true` for write/destructive
     operations and `graphql` mutations, `false` for reads.
4. For multi-step logic or custom Python tools, register `@kirak.mcp("<name>").tool`
   in `src/` using the facade (`kirak.fetch`, `kirak.graphql`).

## 3. Keep context lean and secure

- Expose only the tools the client's job needs; check token footprint with
  `kirak mcp inspect NAME --json`.
- Scope API keys to the specific MCP server and role rather than using broad
  admin keys.

## Verify

- `kirak validate mcp --json` and `kirak validate --strict --code --json`
  report no errors (including Dev MCP `kirak_validate(drafts={"mcp:<name>": ...})`).
- `kirak mcp inspect NAME --json` lists the expected tools and client configs.
