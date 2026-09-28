---
disable-model-invocation: true
description: Add a Kirak model step by step -- fields, who can read and change it, validated draft, migration preview.
argument-hint: [what the model is for]
---

Add a new model to this Kirak project: $ARGUMENTS

Use the `kirak-model-design`, `kirak-access-control` and `kirak-migrations`
skills. Steps:

1. Ask what is not clear yet: the model's name, its fields, which rows belong
   to whom, and per operation who may read, create, change and delete.
2. Draft the model with an explicit `access` block: deny by default; where
   rows belong to someone, put the owner or tenant condition
   (`user_id = {user_id}`) on `create` as well as on every read, update and
   delete -- on `create` it makes Kirak fill in the owner so clients cannot
   create rows for someone else; `destroy` for admins only.

<!-- kirak:include kirak-first -->
3. Check the draft before writing it: `kirak validate --override
   model:<name>=<draft file> --json`.
4. Write `models/<name>.json`, then `kirak validate --strict --json`.
5. Show the migration preview (`kirak db makemigrations --dry-run --json`) and,
   once the developer agrees, generate and apply it on the local database.
