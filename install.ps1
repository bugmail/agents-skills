# 사용법:
#   .\install.ps1                    # 사용자 전역: ~\.claude\skills + ~\.agents\skills
#   .\install.ps1 -Project D:\MyGame # 프로젝트: <경로>\.claude\skills + <경로>\.agents\skills
param([string]$Project = "")
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

if ($Project) {
  $claudeDir = Join-Path $Project ".claude\skills"; $codexDir = Join-Path $Project ".agents\skills"
} else {
  $claudeDir = Join-Path $HOME ".claude\skills"; $codexDir = Join-Path $HOME ".agents\skills"
}
New-Item -ItemType Directory -Force -Path $claudeDir, $codexDir | Out-Null

foreach ($pair in @(@("claude", $claudeDir), @("codex", $codexDir))) {
  Get-ChildItem -Directory (Join-Path $here "skills\$($pair[0])") | ForEach-Object {
    $dest = Join-Path $pair[1] $_.Name
    if (Test-Path $dest) { Remove-Item -Recurse -Force $dest }
    Copy-Item -Recurse $_.FullName $dest
  }
}
Write-Host "Claude Code -> $claudeDir"
Write-Host "Codex       -> $codexDir"
Write-Host "두 에이전트를 재시작하면 스킬이 로드됩니다."
