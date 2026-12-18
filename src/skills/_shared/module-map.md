## Which module does what

Route a need to a module, then ask Kirak for the details
(`kirak modules NAME --json`) and the providers
(`kirak providers NAME --json`). The installed Kirak's list is the
authority; this map only points the way.

| Need | Module |
|---|---|
| sign-up, login, social login, MFA, API keys, roles | `auth` (always on) |
| CRUD API, filters, search, GraphQL | core: models and their `access` blocks |
| charges, subscriptions, refunds, payouts, payment webhooks | `payments` |
| email, SMS, push, chat messages, outgoing webhooks, in-app inbox | `notifications` |
| file and image uploads | `storage` |
| background jobs, retries, recurring tasks | `scheduler` |
| LLM prompts, AI agents with tools | `ai` |
| embeddings, retrieval (RAG) | `vector` |
| connect users' third-party accounts (OAuth2, API keys, webhooks) | `integrations`: `kirak integrations list --json` |
| request metrics, errors, audit, AI run records | `monitoring` |
| give AI agents (own or external) the API's operations as tools | `mcp`: one file per server in `mcp/`, checked by `kirak validate mcp` |
