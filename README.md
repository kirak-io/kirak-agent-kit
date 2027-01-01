<p align="center">
  <a href="https://kirak.io">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/assets/kirak-wordmark-white.svg">
      <img alt="Kirak" src=".github/assets/kirak-wordmark-black.svg" width="280">
    </picture>
  </a>
</p>

# Kirak Agent Kit

Plugins that teach AI coding tools -- Claude Code, Codex, Grok Build (formerly
Cursor), GitHub Copilot and Google Antigravity -- to build
[Kirak](https://kirak.io) backends the Kirak way.

> Status: early release. Claude Code, GitHub Copilot and Antigravity are checked
> hands-on; the other tools are a preview, built from vendor docs
> (`docs/tool-matrix.md`).

## What it does

A Kirak project already tells any coding agent the facts it needs: `kirak new`
writes an `AGENTS.md`, and the project's `kirak` CLI answers with `--json`
(modules, providers, settings, schemas, validation, migration previews). The
plugin adds what facts cannot:

- **Skills** -- how to design models and access rules, choose between
  configuration, hooks, routes and modules, pick providers, run migrations and
  build a frontend against `GET /docs`.
- **Guardrails** -- Kirak first: data only through Kirak's model layer (never
  raw SQL or an own database connection), a provider before any integration
  code, settings in `kirak.json` and only secrets in `.env`, every model
  secured with an `access` block.
- **Hooks** (where the tool supports them) -- validate after every edit of a
  Kirak file, remind about migrations, guard destructive commands and deploys.
- **Commands** (Claude Code and Grok Build) -- `/kirak-new-model`,
  `/kirak-status`, `/kirak-review`, `/kirak-deploy`.
- **Dev MCP server** -- starts the project's own `kirak dev mcp`, read-only, when
  the project has `kirak[dev-mcp]` installed.

The plugin never holds a copy of a Kirak fact. It tells the agent to ask the
project's own `kirak`, so the answers always match the installed version.

## Install

| Tool | Install | Status |
|---|---|---|
| Claude Code | `/plugin marketplace add kirak-io/kirak-agent-kit`, then `/plugin install kirak@kirak` | checked |
| Codex | `codex plugin marketplace add kirak-io/kirak-agent-kit`, install `kirak`, trust its hooks in `/hooks` | built from vendor docs |
| Grok Build (formerly Cursor) | add this repository as a plugin source in `/plugin` or `/extensions` (`.cursor-plugin/` and Claude Code format both supported; Marketplace listing pending) | built from vendor docs |
| GitHub Copilot in VS Code | in the plugins screen choose "Manage Marketplaces", add `kirak-io/kirak-agent-kit`, then "Browse" and install `kirak` | checked |
| GitHub Copilot CLI | `copilot plugin marketplace add kirak-io/kirak-agent-kit`, then `copilot plugin install kirak@kirak` | checked |
| Google Antigravity | copy `plugins/kirak-antigravity/` to `.agents/plugins/kirak/` in your project, or to `~/.gemini/config/plugins/kirak/` for all projects (the dev MCP server needs the copy in the project) | checked |

Claude Code and GitHub Copilot download the kit with `git`, so install
[Git](https://git-scm.com) first and make sure `git` is on your PATH.

The dev MCP server is optional. It needs the extra `kirak[dev-mcp]` in your
project's environment.

In Claude Code, `/config` has one option: run read-only `kirak` commands
without a permission prompt (off by default). On Windows without Git Bash, use it
instead of a permission rule for `kirak`: Claude Code does not match such a rule to
`.venv\Scripts\kirak.exe`.

## Repository layout

```
src/                  the single source
  kit.toml            name, version, minimum Kirak version
  skills/             one folder per skill; _shared/ holds snippets every skill includes
  hooks/ commands/ agents/ rules/ vendor/<tool>/
tools/
  build.py            src/ -> plugins/ and the marketplace files
  lint.py             content rules (no copied facts, Verify section, ASCII, ...)
plugins/              GENERATED, committed -- what the tools install
evals/                scenario tasks, run with and without the plugin
docs/tool-matrix.md   what each coding tool supports, checked hands-on
tests/
```

## Development

Build tools need Python 3.11+; the lint's fact checks need `kirak` installed.

```bash
python -m venv .venv
.venv/bin/pip install pytest jsonschema asyncpg -e ../kirak   # or: pip install kirak
.venv/bin/python tools/lint.py
.venv/bin/python tools/build.py
.venv/bin/python -m pytest
```

Edit `src/` only. `plugins/` and the marketplace files are generated; CI fails
if they are not current (`python tools/build.py --check`).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Report security problems privately, as described in
[SECURITY.md](SECURITY.md).

## License

Apache 2.0. See [LICENSE.md](LICENSE.md).
