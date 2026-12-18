---
name: kirak-ai-agents
description: Build AI features in a Kirak app -- LLM prompts, declarative AI agents in agents/*.json with tools over the app's own models, custom agent tools, retrieval (RAG) with the vector module, cost and access limits. Use when the developer wants a chatbot, assistant, summarizer, classifier or any LLM feature in a Kirak project.
---

# AI agents in Kirak

Kirak's `ai` module runs prompts and agents; an agent is a JSON file in
`agents/`. Tools let the agent read and change the app's data through Kirak,
under the caller's identity -- so the access rules protect data from the
agent exactly as they protect it from the user.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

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
