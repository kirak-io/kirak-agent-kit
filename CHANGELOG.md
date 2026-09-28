# Changelog

All notable changes to the Kirak Agent Kit are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Repository layout, `src/kit.toml` (plugin metadata and minimum Kirak version).
- `tools/build.py`: renders `src/` into `plugins/kirak/` (Agent Plugins 1.0
  manifest, Claude Code manifest, skills with shared snippets inserted) and the
  Claude Code marketplace file; `--check` fails when the committed output is
  not current.
- `tools/lint.py`: skill content rules with stable problem codes -- frontmatter,
  a `## Verify` section, the required shared snippets, ASCII only, no raw SQL,
  no pointers into Kirak's own code, and no copied facts (env var names,
  provider tables, field type lists), checked against `kirak catalog --json`.
- Shared skill snippets: running the project's `kirak`, the Kirak-first
  guardrails, the module map.
- `docs/tool-matrix.md`: Claude Code checked hands-on.
