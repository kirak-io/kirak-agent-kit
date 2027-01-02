# Tool Matrix

What each coding tool supports, as checked hands-on. Update it when a tool changes; re-run that tool's evals after.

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
| The kit's hooks and MCP server on Windows without Git Bash (2027-01-01, 2.1.358) | Claude Code runs the hook line in PowerShell and the MCP server through `cmd` (`COMSPEC`). Session-start text, the edit checks, the question before `kirak deploy` with the PowerShell tool, and `kirak_project_info` work | verified |
| Install from a git marketplace, update, uninstall | Not checked: it would install the plugin into the developer's own Claude Code | ? |
| MCP: failed start, reconnect, project-dir variable | Not checked | ? |

## Codex

Checked 2027-01-02, Codex CLI 0.180.0-alpha.5.1 (from the VS Code extension), Windows 11
without Git Bash, `codex exec` with a scripted model, so the tool calls were fixed. Not
checked: a real model, the trust question in `/hooks`, macOS.

| Question | Result | Status |
|---|---|---|
| Install | `codex plugin marketplace add`, then `codex plugin add kirak@kirak` | verified |
| Hook command on Windows | `commandWindows` runs the PowerShell launcher. The event arrives unchanged, also with non-ASCII text, on code pages 437 and 65001 | verified |
| `SessionStart` | `additionalContext` reaches the model | verified |
| `PreToolUse` for `exec_command` | `ask` counts as a failed hook and the command runs. `deny` stops it and the model gets the reason | verified |
| `PostToolUse` for `apply_patch` | Paths come from the patch text; the check after an edit reaches the model | verified |
| Plugin MCP server | Starts in the plugin folder, and no variable names the project, so it cannot find it. A server in the project's `.codex/config.toml` (trusted project) starts in the project; `kirak_project_info` answers | verified |

## Grok Build (formerly Cursor)

Checked 2026-12-31, 3.37.9 desktop, Windows 11, with an earlier package. The rows marked
**code** were read in the app's own code on 2027-01-02 and still need a live check with
`plugins/kirak-cursor/`.

| Question | Result | Status |
|---|---|---|
| Which manifest is used | With an Agent Plugins 1.0 `plugin.json` in the package, only the skills and the MCP server load. With `.cursor-plugin/plugin.json` alone, commands, agents and hooks are listed too. So Grok Build has its own package | verified |
| A plugin's own hooks | Listed, but not run. The app loads them only when a feature switch of the vendor is on for the account. Hooks in the project's `.cursor/hooks.json` run after a trust question; `~/.cursor/hooks.json` is read too | verified, reason from code |
| `beforeShellExecution` | `ask` does not stop the command, `deny` does and the agent sees the reason | verified |
| `postToolUse`, `sessionStart` | Answer with `additional_context`. `postToolUse` also comes for reads; an edit arrives as `Write` | verified |
| Hook command on Windows | PowerShell runs it in a block that gets the event as `$input`; a program must be started with `$input \|` to get it as stdin | code |
| Hook environment | `CURSOR_PROJECT_DIR` and `CLAUDE_PROJECT_DIR` name the project. `${CURSOR_PLUGIN_ROOT}` is replaced only in a plugin's own hooks | code |
| MCP server | `${CURSOR_PLUGIN_ROOT}` and `${COMSPEC:-sh}` are replaced in `mcp.json`. It starts in the home folder. The editor window lists the open folders in `WORKSPACE_FOLDER_PATHS`, separated by commas (code). The Agents window names no project, so the server stops with "not in a Kirak project" (3.37.9, Windows) | verified |
| MCP server of the project | `.cursor/mcp.json` in the project: `${workspaceFolder}` is replaced in `command`, `args` and `cwd`. It has to be switched on once under Customize, MCPs; then it connects in the Agents window with 13 tools (3.37.9, Windows) | verified |

## GitHub Copilot (VS Code, CLI, app)

Checked 2027-01-01, Copilot CLI 1.0.129, Windows 11 without Git Bash: hook
handlers take `bash` and `powershell` commands; a `PreToolUse` hook that fails
blocks the tool call, so the kit's never report a failure; `ask` stops
`kirak deploy`; tools work outside a Kirak project. Session-start text can come
too late for the first answer. VS Code 1.151.1: the same hooks ask before
`kirak deploy`.

`mcp.json` (Copilot CLI 1.0.129): `$schema` and `type` are required. `command` is
a plain name or a `./` path in the plugin; on Windows `./mcp/kirak-mcp` starts
`kirak-mcp.cmd`. The server runs in the plugin folder and finds the project in
`COPILOT_SESSION_CWD`. `kirak_project_info` answers, also in VS Code 1.151.1.

Context for the model (Copilot CLI 1.0.129): `SessionStart` and `PostToolUse` need
`additionalContext` at the top level of the reply. Inside `hookSpecificOutput`, where
Claude Code reads it, it does not reach the model. `decision` and `permissionDecision`
work as in Claude Code. Not checked in VS Code yet.

`PostToolUse` (Copilot CLI 1.0.129) also comes for reads: `tool_name` is `Edit` or
`Read`, and an edit's `tool_input` is the patch text. The hook script skips reads.

Agents (Copilot CLI 1.0.129): `agents/NAME.md` and `agents/NAME.agent.md` are not
loaded, `com.github.copilot/agents/NAME.agent.md` is, as `kirak:NAME`. Claude Code's
tool names work there.

VS Code's "Install Plugin From Source" does not work with this repository: it
looks for a `plugin.json` in the root. Adding the repository as a marketplace works.

The rest is built from vendor docs:
`com.github.copilot/hooks/hooks.json` (Claude Code's shape, `${PLUGIN_ROOT}`,
no tool-name matchers), `com.github.copilot/rules/kirak.instructions.md`
(`applyTo` Kirak files), marketplace `.github/plugin/marketplace.json`.
To check: **VS Code reads both the AP 1.0 root and `.claude-plugin/`** --
confirm nothing loads twice (the main risk of the universal folder); hook
payload tool names.

## Google Antigravity

Checked 2026-12-20, Antigravity CLI (`agy`), Windows 11, workspace plugin at
`.agents/plugins/kirak/` (`plugins/kirak-antigravity/`).

| Question | Result | Status |
|---|---|---|
| Plugin discovery & layout | `.agents/plugins/kirak/` loaded cleanly (`plugin.json` without `$schema`, `displayName`, `suggestedPrompts`, `skills/`, `agents/`, `rules/AGENTS.md`, `hooks.json`, `mcp_config.json`) | verified |
| Always-on rules (`rules/AGENTS.md`) | Loaded alongside project `AGENTS.md` and cited verbatim by the agent | verified |
| Skill triggering | `kirak-model-design`, `kirak-access-control` (+ `references/access-patterns.md`), and `kirak-migrations` all loaded automatically and followed 1.0.13+ conventions (indexes, owner-only `create`, draft validate, `makemigrations` + `migrate`, `KIRAK.md` + `.kirak/spec.json`) | verified |
| Hook command (2027-01-01, 1.6.7) | Runs in the plugin folder, with `cmd` on Windows and, per the docs, `sh` on macOS and Linux. `${PLUGIN_ROOT}` is not expanded in it. The project is the event's `cwd` | verified on Windows |
| `PreToolUse` `run_command` guard (2027-01-01, 1.6.7) | The command is in `toolCall.args.CommandLine`. `ask` does not stop it, `force_ask` does. Print mode, Windows without Git Bash: `kirak deploy --help` is stopped, `kirak --version` runs. In an interactive session it asks first | verified on Windows |
| `SessionStart` and `PostToolUse` (2027-01-01, 1.6.7) | `SessionStart` takes no matcher group and answers with `injectSteps`; `PostToolUse` answers with `overwriteResult`, which replaces the tool's result. Edits arrive as `write_file` and `edit_file`, with `toolCall.args.Path`. The project notes and the check after an edit reach the model | verified on Windows |
| Agents (2027-01-01, 1.6.7) | `tools` in the frontmatter must be a list with Antigravity's own names, or the agent is skipped. There is no search or list tool; the shell does that. `kirak-reviewer` starts as a subagent and reports back | verified on Windows |
| `hooks.json` layout (2027-01-01, 1.6.7) | The hooks are named at the top level (`{"kirak": {"PreToolUse": [...]}}`). The Claude Code layout with `"hooks"` also loads, but the validator advises against it | verified on Windows |
| `mcp_config.json` (2027-01-01, 1.6.7) | `./mcp/kirak-mcp` starts `kirak-mcp.cmd` on Windows, in the plugin folder. No variable names the project, so `kirak-dev` works only with the plugin inside the project | server start verified on Windows |
