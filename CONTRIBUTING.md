# Contributing to the Kirak Agent Kit

Thank you for contributing! This repository holds the plugins that teach AI coding tools to
build [Kirak](https://github.com/kirak-io/kirak) backends.

## Ways to contribute

- **Report a problem** -- open an [issue](https://github.com/kirak-io/kirak-agent-kit/issues):
  a skill that gave wrong advice, a hook that blocked or missed something, an install that failed.
- **Check a coding tool** -- most tools in the README's install table are built from vendor docs
  only. Try one and tell us what worked; results go in [docs/tool-matrix.md](docs/tool-matrix.md).
- **Improve a skill, hook or command** -- open a pull request (see below).
- **Ask a question** -- use the [Kirak discussions](https://github.com/kirak-io/kirak/discussions)
  or [Discord](https://discord.gg/49s5hkVTJu).

A bug in Kirak itself, such as a wrong answer from a `kirak` command, belongs in the
[kirak repository](https://github.com/kirak-io/kirak/issues).

> [!WARNING]
> **Do not report security problems in public.** Follow [SECURITY.md](SECURITY.md).

For anything bigger than a small fix, open an issue first so we can agree on the approach.
By taking part you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).

## Development setup

You need Python 3.11 or newer.

```bash
git clone https://github.com/kirak-io/kirak-agent-kit.git
cd kirak-agent-kit
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install pytest jsonschema asyncpg kirak
```

CI installs Kirak from its `main` branch, so a skill can fail there and pass on your machine.
To test against the same code:

```bash
pip install "kirak @ git+https://github.com/kirak-io/kirak.git@main"
```

## Making a change

1. Edit files in `src/` only. `plugins/` and the marketplace files are generated from it.
2. Rebuild and check:

   ```bash
   python tools/build.py
   python tools/lint.py
   python -m pytest
   ```

3. Commit the generated files together with your change. CI fails when they are out of date.
4. Add a line to [CHANGELOG.md](CHANGELOG.md) under `[Unreleased]`.

## Content rules

- **No copied facts.** A skill names the `kirak` command that gives a fact
  (`kirak providers payments --json`). It never lists providers, environment variables, field
  types or endpoints, because they would go out of date.
- **Kirak first.** Skills follow `src/skills/_shared/kirak-first.md`: data only through Kirak's
  model layer, no raw SQL, a provider before integration code, every model secured.
- **Every skill** has frontmatter (`name` is the folder name with the `kirak-` prefix, and a
  `description`), includes `run-kirak` and `kirak-first`, and ends with a `## Verify` section.
- **ASCII only** in everything under `src/`.
- **Tool-specific content** goes in `src/vendor/<tool>/`. Update `docs/tool-matrix.md` only with
  what you checked yourself.
- **Standard library only** in build tools (Python 3.11+) and the hook script (Python 3.9+).

`tools/lint.py` checks many of these rules.

## Evals

The [evals](evals/README.md) run a coding agent on sample tasks with and without the plugin. They
use your own Claude account and cost money, so they are optional for a pull request. If you ran
any, include the results.

## Sign off your commits

Kirak uses the [Developer Certificate of Origin](DCO): a statement that you have the right to
submit your contribution. You keep your copyright. Add the sign-off with `-s`:

```bash
git commit -s -m "Explain tenant keys in the model design skill"
```

To sign off commits you already made, run `git rebase --signoff main`. The name and email must
match the commit author.

Contributions are licensed under the [Apache License 2.0](LICENSE.md), the same as the project.
