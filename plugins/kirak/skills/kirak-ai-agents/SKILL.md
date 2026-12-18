---
name: kirak-ai-agents
description: Build AI features in a Kirak app -- LLM prompts, declarative AI agents in agents/*.json with tools over the app's own models, custom agent tools, retrieval (RAG) with the vector module, cost and access limits. Use when the developer wants a chatbot, assistant, summarizer, classifier or any LLM feature in a Kirak project.
---

# AI agents in Kirak

Kirak's `ai` module runs prompts and agents; an agent is a JSON file in
`agents/`. Tools let the agent read and change the app's data through Kirak,
under the caller's identity -- so the access rules protect data from the
agent exactly as they protect it from the user.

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

## Get the facts first

- `kirak schema --print agent` -- every key an agent file accepts.
- `kirak catalog --json` -- the AI model providers (the `provider:model`
  prefixes, their pip extra, and the API key variable each SDK reads).
- `kirak modules ai --json` and `kirak modules vector --json` -- settings,
  operations and hook events.

## Design the agent

1. **Enable** `ai` in `modules`, set `ai.default_model`, install the AI extra
   for the chosen provider. The provider's API key goes in `.env` under the
   name `kirak catalog --json` gives.
2. **One agent per job**, with a narrow `description` and clear
   `instructions` (or `instructions_file` for long prompts).
3. **Tools: least privilege.** Give the agent only the tools its job needs;
   a tool the agent must not use is left out (no flag makes a listed tool
   safe). Two kinds:
   - **Native tools** are entries in the `tools` map keyed by tool name, each
     with `operation` (for example `"orders.fetch"`, `"payments.refund_payment"`,
     or `"graphql"`), `fixed` (values the model cannot change), and `params`
     (JSON Schema constraints on the remaining parameters). They run under the
     caller's identity, so the model's `access` rules apply; never widen a
     model's rules for an agent.
   - **Custom tools** (`@kirak.agent("<name>").tool`) for anything more than one
     operation: several models, a calculation, a multi-step write. Their body
     calls the facade (`kirak.fetch`, `kirak.graphql`, ...) and also runs as
     the caller.
4. **Confirmations & constraints:** write and destructive operations default
   to `requires_confirmation: true` (read operations default to `false`;
   `graphql` mutations require `requires_confirmation: true`). Guest agents
   cannot have confirmation tools. Operations with `tool_safe: false`
   (webhooks, file uploads, browser redirect flows) are not agent tools. Pin
   values the agent must not choose (an index name, `integration`, `path`) in
   `fixed` and constrain the rest in `params`. Type every custom tool's
   arguments.
5. **Who may call it:** set `access` deliberately; public (`Guest`) agents
   need a strict `rate_limit_per_minute` and a `max_budget_usd`.
6. **Cost, models, attachments & loops:** set `max_turns`, `max_budget_usd`,
   `fallback_model`, and `thinking` where needed; use `ends_run` on terminal
   tools. `kirak.ai.prompt` and `kirak.ai.run_agent` accept `attachments`
   (images and PDFs in storage, read as the caller). Add a reviewer model and
   rubric only when output quality must be checked.
5. **Who may call it:** set `access` deliberately; public (`Guest`) agents
   need a strict `rate_limit_per_minute` and a `max_budget_usd`.
6. **Cost and loops:** set `max_turns` and `max_budget_usd`; add a reviewer
   model and rubric only when output quality must be checked.

## Retrieval (RAG)

Use the `vector` module for embeddings and search (choose a store and an
embedding provider with `kirak providers vector --json`). Index documents
from hooks or jobs; give the agent a search tool with fixed parameters (the
index name) so it cannot search other indexes.

## Verify

- `kirak validate agents --json` and `kirak validate --strict --json` report
  no errors.
- `kirak env --json` shows the model provider's API key as set.
- One run of the agent through its endpoint (or `kirak.ai.run_agent`) returns
  the expected shape, and a caller without rights to a model cannot reach it
  through the agent.
