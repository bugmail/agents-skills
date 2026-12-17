$ErrorActionPreference = 'Stop'
$herdr = if ($env:HERDR_BIN_PATH) { $env:HERDR_BIN_PATH } else { (Get-Command herdr.exe -ErrorAction Stop).Source }
$python = Get-Command python.exe -ErrorAction SilentlyContinue
if (-not $python) { throw 'Python 3.11+ is required.' }
$executable = $python.Source
& $executable -X utf8 (Join-Path $PSScriptRoot 'disable_legacy_codex_hooks.py')
if ($LASTEXITCODE -ne 0) { throw 'Legacy Codex hook validation failed.' }
& $herdr plugin link $PSScriptRoot --enabled
if ($LASTEXITCODE -ne 0) { throw 'Herdr plugin registration failed.' }
& $executable -X utf8 (Join-Path $PSScriptRoot 'disable_legacy_codex_hooks.py') --apply
if ($LASTEXITCODE -ne 0) { throw 'Legacy Codex hook update failed.' }
& $herdr plugin action invoke martyn.codex-session-label.sync
if ($LASTEXITCODE -ne 0) { throw 'Herdr plugin sync action could not be launched.' }
