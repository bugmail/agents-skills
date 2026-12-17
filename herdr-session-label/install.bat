@echo off
rem herdr sidebar: show session names and running subagents (double-click to install)
rem pwsh(7) keeps settings.json formatting tidy; fall back to Windows PowerShell 5.1.
where pwsh >nul 2>nul
if %errorlevel%==0 (
    pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
) else (
    powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
)
pause
