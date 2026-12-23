@echo off
setlocal EnableExtensions
chcp 65001 >nul

set "XHS_MONITOR_LOG=%~1"
set "XHS_MONITOR_PID=%~2"
set "XHS_MONITOR_DONE=%~3"

if "%XHS_MONITOR_LOG%"=="" goto :usage
if "%XHS_MONITOR_PID%"=="" goto :usage
if "%XHS_MONITOR_DONE%"=="" goto :usage

title 小红书图文笔记自动化 - 实时进度
echo 小红书图文笔记自动化 - 实时进度
echo 日志：%XHS_MONITOR_LOG%
echo 关闭此窗口不会中止主流程。
echo ============================================================

if not exist "%XHS_MONITOR_LOG%" type nul > "%XHS_MONITOR_LOG%"

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ^
  "$log=$env:XHS_MONITOR_LOG; $mainPid=[int]$env:XHS_MONITOR_PID; $done=$env:XHS_MONITOR_DONE;" ^
  "$job=Start-Job -ScriptBlock { param($path) Get-Content -LiteralPath $path -Wait -Encoding UTF8 } -ArgumentList $log;" ^
  "try { while ((Get-Process -Id $mainPid -ErrorAction SilentlyContinue) -and -not (Test-Path -LiteralPath $done)) { Receive-Job $job; Start-Sleep -Milliseconds 500 }; Start-Sleep -Seconds 1; Receive-Job $job } finally { Stop-Job $job -ErrorAction SilentlyContinue; Remove-Job $job -Force -ErrorAction SilentlyContinue }"

echo.
echo ============================================================
echo 流程已结束，可以关闭此窗口。
exit /b 0

:usage
echo ERROR: monitor.bat requires log path, process ID and completion marker.
exit /b 2
