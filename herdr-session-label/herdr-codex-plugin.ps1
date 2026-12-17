$ErrorActionPreference = 'Stop'
$python = Get-Command python.exe -ErrorAction SilentlyContinue
if (-not $python) { throw 'Python 3.11+ is required.' }
$executable = $python.Source
& $executable -X utf8 (Join-Path $PSScriptRoot 'herdr_codex_pane.py') --sync --report
exit $LASTEXITCODE
