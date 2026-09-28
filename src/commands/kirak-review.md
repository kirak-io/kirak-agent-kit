---
disable-model-invocation: true
description: Review this Kirak project (models, access rules, Python data access, config, migrations) and report findings without changing anything.
---

Review this Kirak project. If a `kirak-reviewer` subagent is available, hand
the review to it; otherwise do it yourself, reading files and running only
read-only `kirak` commands with `--json`. Do not change any file.

<!-- kirak:include review-checklist -->

$ARGUMENTS
