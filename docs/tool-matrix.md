# Tool Matrix

What each coding tool supports, as checked hands-on (plan task AK0.12). This is
the living version of Section 2.1 of `kirak-core/Internal.md/agent-kit-build-plan.md`.
Update it when a tool changes; re-run that tool's evals after.

Legend: **verified** = checked with the probe plugin; **docs** = vendor docs
only, not yet checked; **?** = unknown.

## Claude Code

Checked 2026-09-28, Claude Code 2.1.245, Windows 11, headless (`claude -p
--plugin-dir`), probe plugin with both a root Agent Plugins 1.0 `plugin.json`
and `.claude-plugin/plugin.json`.

| Question | Result | Status |
|---|---|---|
| Which manifest is used when both exist | `.claude-plugin/plugin.json` (plugin loaded under its name); the root AP 1.0 manifest is ignored. `claude plugin validate` also validates only `.claude-plugin/plugin.json` | verified |
| Components loaded once | Skills, commands and hooks each loaded once | verified |
| Skill name as seen by the model | Namespaced: `<plugin>:<skill>` (e.g. `kirak:kirak-model-design`) | verified |
| Skill triggered by description | Yes (a prompt matching the description loaded it) | verified |
| Hook command on Windows | A quoted absolute interpreter path plus `"${CLAUDE_PLUGIN_ROOT}/hooks/..."` runs | verified |
| Hook working directory | The project directory (session cwd) | verified |
| Hook environment | `CLAUDE_PLUGIN_ROOT` (forward slashes), `CLAUDE_PLUGIN_DATA` (`~/.claude/plugins/data/<plugin>-<source>`, writable), `CLAUDE_PROJECT_DIR` | verified |
| `SessionStart` stdin | `session_id`, `transcript_path`, `cwd`, `hook_event_name`, `source` (`startup`) | verified |
| `SessionStart` output to model | `hookSpecificOutput.additionalContext` reaches the model | verified |
| `PostToolUse` stdin (Write) | `cwd`, `permission_mode`, `hook_event_name`, `tool_name`, `tool_input.file_path`, `tool_input.content`, `tool_response`, `tool_use_id` | verified |
| `tool_input.file_path` form | **Not always the real path**: with the project under `%LOCALAPPDATA%\Temp\claude\...` it was `\tmp\claude\...`. Hooks must resolve files relative to `cwd`, not trust the absolute path | verified |
| `PostToolUse` feedback | `{"decision": "block", "reason": ...}` reaches the model as a blocking error (file already written); `hookSpecificOutput.additionalContext` reaches it as context | verified |
| `PreToolUse` stdin (Bash) | `tool_name: "Bash"`, `tool_input.command`, `tool_input.description` | verified |
| `PreToolUse` allow | `permissionDecision: "allow"` runs a command that is not in the allowed tools (H5 is possible) | verified |
| `PreToolUse` ask | In headless mode, `ask` becomes a denial (listed in `permission_denials`) | verified |
| Hook trust / enable flow | Hooks run as soon as the plugin is enabled; no separate trust step | verified (for `--plugin-dir`) |
| The kit's hooks, end to end (2026-09-28) | `sh "${CLAUDE_PLUGIN_ROOT}/hooks/kirak-hook.sh"` runs on Windows (Git Bash); session-start guardrails reached the model; an invalid `kirak.json` edit was blocked with `unknown_module`; the agent then declined to add a raw database driver import, citing the guardrail | verified |
| Install from a git marketplace, update, uninstall | Not checked: it would install the plugin into the developer's own Claude Code | ? |
| MCP: failed start, reconnect, project-dir variable | Not checked (Phase 11 registers the dev server per project instead) | ? |

## Codex

Not checked (not installed on the build machine). Built from vendor docs:
root `plugin.json` `extensions."com.openai"` (`interface`, `hooks` ->
`codex-hooks.json`), hooks in Claude Code's shape with `commandWindows`
(PowerShell launcher), `apply_patch` paths parsed from the patch text,
marketplace `.agents/plugins/marketplace.json`. To check: which manifest wins,
the hook stdin for `apply_patch`, feedback reaching the model, `/hooks` trust.

## Cursor

Not checked (not installed on the build machine). Built from vendor docs:
`.cursor-plugin/plugin.json` (skills, commands, agents, rules, hooks ->
`cursor-hooks.json` with `"version": 1`), `rules/kirak.mdc` (globs on Kirak
files), hooks `postToolUse` / `sessionStart` answer with `additional_context`
(`afterFileEdit` cannot answer), `beforeShellExecution` answers with
`permission`. To check: whether Cursor also loads the root AP 1.0 manifest,
the edit tool names and payloads in `postToolUse`, `${CURSOR_PLUGIN_ROOT}`,
Windows hook shell.

## GitHub Copilot (VS Code, CLI, app)

Not checked (VS Code installed; Copilot not set up). Built from vendor docs:
`com.github.copilot/hooks/hooks.json` (Claude Code's shape, `${PLUGIN_ROOT}`,
no tool-name matchers), `com.github.copilot/rules/kirak.instructions.md`
(`applyTo` Kirak files), marketplace `.github/plugin/marketplace.json`.
To check: **VS Code reads both the AP 1.0 root and `.claude-plugin/`** --
confirm nothing loads twice (the main risk of the universal folder); hook
payload tool names.

## Google Antigravity

Not checked (not installed on the build machine). Built from vendor docs as a
separate package `plugins/kirak-antigravity/`: own `plugin.json` `$schema`,
skills, `rules/kirak.md`, `hooks.json` with only the `PreToolUse`
`run_command` guard (PostToolUse cannot answer the model; `PreInvocation`
`injectSteps` format unknown). To check: install route, plugin-root variable,
`run_command` payload field for the command line.
