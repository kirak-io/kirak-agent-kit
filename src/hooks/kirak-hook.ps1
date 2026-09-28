# kirak-hook.ps1 TOOL EVENT
#
# Windows twin of kirak-hook.sh, for tools that run hook commands without a POSIX
# shell. Exits at once, silently, outside a Kirak project or before the project
# has an environment; otherwise runs kirak_hook.py with the project's own Python.
# stdin (the tool's event JSON) passes through unchanged.

param([string]$Tool, [string]$Event)

$dir = $env:CLAUDE_PROJECT_DIR
if (-not $dir) { $dir = $env:CURSOR_PROJECT_DIR }
if (-not $dir) { $dir = (Get-Location).Path }

$root = $null
while ($dir) {
    if (Test-Path -LiteralPath (Join-Path $dir "kirak.json")) { $root = $dir; break }
    $parent = Split-Path -Parent $dir
    if (-not $parent -or $parent -eq $dir) { break }
    $dir = $parent
}
if (-not $root) { exit 0 }

$script = Join-Path $PSScriptRoot "kirak_hook.py"
$stdin = [Console]::In.ReadToEnd()
foreach ($rel in @(".venv\Scripts\python.exe", ".venv\bin\python", "venv\Scripts\python.exe", "venv\bin\python")) {
    $py = Join-Path $root $rel
    if (Test-Path -LiteralPath $py) {
        $stdin | & $py -B $script $Tool $Event $root
        exit 0
    }
}
exit 0
