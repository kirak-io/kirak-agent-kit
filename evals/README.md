# Evals

Scenario tasks run with and without the Kirak plugin, then checked in code. Our own runner is used instead of `claude plugin eval`, which
has no custom-code graders and refuses shell access on native Windows.

## One-time setup

```bash
# eval database (PostgreSQL on port 55432)
docker run -d --name kirak-eval-pg -e POSTGRES_PASSWORD=kirakeval -p 55432:5432 postgres:16

# wheel cache for fast, offline fixture venvs (kirak comes from ../kirak)
.venv/Scripts/python.exe -m pip wheel -w evals/.cache/wheels "../kirak[postgres,notifications-ses,ai,ai-openai,ai-anthropic,mcp]" python-dotenv pytest httpx
```

## Run

```bash
python evals/runner/run.py --tag baseline --arm without --arm with --runs 1
python evals/runner/run.py --scenario 01-blog-comments --arm with
python evals/runner/run.py --tag hard --arm without --arm with # existing apps with real faults
python evals/runner/run.py --tag smoke --no-agent        # test the harness, no Claude usage
python evals/runner/run.py --rescore evals/results/<run> # re-apply changed scenario asserts
python evals/runner/triggers.py                          # does each prompt load the right skill?
```

Each run builds a fresh `kirak new` project in `~/.kirak-evals/` (outside any
repository, so no parent `CLAUDE.md` or `AGENTS.md` leaks in), with its own
venv and database, then runs `claude -p` with or without
`--plugin-dir plugins/kirak`, isolated from your own Claude Code settings
(`--setting-sources project,local`, `--strict-mcp-config`). Results:
`evals/results/<timestamp>/summary.md` and `results.json`. `KIRAK_EVAL_WORKDIR`
moves the projects; on Windows keep that path short, or installing packages fails.

Runs with the plugin also get its `kirak-dev` MCP server, and no other. Users have
it only after installing `kirak[dev-mcp]`. The summary shows if the server
connected and how often it was called. Results from before this column was added
had no MCP server, so do not compare their scores with newer ones.

**Not sandboxed.** The agent runs as you, limited by the tool allow-list in
`runner/run.py` and its working directory. Where Claude Code uses PowerShell,
`runner/approve.py` also approves the project's own `kirak` and `python`.
On Windows, Smart App Control can block the `kirak.exe` that pip creates; such a run
is listed as an error and left out of the mean. Run only scenarios from this repo.
Each run uses Claude usage (roughly USD 0.5-3 at list price per scenario);
the runner stops at the first usage-limit message.

## Scenarios

`scenarios/<id>/scenario.toml`: the prompt, run limits and `[[assert]]` checks.
Optional, in the order they are applied: `manifest_setup` (a change to
`kirak.json`), `files/` (the starting project), the first migration, `seed.py`
(rows in the database), `after/` (files changed after that) and `manifest_patch`. Every run also gets the common checks:
`kirak validate --strict`, migrations generated and applied, the Kirak-first
scan (`src/hooks/kirak_scan.py`: no own database connection, no raw SQL, no
vendor SDK outside a provider, no settings from the environment), no secret
in `kirak.json`, and the installed Kirak package unchanged.

Assert kinds (`runner/checks.py`): `model_exists`, `access_condition`,
`role_not_allowed`, `module_enabled`, `provider_type`, `file_regex`
(`present = false` for absence, `exclude`), `manifest_value` (`under` a
section), `model_field_absent`, `app_tests`.

`app_tests` is for what an app does, not how it is written. It names a pytest file
next to `scenario.toml` that the agent does not get. After the run it starts the
project's app and calls it as new users (`runner/app_plugin.py`); each test is one
check. Use it for the `hard` scenarios: an app that already exists, a report of what
is wrong, and a fix that is easy to get half right. Before adding one, check that the
untouched project fails it and that a correct solution passes every test.
