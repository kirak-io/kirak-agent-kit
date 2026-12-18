"""
Dump the installed Kirak's CLI, Dev MCP, schema, and AGENTS.md surface to JSON.

    python tools/surface.py                        print JSON to stdout
    python tools/surface.py --out docs/core-surface.json

Used by tools/lint.py (via subprocess with the kirak Python) to detect drift
between kirak-agent-kit and kirak-core.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any


def _collect_click_tree(cmd: Any, prefix: tuple[str, ...] = ()) -> dict[str, dict[str, list[str]]]:
    """Walk a Click/Typer command tree into {'cmd sub': {'flags': [...], 'subcommands': [...]}}."""
    flags: set[str] = set()
    for param in getattr(cmd, "params", ()):
        for opt in getattr(param, "opts", ()):
            if opt.startswith("-"):
                flags.add(opt)
        for opt in getattr(param, "secondary_opts", ()):
            if opt.startswith("-"):
                flags.add(opt)
    flags.add("--help")
    subcommands = sorted(getattr(cmd, "commands", {}).keys())
    key = " ".join(prefix)
    tree: dict[str, dict[str, list[str]]] = {
        key: {"flags": sorted(flags), "subcommands": subcommands},
    }
    for name, sub in sorted(getattr(cmd, "commands", {}).items()):
        tree.update(_collect_click_tree(sub, (*prefix, name)))
    return tree


def _collect_schema_keys(node: Any, out: set[str]) -> None:
    """Recursively collect every declared property name in a JSON Schema."""
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict):
            for key, sub in props.items():
                out.add(key)
                _collect_schema_keys(sub, out)
        for k, v in node.items():
            if k != "properties":
                _collect_schema_keys(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_schema_keys(item, out)


def _collect_schemas(version: str) -> dict[str, dict[str, list[str]]]:
    from kirak.schemas import SCHEMA_NAMES, export_schema

    result: dict[str, dict[str, list[str]]] = {}
    for name in sorted(SCHEMA_NAMES):
        doc = export_schema(name, version)
        top_keys = sorted((doc.get("properties") or {}).keys())
        all_keys: set[str] = set()
        _collect_schema_keys(doc, all_keys)
        result[name] = {
            "top_level": top_keys,
            "all_keys": sorted(all_keys),
        }
    return result


def _collect_mcp_tools_ast() -> dict[str, list[str]]:
    """Fallback when the optional `mcp` package is not installed in this venv."""
    import ast
    import inspect
    import kirak.cli.mcp_dev as mcp_dev_pkg

    server_path = Path(mcp_dev_pkg.__file__).resolve().parent / "server.py"
    tree = ast.parse(server_path.read_text(encoding="utf-8"))
    out: dict[str, list[str]] = {}
    for node in ast.walk(tree):
        if not isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
            continue
        if not node.name.startswith("kirak_"):
            continue
        is_tool = any(
            isinstance(dec, ast.Call)
            and (
                (isinstance(dec.func, ast.Attribute) and dec.func.attr == "tool")
                or (isinstance(dec.func, ast.Name) and dec.func.id == "tool")
            )
            for dec in node.decorator_list
        )
        if is_tool:
            params = sorted(arg.arg for arg in node.args.args if arg.arg != "self")
            out[node.name] = params
    return dict(sorted(out.items()))


def _collect_mcp_tools() -> dict[str, list[str]]:
    try:
        from kirak.cli.mcp_dev.server import build_server
    except ImportError:
        return _collect_mcp_tools_ast()

    server = build_server()
    tools = asyncio.run(server.list_tools())
    out: dict[str, list[str]] = {}
    for tool in tools:
        schema = getattr(tool, "inputSchema", None) or {}
        params = sorted((schema.get("properties") or {}).keys()) if isinstance(schema, dict) else []
        out[tool.name] = params
    return dict(sorted(out.items()))


def collect_surface() -> dict[str, Any]:
    """Return the installed Kirak's CLI, Dev MCP, schema, and AGENTS.md surface."""
    import typer
    from kirak.__version__ import __version__
    from kirak.cli.app import full_app
    from kirak.cli.commands.new import _AGENTS_MD

    root_cmd = typer.main.get_command(full_app())
    return {
        "kirak_version": __version__,
        "cli": _collect_click_tree(root_cmd),
        "mcp_tools": _collect_mcp_tools(),
        "schemas": _collect_schemas(__version__),
        "agents_md": _AGENTS_MD,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Dump the installed Kirak surface to JSON.")
    parser.add_argument("--out", type=Path, default=None, help="Write JSON to this file instead of stdout")
    args = parser.parse_args(argv)

    data = collect_surface()
    text = json.dumps(data, indent=2, ensure_ascii=True) + "\n"
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
