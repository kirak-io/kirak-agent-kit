# kirak-mcp.ps1
#
# Windows twin of kirak-mcp.sh for tools that launch MCP servers via PowerShell.
# Runs `kirak dev mcp --read-only --features facts,debug` with the project's own Python.

$dir = $env:CLAUDE_PROJECT_DIR
# Copilot starts the server in the plugin folder and names the project here.
if (-not $dir) { $dir = $env:COPILOT_SESSION_CWD }
# Grok Build starts it in the home folder and lists the open folders, separated by commas.
if (-not $dir -and $env:WORKSPACE_FOLDER_PATHS) { $dir = $env:WORKSPACE_FOLDER_PATHS.Split(",")[0] }
if (-not $dir) { $dir = (Get-Location).Path }

$root = $null
while ($dir) {
    if (Test-Path -LiteralPath (Join-Path $dir "kirak.json")) { $root = $dir; break }
    $parent = Split-Path -Parent $dir
    if (-not $parent -or $parent -eq $dir) { break }
    $dir = $parent
}
if (-not $root) {
    [Console]::Error.WriteLine("kirak-dev MCP: not in a Kirak project (no kirak.json found).")
    exit 1
}

# The server answers for its working directory.
Set-Location -LiteralPath $root
foreach ($rel in @(".venv\Scripts\python.exe", ".venv\bin\python", "venv\Scripts\python.exe", "venv\bin\python")) {
    $py = Join-Path $root $rel
    if (Test-Path -LiteralPath $py) {
        & $py -m kirak dev mcp --read-only --features facts,debug
        exit $LASTEXITCODE
    }
}
if ((Test-Path -LiteralPath (Join-Path $root "uv.lock")) -and (Get-Command uv -ErrorAction SilentlyContinue)) {
    & uv run --no-sync --project $root kirak dev mcp --read-only --features facts,debug
    exit $LASTEXITCODE
}
[Console]::Error.WriteLine("kirak-dev MCP: no Python environment found; install kirak[dev-mcp] in .venv or uv.")
exit 1
