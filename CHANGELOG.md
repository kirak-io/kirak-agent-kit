# Changelog

All notable changes to the Kirak Agent Kit are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2027-01-02

Mostly for Grok Build and Codex. Needs Kirak 1.1.0 or later, as before.

If you copied the kit into Grok Build, replace `~/.cursor/plugins/local/kirak/` with the
new folder `plugins/kirak-cursor/`.

### Changed
- `kirak-project-setup` and the README recommend the plugin's own option for running
  read-only `kirak` commands without a prompt in Claude Code. On Windows without Git
  Bash, a permission rule does not match `.venv\Scripts\kirak.exe`.
- Evals: runs with the plugin include its `kirak-dev` MCP server.
- Evals on Windows: the project's `kirak` is also approved by its full path, and a run in
  which Windows blocked a program does not count.
- Evals: a server the agent leaves running no longer holds the run until its time limit.
- Grok Build has its own package, `plugins/kirak-cursor/`. Copy that folder instead of
  `plugins/kirak/`.

### Fixed
- `kirak-custom-logic`: a custom route that takes over a generated endpoint keeps its
  request body and response. Agents changed the body, which breaks existing clients.
- Grok Build: commands, the reviewer agent, rules and hooks are listed. It loaded only the
  skills and the MCP server.
- Grok Build on Windows without Git Bash: the hook commands and the `kirak-dev` MCP server
  no longer need `sh`. The server finds the open project in the editor window; for the
  Agents window the README has a project setting.
- Grok Build: `user-hooks.json` in the package, for accounts where it does not run a
  plugin's hooks.
- Codex and Grok Build: the guard stops a destructive command or a deploy. It answered
  "ask", which both tools ignore, so the command ran.
- Codex: the README says how to start the `kirak-dev` MCP server for a project.

### Added
- Evals: five harder scenarios (tag `hard`) that start from an existing app, and a check
  that runs the finished app with tests the agent does not see.

## [0.2.1] - 2027-01-01

Mostly fixes, found while testing the kit in each coding tool. Needs Kirak 1.1.0 or
later, as before.

### Fixed
- Windows without Git Bash: the Claude Code hooks and the `kirak-dev` MCP
  server now start. They needed `sh`.
- GitHub Copilot on Windows without Git Bash: the kit no longer blocks every
  tool call. Its hooks use PowerShell there, and a hook that cannot start never
  blocks a call.
- Claude Code: the guard also covers commands run with the PowerShell tool.
- GitHub Copilot: the `kirak-dev` MCP server starts. Its config was rejected, and
  the server did not find the project.
- Google Antigravity: the guard asks before a destructive command or a deploy. It
  never answered before. It also works when the plugin is installed for all projects.
- Google Antigravity on Windows without Git Bash: the guard and the `kirak-dev`
  MCP server start.
- The PowerShell hook launcher passes the event through unchanged; on a UTF-8
  console it used to turn every hook off. The hook script reads UTF-8 on every
  system.
- README: the install steps for GitHub Copilot in VS Code, and that installing in
  Claude Code and GitHub Copilot needs `git`.
- GitHub Copilot and Grok Build: the check after an edit no longer runs when a file is
  only read. In Copilot it kept the agent from reading a `kirak.json` with an error.
- Google Antigravity: the `kirak-reviewer` agent loads. Its tool list was in the
  wrong format, so Antigravity skipped it.
- GitHub Copilot: the notes at the start of a session, the migration reminder and the
  Kirak-first check after an edit reach the model. They were in a part of the reply
  that Copilot does not read.
- The notes at the start of a session are ready over a second sooner.
- GitHub Copilot: the `kirak-reviewer` agent loads. Copilot looks for it in another
  place.
- `kirak-reviewer` can run `kirak` in Claude Code on Windows without Git Bash.
- `/kirak-new-model`: the Kirak-first rules no longer split the list of steps.

### Added
- Google Antigravity: the project notes at the start of a session, and the checks
  after an edit (validation, migration reminder, Kirak-first check of Python).
- The notes at the start of a session say when `kirak[dev-mcp]` is missing, so the
  agent knows why the `kirak-dev` MCP server did not start.
- An icon for Claude Code and a logo for Google Antigravity.

### Security
- The opt-in approval of read-only `kirak` commands no longer approves a command
  with parentheses or braces, because PowerShell can run code inside them. The
  coding tool's normal permission check decides instead.

## [0.2.0] - 2026-12-29

First public release. Needs Kirak 1.1.0 or later.

### Added
- Skills: `kirak-project-setup`, `kirak-model-design`, `kirak-access-control`,
  `kirak-migrations`, `kirak-custom-logic`, `kirak-modules`,
  `kirak-custom-provider`, `kirak-integrations`, `kirak-ai-agents`,
  `kirak-mcp-servers`, `kirak-frontend-client`, `kirak-debugging`,
  `kirak-deploy` and `kirak-upgrade`, with shared snippets (running the
  project's `kirak`, the Kirak-first guardrails, the module map, the review
  checklist) and references (access patterns, the custom-logic ladder).
- Commands `/kirak-new-model`, `/kirak-status`, `/kirak-review` and
  `/kirak-deploy` (user-invoked only: `disable-model-invocation`, enforced by
  the lint) and the `kirak-reviewer` subagent.
- Hooks (`kirak-hook.sh`, `kirak-hook.ps1`, `kirak_hook.py`, `kirak_scan.py`):
  validate after edits of Kirak files and block on errors, a migration
  reminder when models differ from the last migration, the Kirak-first scan of
  edited Python, and session-start context with the guardrails. They ask
  before `kirak db reset`, a migration on a non-local database, `kirak deploy`,
  `kirak env push` and `kirak upgrade --apply`. Auto-approval of read-only
  `kirak` commands is opt-in (`auto_allow_readonly`).
- A bundled launcher for the dev MCP server: runs `kirak dev mcp --read-only
  --features facts,debug` with the project's own Python. Needs
  `kirak[dev-mcp]` in the project.
- `src/kit.toml` (plugin metadata and minimum Kirak version) and
  `tools/build.py`: renders `src/` into `plugins/kirak/` -- one folder with the
  Agent Plugins 1.0 manifest (plus the Codex extension), the Claude Code and
  Cursor manifests, skills, commands, the reviewer subagent, rules, hooks and
  MCP configs for each tool -- and `plugins/kirak-antigravity/`, plus the
  Claude Code, Codex, Cursor and Copilot marketplace files. `--check` fails
  when the committed output is not current.
- `tools/lint.py`: content rules with stable problem codes -- frontmatter, a
  `## Verify` section, the required shared snippets, ASCII only, no raw SQL, no
  pointers into Kirak's own code, and no copied facts (env var names, provider
  tables, field type lists), checked against `kirak catalog --json`. It also
  rejects commands, flags, dev MCP tools and config keys the installed Kirak
  does not have (`tools/surface.py`).
- Evals: scenario runner with code checks, a no-plugin baseline arm, rescoring,
  and skill trigger checks (`evals/README.md`).
- `docs/tool-matrix.md`: what each tool supports; Claude Code and Antigravity
  checked hands-on.
