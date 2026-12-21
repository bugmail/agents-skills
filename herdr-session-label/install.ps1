# herdr 사이드바 agents 에 "✻ <세션명>"(claude) / "⬢ <스레드명>"(codex) 표시 설치.
# 여러 번 실행해도 같은 결과(이미 있는 항목은 건너뜀). 바꾸는 파일은 .bak 으로 먼저 백업한다.
$ErrorActionPreference = "Stop"

# Windows PowerShell 5.1 은 Stop 상태에서 네이티브 stderr 를 종료 오류로 바꾼다 — herdr 호출만 Continue 로.
function Invoke-Herdr {
    $ErrorActionPreference = "Continue"
    & $herdr @args 2>&1 | ForEach-Object { "$_" } | Out-String
}

function Backup($path) { if (Test-Path -LiteralPath $path) { Copy-Item -LiteralPath $path "$path.bak" -Force } }

function Write-Utf8($path, $text, [bool]$bom = $false) {
    [System.IO.File]::WriteAllText($path, $text, (New-Object System.Text.UTF8Encoding $bom))
}

# Claude settings.json / Codex hooks.json 은 hooks 구조가 같다: hooks.<Event>[].hooks[].{type,command,timeout}
function Register-Hooks($jsonPath, $command, $events) {
    $root = if (Test-Path -LiteralPath $jsonPath) {
        Get-Content -LiteralPath $jsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
    } else { [pscustomobject]@{} }
    if (-not $root.PSObject.Properties["hooks"]) { $root | Add-Member hooks ([pscustomobject]@{}) }

    $changed = $false
    foreach ($event in $events) {
        $groups = @()
        if ($root.hooks.PSObject.Properties[$event]) { $groups = @($root.hooks.$event) }
        $exists = $groups | ForEach-Object { $_.hooks } | Where-Object { $_.command -like "*herdr-session-label.ps1*" }
        if ($exists) { Write-Host "      $event : 이미 등록됨"; continue }
        $groups += [pscustomobject]@{ hooks = @([pscustomobject]@{ type = "command"; command = $command; timeout = 10 }) }
        $root.hooks | Add-Member -Force $event $groups
        Write-Host "      $event : 등록"
        $changed = $true
    }
    if ($changed) {
        New-Item -ItemType Directory -Force (Split-Path $jsonPath) | Out-Null
        Backup $jsonPath
        Write-Utf8 $jsonPath ($root | ConvertTo-Json -Depth 32)
    }
}

function Ensure-Integration($agent) {
    $status = Invoke-Herdr integration status
    if ($status -match "(?m)^${agent}: current") { Write-Host "      herdr $agent 연동: 이미 설치됨"; return }
    Write-Host "      herdr $agent 연동 설치"
    Invoke-Herdr integration install $agent | Out-Null
}

# 0. herdr 본체. 없으면 공식 설치 스크립트(https://herdr.dev/install.ps1)를 별도 프로세스로 실행.
#    설치기는 사용자 PATH 레지스트리만 고치므로, 끝난 뒤 이 세션의 PATH 를 레지스트리에서 다시 읽는다.
$herdr = (Get-Command herdr -ErrorAction SilentlyContinue).Source
if (-not $herdr) {
    Write-Host "[0/4] herdr 설치 (https://herdr.dev/install.ps1)"
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://herdr.dev/install.ps1 | iex"
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "User") + ";" + [Environment]::GetEnvironmentVariable("Path", "Machine")
    $herdr = (Get-Command herdr -ErrorAction SilentlyContinue).Source
    if (-not $herdr) {
        Write-Host "herdr 설치에 실패했습니다. 수동 설치: powershell -ExecutionPolicy Bypass -c `"irm https://herdr.dev/install.ps1 | iex`"" -ForegroundColor Red
        exit 1
    }
} else { Write-Host "[0/4] herdr: 이미 설치됨 ($(& $herdr --version))" }

$claudeDir  = Join-Path $env:USERPROFILE ".claude"
$codexDir   = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
$hookScript = Join-Path $claudeDir "hooks\herdr-session-label.ps1"
$configPath = Join-Path $env:APPDATA "herdr\config.toml"
$events     = "SessionStart", "UserPromptSubmit", "Stop"
$hasCodex   = (Test-Path -LiteralPath $codexDir) -or (Get-Command codex -ErrorAction SilentlyContinue)
$hasAgy     = [bool](Get-Command agy -ErrorAction SilentlyContinue)  # Antigravity CLI (Gemini)
$agents     = @("claude") + $(if ($hasCodex) { "codex" } else { @() }) + $(if ($hasAgy) { "agy" } else { @() })

# 1. hook 스크립트 복사 (UTF-8 BOM: Windows PowerShell 5.1 이 한글을 바르게 읽도록)
Write-Host "[1/4] hook 스크립트 복사 -> $hookScript"
New-Item -ItemType Directory -Force (Split-Path $hookScript) | Out-Null
$src = Get-Content -LiteralPath (Join-Path $PSScriptRoot "herdr-session-label.ps1") -Raw -Encoding UTF8
Write-Utf8 $hookScript $src $true

# 2. Claude Code: herdr 연동 + settings.json hook
Write-Host "[2/4] Claude Code"
Ensure-Integration "claude"
Register-Hooks (Join-Path $claudeDir "settings.json") `
    "powershell -NoProfile -ExecutionPolicy Bypass -File `"$hookScript`" -Agent claude" $events

# 3. Codex: native restore integration + Herdr-side plugin (Codex 가 있을 때만)
if ($hasCodex) {
    Write-Host "[3/4] Codex"
    Ensure-Integration "codex"
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'install-codex-plugin.ps1')
    if ($LASTEXITCODE -ne 0) { throw "Codex plugin installation failed: $LASTEXITCODE" }
} else { Write-Host "[3/4] Codex: 설치되어 있지 않아 건너뜀" }

if ($hasAgy) {
    Write-Host "      Antigravity CLI"
    Ensure-Integration "antigravity-cli"
}

# 서브에이전트 트리 플러그인 (Claude·Codex·Antigravity 공용)
if (Get-Command pythonw.exe -ErrorAction SilentlyContinue) {
    Invoke-Herdr plugin link (Join-Path $PSScriptRoot 'subagent-tree') | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Subagent tree plugin registration failed: $LASTEXITCODE" }
    Invoke-Herdr plugin action invoke martyn.subagent-tree.start | Out-Null
    Write-Host "      서브에이전트 트리 플러그인 연결"
    Invoke-Herdr plugin link (Join-Path $PSScriptRoot 'usage-panel') | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Usage panel plugin registration failed: $LASTEXITCODE" }
    Invoke-Herdr plugin action invoke martyn.usage-panel.open | Out-Null
    Write-Host "      사용량 띠 플러그인 연결"
} else { Write-Host "      pythonw.exe 가 없어 서브에이전트 트리를 건너뜀 (Python 3 설치 후 다시 실행)" -ForegroundColor Yellow }

# 4. herdr config.toml: 에이전트 행을 $label 토큰과 서브에이전트 트리로
Write-Host "[4/4] herdr config.toml 사이드바 설정"
$section   = "[ui.sidebar.agents.rows_by_agent]"
$sectionRe = '(?m)^\[ui\.sidebar\.agents\.rows_by_agent\][ \t]*\r?\n'
New-Item -ItemType Directory -Force (Split-Path $configPath) | Out-Null
$toml = if (Test-Path -LiteralPath $configPath) { Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 } else { "" }
if ($null -eq $toml) { $toml = "" }
$original = $toml
foreach ($agent in $agents) {
    # $sub1~$sub8: 실행 중인 서브에이전트 트리(subagent-tree 플러그인). 값이 없는 줄은 herdr 가 접는다.
    $color = @{ claude = '#e08a6b'; codex = '#5fc9b4'; agy = '#7cacf8' }[$agent]
    $labelRows = (@('label') + (1..8 | ForEach-Object { "sub$_" }) | ForEach-Object { ', [{ token = "$' + $_ + '", fg = "' + $color + '" }]' }) -join ''
    $row = $agent + ' = [["state_icon", "machine", "workspace", "tab"]' + $labelRows + ']'
    if ($toml.Contains($row)) { Write-Host "      $agent : 이미 설정됨"; continue }
    $agentRe = "(?m)^$agent[ \t]*=.*$"
    if ($toml -match $sectionRe) {
        $parts = [regex]::Split($toml, $sectionRe, 2)
        $body = $parts[1]
        $next = [regex]::Match($body, '(?m)^\[')
        $head = if ($next.Success) { $body.Substring(0, $next.Index) } else { $body }
        $tail = if ($next.Success) { $body.Substring($next.Index) } else { "" }
        $head = if ($head -match $agentRe) { [regex]::Replace($head, $agentRe, $row.Replace('$', '$$')) } else { "$row`r`n$head" }
        $toml = $parts[0] + "$section`r`n" + $head + $tail
    } else {
        $toml = $toml.TrimEnd() + "`r`n`r`n$section`r`n$row`r`n"
    }
    Write-Host "      $agent : 설정"
}
if ($toml -ne $original) {
    Backup $configPath
    Write-Utf8 $configPath $toml
}
$reload = Invoke-Herdr server reload-config
if ($reload -match '"status":"applied"') { Write-Host "      herdr 설정 다시 읽음" }
elseif ($reload -match 'server_not_running') { Write-Host "      herdr 가 꺼져 있음 - 다음에 herdr 를 켤 때 적용됩니다" }
else { Write-Host "      herdr 설정 다시 읽기 결과: $reload" -ForegroundColor Yellow }

Write-Host ""
Write-Host "완료. 새로 여는 세션부터 '✻ 세션명'(claude) / '⬢ 세션명'(codex) / '✦ 대화 제목'(Antigravity) 으로 표시됩니다." -ForegroundColor Green
Write-Host "이미 열려 있는 세션은 다시 시작하거나 메시지를 하나 보내면 갱신됩니다."
if ($hasCodex) {
    Write-Host "Codex: Herdr plugin에서 실제 pane과 세션명을 동기화합니다. 기존 Codex 훅을 캐시한 세션은 재개 후 적용됩니다." -ForegroundColor Yellow
}
