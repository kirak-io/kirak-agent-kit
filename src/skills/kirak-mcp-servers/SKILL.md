---
name: kirak-mcp-servers
description: Expose a Kirak app's own models, modules, and GraphQL queries as MCP servers (mcp/*.json) for external AI agents and clients. Use when the developer wants to build an MCP server in their Kirak app, declare MCP tools, scope API keys to an MCP server, or inspect MCP tool schemas and token cost.
---

# App MCP servers in Kirak

Kirak's `mcp` module serves declarative MCP servers from `mcp/<name>.json` so
external AI clients (Claude Code, Grok Build / Cursor, VS Code, Codex) can call your app's
operations under Kirak's access control and rate limits.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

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
