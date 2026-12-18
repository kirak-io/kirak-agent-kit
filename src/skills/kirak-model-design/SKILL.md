---
name: kirak-model-design
description: Design or change Kirak models (models.json or models/*.json). Use when adding a model, table or entity, adding, renaming or removing a field, adding a relationship between models, or deciding field types, required, unique, searchable, soft delete or internal models in a Kirak project.
---

# Design Kirak models

A Kirak model is JSON: `schema` (the data) and `access` (who may do what).
Kirak creates the table, the REST and GraphQL endpoints, validation and
migrations from it. There is no generated code to edit.

<!-- kirak:include run-kirak -->

<!-- kirak:include kirak-first -->

## Get the facts first

- `kirak schema --print model` -- every key a model file accepts, with
  its type, default and description: field types, field properties, model
  properties. Read it instead of assuming.
- `kirak info --json` -- the models the project already has and how they are
  laid out (`models/` directory or a single `models.json`).

## Layout and naming

- Prefer one file per model: `models/<name>.json`, named by the model. Keep the
  `"$schema"` key the project's other model files use, so editors validate it.
- Model and table names: plural snake_case (`order_items`). Field names: snake
  case. Relationship fields end in `_id`.
- Do not declare the fields Kirak manages itself (`id`, timestamps, and
  soft-delete); the schema lists them (including `or` and `or_groups`) as
  reserved. Kirak uses UUIDv7 IDs by default, so foreign-key fields take the
  related model's ID type.

## Designing the schema

- **Required vs optional.** Mark a field `required` only when a row is
  meaningless without it. Give optional fields a sensible `default`.
- **Ownership fields** (`user_id`, `organization_id`, ...) are set by the
  access rule's condition on create (ownership injection) -- do not make
  clients send them. Design them together with `kirak-access-control`.
- **Money:** a decimal type with explicit precision and scale, never float.
- **Enumerations:** `enum` on a string field instead of free text when the set
  of values is known (statuses, categories).
- **`unique`** for natural keys (a slug, an SKU, an email in your own table).
- **Indexes (required):** every model must declare at least one `indexes`
  entry (missing it fails validation with `index_missing`). Index the columns
  your queries, access conditions, and `ORDER BY` clauses filter or sort by.
- **`searchable`** only on text the users actually search; it widens full-text
  search, not filtering (every field can be filtered).
- **Relationships:** put the foreign key on the "many" side (`comments.post_id`
  -> `posts`) and declare it with the relationship keys the schema describes,
  so GraphQL can join it. Many-to-many is its own model with two foreign keys.
- **`soft_delete`** for anything users might want back or that other rows
  refer to; hard delete (`destroy`) stays admin-only.
- **`internal: true`** for server-only tables (audit logs, job state, tokens):
  a table with no public endpoints, used from hooks and jobs.
- **Secrets never go in a model** as plain fields readable by users. A
  credential the app must store belongs in `.env`; per-user sensitive data
  gets field-level rules (`access.fields`).
- **Tenant isolation:** set the model's `tenant` key (for example
  `"tenant": "company_id"`) rather than hand-wiring claims; see
  `kirak-access-control`.
- **Computed values** (a count, a total, a word count) are not stored unless
  they must be queried or sorted: compute them in an `after_fetch` hook, or
  aggregate with `kirak.graphql()` (see `kirak-custom-logic`).

## Every model is secured

Write the `access` block in the same edit as the schema -- a model without one
denies everything, and `kirak validate --strict` rejects it. Follow
`kirak-access-control`.

## Changing an existing model

- Adding a nullable or defaulted field is safe. Adding a required field to a
  table with rows needs a default (or a data step) -- say so to the developer.
- Renaming a field: set `renamed_from` on the new field so `makemigrations`
  renames the column in place instead of dropping and re-adding it. Removing
  a field or model drops data; confirm with the developer before doing it, and
  review `data.drops` (`kirak-migrations`).
- Changing a type may fail on existing data; check the dry-run SQL.

## Workflow

1. Draft the model in memory, then check it without writing:
   `kirak validate models --file draft.json --json`,
   `kirak validate --override model:<name>=draft.json --json`, or Dev MCP
   `kirak_validate(drafts={"model:<name>": ...}, strict=True)`.
2. Write the file.
3. `kirak validate --strict --json` -- fix every problem by its `code`.
4. Continue with `kirak-migrations`.

## Verify

- `kirak validate --strict --json` reports no errors.
- `kirak db makemigrations --dry-run --json` shows exactly the change you
  intended (new table, new column) and nothing else.
