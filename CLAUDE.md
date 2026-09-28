# Kirak Agent Kit

Plugins for AI coding tools, built from `src/` by `tools/build.py`. Plan:
`kirak-core/Internal.md/agent-kit-build-plan.md`.

## Rules

- **Edit `src/` only.** `plugins/` and the marketplace files are generated; run
  `python tools/build.py` after a change and commit the output with it.
- **No copied facts in skills.** A skill tells the agent which `kirak` command
  gives a fact (`kirak providers payments --json`); it never lists providers,
  env var names, field types or endpoints. `tools/lint.py` checks this against
  `kirak catalog --json`.
- **Kirak first.** Skills teach the guardrails in
  `src/skills/_shared/kirak-first.md`: data only through Kirak's model layer,
  no raw SQL, a provider before integration code, settings in `kirak.json`,
  every model secured, never change the installed Kirak.
- **Every skill** has frontmatter (`name` = folder, `kirak-` prefix,
  `description`), includes `run-kirak` and `kirak-first`, and ends with a
  `## Verify` section.
- **ASCII only** in everything under `src/` (same rule as kirak-core).
- **Tool-specific content** goes in `src/vendor/<tool>/`; what each tool
  supports is recorded in `docs/tool-matrix.md`, checked hands-on.
- Build tools and hooks use the Python standard library only (tools: 3.11+,
  hook script: 3.9+).
- Keep code simple and commented only where the reason is not obvious; tests
  in `tests/` for every tool behavior; run `python -m pytest` before finishing.
