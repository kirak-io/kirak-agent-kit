# Changelog

All notable changes to the Kirak Agent Kit are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed
- Identity guidance follows Kirak's CALLER change: own routes run as their caller (`Caller`
  and `kirak.auth.requires(...)` from `kirak` when the route needs the caller or sign-in),
  scheduler tasks set `run_as`, scripts use `user_context(...)` from `kirak`. New guardrail:
  never use `as_system()` to fix a permission error. The hook, rules, `kirak-first`, the
  review checklist and the access-control, custom-logic, debugging and modules skills say so.
- The custom-logic skill shows the facade's call shape: model, filters, fields, then options
  as keyword arguments (`kirak.update("orders", {"id": 1}, {"status": "paid"})`), and
  upsert's filters naming the row's key.

### Added
- Repository layout, `src/kit.toml` (plugin metadata and minimum Kirak version).
- `tools/build.py`: renders `src/` into `plugins/kirak/` -- one folder with the
  Agent Plugins 1.0 manifest (plus the Codex extension), the Claude Code and
  Cursor manifests, skills, commands, the reviewer subagent, rules and hooks
  for each tool -- and `plugins/kirak-antigravity/`, plus the Claude Code,
  Codex, Cursor and Copilot marketplace files. `--check` fails when the
  committed output is not current.
- `tools/lint.py`: content rules with stable problem codes -- frontmatter, a
  `## Verify` section, the required shared snippets, ASCII only, no raw SQL, no
  pointers into Kirak's own code, and no copied facts (env var names, provider
  tables, field type lists), checked against `kirak catalog --json`.
- Skills: `kirak-project-setup`, `kirak-model-design`, `kirak-access-control`,
  `kirak-migrations`, `kirak-custom-logic`, `kirak-modules`,
  `kirak-custom-provider`, `kirak-ai-agents`, `kirak-frontend-client`,
  `kirak-debugging`, with shared snippets (running the project's `kirak`, the
  Kirak-first guardrails, the module map, the review checklist) and references
  (access patterns, the custom-logic ladder).
- Commands `/kirak-review`, `/kirak-new-model`, `/kirak-status` (user-invoked
  only: `disable-model-invocation`, enforced by the lint) and the
  `kirak-reviewer` subagent.
- Hooks (`kirak-hook.sh`, `kirak-hook.ps1`, `kirak_hook.py`, `kirak_scan.py`):
  validate after edits of Kirak files and block on errors, a migration
  reminder when models differ from the last migration, the Kirak-first scan of
  edited Python, session-start context with the guardrails, ask before
  `kirak db reset` or a migration on a non-local database, and an opt-in
  auto-approval of read-only `kirak` commands (`auto_allow_readonly`).
- Evals: scenario runner with code checks, a no-plugin baseline arm, rescoring,
  and skill trigger checks (`evals/README.md`).
- `docs/tool-matrix.md`: what each tool supports; Claude Code checked hands-on.
- `kirak-modules` and `kirak-ai-agents` read module operation parameters from
  the catalog: a params dict (or a native tool's `parameters`) is built from
  the operation's `params` in `kirak modules NAME --json` -- required keys,
  types, provider-only keys (`x-kirak-providers`) -- and an operation's
  `providers`, `effect` and `tool_safe` decide whether and how to call it.
