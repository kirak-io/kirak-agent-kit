# kirak-hook.ps1 TOOL EVENT
#
# Windows twin of kirak-hook.sh, for tools that run hook commands without a POSIX
# shell. Exits at once, silently, outside a Kirak project or before the project
# has an environment; otherwise runs kirak_hook.py with the project's own Python.
# Python inherits stdin (the tool's event JSON): a PowerShell pipe would re-encode it.
#
# Antigravity runs hooks in the plugin folder, which can be outside the project,
# and names the project only in the event's "cwd". Reading it uses stdin up, so
# Python then gets the same bytes again.

param([string]$Tool, [string]$Event)

$bytes = $null
$dir = $env:CLAUDE_PROJECT_DIR
if ($Tool -eq "antigravity") {
    $buffer = New-Object System.IO.MemoryStream
    [Console]::OpenStandardInput().CopyTo($buffer)
    $bytes = $buffer.ToArray()
    try { $dir = ([System.Text.Encoding]::UTF8.GetString($bytes) | ConvertFrom-Json).cwd } catch { exit 0 }
}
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
foreach ($rel in @(".venv\Scripts\python.exe", ".venv\bin\python", "venv\Scripts\python.exe", "venv\bin\python")) {
    $py = Join-Path $root $rel
    if (Test-Path -LiteralPath $py) {
        if ($null -eq $bytes) {
            & $py -B $script $Tool $Event $root
            exit 0
        }
        $start = New-Object System.Diagnostics.ProcessStartInfo $py, "-B `"$script`" $Tool $Event `"$root`""
        $start.UseShellExecute = $false
        $start.RedirectStandardInput = $true
        $python = [System.Diagnostics.Process]::Start($start)
        $python.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length)
        $python.StandardInput.Close()
        $python.WaitForExit()
        exit 0
    }
}
exit 0
