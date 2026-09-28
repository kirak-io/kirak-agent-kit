# The custom-logic ladder

Stop at the first rung that solves the need. Each rung keeps Kirak's access
rules, validation and hooks in play; the lower you go, the more you must do
by hand.

| Need | Rung | How |
|---|---|---|
| A limit, a flag, a URL, a provider choice | 1. Configuration | `kirak.json` (module section, provider instance, `custom` for app settings) |
| Who may see or change which rows or fields | 2. Access rules | the model's `access` block (see `kirak-access-control`) |
| A field with a fixed set of values, a default, a link to another model | 2. Model | `schema` (`enum`, `default`, relationship keys) |
| Send email/SMS/push, take payments, store files, run jobs, call an LLM, vector search | 3. Module | enable it, pick a provider with `kirak providers MODULE --json` |
| Reject bad input the schema cannot express (date ranges, cross-field rules) | 4. Hook | sync `before_create` / `before_update` raising `ValidationError` |
| Add a computed value to responses | 4. Hook | `after_fetch` / `after_search` |
| React to a change (notify, sync, audit) | 4. Hook + job | `after_*` hook that enqueues a scheduler job |
| Totals, counts, grouped figures, related records in one query | 4. Facade | `kirak.graphql()` aggregate or relationship query |
| An endpoint that is not CRUD on one model (checkout, dashboard, import) | 5. Custom route | thin route: set the caller, call the facade and modules |
| An integration no provider covers | 6. Custom provider | https://kirak.io/docs/contributing/adding-a-provider (see `kirak-custom-provider`) |
| A reusable feature with its own settings and endpoints | 6. Custom module | https://kirak.io/docs/contributing/building-modules |
| Anything else | 7. Plain Python | only after the rungs above; state why; data still through the facade |

Never on any rung: an own database connection, raw SQL, a vendor SDK outside a
provider class, settings read from the environment, or a change to the
installed Kirak package.
