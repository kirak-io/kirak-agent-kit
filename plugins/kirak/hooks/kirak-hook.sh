#!/bin/sh
# kirak-hook.sh TOOL EVENT
#
# Started by the coding tool for every hook event. Exits at once,
# silently, outside a Kirak project or before the project has an environment.
# Otherwise runs kirak_hook.py with the project's own Python, so the hook always
# uses the Kirak version the project runs on. stdin (the tool's event JSON)
# passes through unchanged.
#
# Antigravity runs hooks in the plugin folder, which can be outside the project,
# and names the project only in the event's "cwd".

tool="$1"
event="$2"
here=$(dirname "$0")

if [ "$tool" = antigravity ] && [ -z "$KIRAK_HOOK_DIR" ]; then
    input=$(cat)
    KIRAK_HOOK_DIR=$(printf '%s' "$input" | sed -nE 's/.*[{,] *"cwd" *: *"(([^"\\]|\\.)*)".*/\1/p' | sed 's/\\\\/\//g')
    export KIRAK_HOOK_DIR="${KIRAK_HOOK_DIR:-${PWD}}"
    printf '%s' "$input" | sh "$0" "$tool" "$event"
    exit 0
fi

dir="${KIRAK_HOOK_DIR:-${CLAUDE_PROJECT_DIR:-${CURSOR_PROJECT_DIR:-${PWD}}}}"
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
    exit 0
fi

for py in "$root/.venv/Scripts/python.exe" "$root/.venv/bin/python" "$root/venv/Scripts/python.exe" "$root/venv/bin/python"; do
    if [ -f "$py" ]; then
        exec "$py" -B "$here/kirak_hook.py" "$tool" "$event" "$root"
    fi
done
if [ -f "$root/uv.lock" ] && command -v uv >/dev/null 2>&1; then
    exec uv run --no-sync --project "$root" python -B "$here/kirak_hook.py" "$tool" "$event" "$root"
fi
exit 0
