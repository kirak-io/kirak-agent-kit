#!/bin/sh
# kirak-mcp.sh
#
# Started by the coding tool to launch the kirak-dev MCP server over stdio.
# Finds the project's own Python (so the MCP server matches the installed
# Kirak) and runs `kirak dev mcp --read-only --features facts,debug`.

# Copilot starts the server in the plugin folder and names the project in COPILOT_SESSION_CWD.
# Grok Build starts it in the home folder and lists the open folders, separated by commas.
dir="${CLAUDE_PROJECT_DIR:-${COPILOT_SESSION_CWD:-${WORKSPACE_FOLDER_PATHS%%,*}}}"
dir="${dir:-${PWD}}"
root=""
while [ -n "$dir" ]; do
    if [ -f "$dir/kirak.json" ]; then
        root="$dir"
        break
    fi
    parent=$(dirname "$dir")
    if [ "$parent" = "$dir" ]; then
        break
    fi
    dir="$parent"
done
if [ -z "$root" ]; then
    echo "kirak-dev MCP: not in a Kirak project (no kirak.json found)." >&2
    exit 1
fi

# The server answers for its working directory.
cd "$root" || exit 1
for py in "$root/.venv/Scripts/python.exe" "$root/.venv/bin/python" "$root/venv/Scripts/python.exe" "$root/venv/bin/python"; do
    if [ -f "$py" ]; then
        exec "$py" -m kirak dev mcp --read-only --features facts,debug
    fi
done
if [ -f "$root/uv.lock" ] && command -v uv >/dev/null 2>&1; then
    exec uv run --no-sync --project "$root" kirak dev mcp --read-only --features facts,debug
fi
echo "kirak-dev MCP: no Python environment found; install kirak[dev-mcp] in .venv or uv." >&2
exit 1
