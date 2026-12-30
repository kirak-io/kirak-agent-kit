# Security Policy

## Reporting a vulnerability

Email **security@kirak.io**, or use
[private vulnerability reporting](https://github.com/kirak-io/kirak-agent-kit/security/advisories/new)
on GitHub.

> [!CAUTION]
> **Do not open a public issue, discussion or pull request for a suspected vulnerability.**

Please include:

- the coding tool and its version, your operating system, and the plugin version
- what an attacker could do
- the steps to reproduce it, with secrets removed

## What to report here

The plugins run on a developer's machine, inside a coding agent. Examples:

- a hook or the MCP launcher running a command that a project's files or an agent's input injected
- a skill, command or hook that exposes secrets, such as the contents of `.env`
- a skill that leads an agent to build an app with missing or weakened access rules
- a way to change the published plugin files without review

Report problems in Kirak itself under the
[Kirak security policy](https://github.com/kirak-io/kirak/blob/main/SECURITY.md), and problems in a
coding tool to its vendor.

The response times, disclosure terms and safe harbor of the Kirak security policy also apply to
this repository.
