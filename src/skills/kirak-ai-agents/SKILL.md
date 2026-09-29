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

- `kirak schema --print agent --json` -- every key an agent file accepts.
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
   - **Native tools** name one Kirak operation: a model's CRUD operation
     (`"Customer.fetch"`, `"Orders.create"`) or a module operation from
     `kirak modules NAME --json` (`"Vector.search"`). They run under the
     caller's identity, so the model's `access` rules apply; never widen a
     model's rules for an agent.
   - **Custom tools** (`@kirak.agent("<name>").tool`) for anything more than one
     operation: several models, a calculation, a multi-step write. Their body
     calls the facade (`kirak.fetch`, `kirak.graphql`, ...) and also runs as
     the caller.
4. **Parameters:** declare each native tool's `parameters` (JSON Schema) and
   type every custom tool's arguments, so the LLM passes validated values;
   pin values the agent must not choose (an index name) in the schema. Start
   a native tool's `parameters` from the operation's `params` in
   `kirak modules NAME --json`, keeping only what the agent needs. Operations
   with `tool_safe: false` (webhooks, file uploads, browser redirect flows)
   are not agent tools; give an agent a `destructive` one only with
   `requires_confirmation`.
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
