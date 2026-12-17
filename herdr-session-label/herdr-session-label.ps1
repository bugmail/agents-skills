# herdr 사이드바에 "<기호> <세션명>" 을 (✻ claude, ⬢ codex) 띄운다 (config.toml 의 $label 토큰).
# 세션명
#   claude: transcript 의 마지막 customTitle(/rename)
#   codex : $CODEX_HOME\session_index.jsonl 의 thread_name (session_id 기준)
#   없으면 터미널 제목
param([string]$Agent = "claude")

if ($env:HERDR_ENV -ne "1" -or [string]::IsNullOrWhiteSpace($env:HERDR_PANE_ID)) { exit 0 }

$reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [System.Text.Encoding]::UTF8)
try { $payload = $reader.ReadToEnd() | ConvertFrom-Json } catch { exit 0 }
if (-not [string]::IsNullOrWhiteSpace($payload.agent_id)) { exit 0 }

function Get-LastJsonLine($path, $match) {
    if (-not $path -or -not (Test-Path -LiteralPath $path)) { return $null }
    $hit = Select-String -LiteralPath $path -SimpleMatch $match -Encoding UTF8 | Select-Object -Last 1
    if (-not $hit) { return $null }
    try { return $hit.Line | ConvertFrom-Json } catch { return $null }
}

function Get-TranscriptTitle($path, $sessionId) {
    if (-not $path -or -not (Test-Path -LiteralPath $path)) { return $null }
    $cacheDir = Join-Path $env:TEMP "herdr-label"
    $key = if ($sessionId) { $sessionId } else { [IO.Path]::GetFileNameWithoutExtension($path) }
    $cachePath = Join-Path $cacheDir "$key.json"
    $offset = [int64]0; $title = $null
    if (Test-Path -LiteralPath $cachePath) {
        try { $cache = Get-Content -LiteralPath $cachePath -Raw -Encoding UTF8 | ConvertFrom-Json; $offset = [int64]$cache.offset; $title = $cache.title } catch {}
    }
    $stream = $null
    try {
        $stream = [IO.File]::Open($path, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite)
        if ($offset -gt $stream.Length) { $offset = 0; $title = $null }
        $stream.Seek($offset, [IO.SeekOrigin]::Begin) | Out-Null
        $reader = New-Object IO.StreamReader($stream, [Text.Encoding]::UTF8)
        while ($null -ne ($line = $reader.ReadLine())) {
            if ($line.StartsWith('{"type":"custom-title"')) {
                try { $t = ($line | ConvertFrom-Json).customTitle; if ($t) { $title = $t } } catch {}
            }
        }
        $offset = $stream.Length
    } catch {} finally { if ($stream) { $stream.Dispose() } }
    try {
        New-Item -ItemType Directory -Force -Path $cacheDir | Out-Null
        @{ offset = $offset; title = $title } | ConvertTo-Json -Compress | Set-Content -LiteralPath $cachePath -Encoding UTF8
    } catch {}
    return $title
}

$herdr = if ([string]::IsNullOrWhiteSpace($env:HERDR_BIN_PATH)) { "herdr" } else { $env:HERDR_BIN_PATH }
# herdr 출력은 UTF-8 — 콘솔 코드페이지(CP949)로 읽으면 한글 제목이 깨져 JSON 파싱이 실패한다.
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$name = $null
if ($Agent -eq "codex") {
    $codexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
    if ($payload.session_id) {
        $name = (Get-LastJsonLine (Join-Path $codexHome "session_index.jsonl") "`"$($payload.session_id)`"").thread_name
    }
} else {
    # 2026-11-18: 긴 세션의 transcript 는 수백 MB 라 매번 전체를 Select-String 하면 10초를 넘겨 훅이 타임아웃됐다.
    # 세션마다 마지막으로 읽은 위치와 제목을 %TEMP% 에 저장해 두고, 그 뒤에 늘어난 부분만 읽는다.
    $name = Get-TranscriptTitle $payload.transcript_path $payload.session_id
}
if ([string]::IsNullOrWhiteSpace($name)) {
    try { $name = ((& $herdr agent get $env:HERDR_PANE_ID 2>$null) | ConvertFrom-Json).result.agent.terminal_title_stripped } catch {}
    # codex 제목은 "<스레드> | <프로젝트>" 형식
    if ($Agent -eq "codex" -and $name) { $name = ($name -replace '\s+\|\s+[^|]*$', '') }
}
$icon = if ($Agent -eq "codex") { "⬢" } else { "✻" }
$label = if ([string]::IsNullOrWhiteSpace($name)) { "$icon $Agent" } else { "$icon $name" }
try { & $herdr pane report-metadata $env:HERDR_PANE_ID --source user:session-name --token "label=$label" 2>$null | Out-Null } catch {}
exit 0
