@echo off
setlocal enabledelayedexpansion
title XHS Chrome Debug Port

set "PORT=9222"
if not "%~1"=="" set "PORT=%~1"
set "PROFILE=%USERPROFILE%\.xhs-chrome-profile"
if not exist "%PROFILE%" mkdir "%PROFILE%"

set "CHROME="
for %%P in (
  "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
  "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
  "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"
) do if exist %%P set "CHROME=%%~P"

if "%CHROME%"=="" (
  echo [ERROR] chrome.exe not found. Install Google Chrome first.
  pause
  exit /b 1
)

echo ==========================================================
echo  Starting Chrome with remote debugging
echo  Port    : %PORT%
echo  Profile : %PROFILE%
echo ==========================================================
echo.
echo  1) Log in to Xiaohongshu creator center in the window
echo     that just opened (QR code scan).
echo  2) Keep this window OPEN and do not quit Chrome.
echo  3) Go back to the agent and say "logged in".
echo.

start "" "%CHROME%" --remote-debugging-port=%PORT% --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check --disable-popup-blocking "https://creator.xiaohongshu.com/publish/publish?from=menu&target=image"

echo Waiting for debug port...
for /l %%i in (1,1,30) do (
  powershell -NoProfile -Command "try { (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 'http://127.0.0.1:%PORT%/json/version').StatusCode } catch { exit 1 }" >nul 2>nul
  if !errorlevel! equ 0 goto :ready
  timeout /t 1 >nul
)
echo [ERROR] Debug port did not come up. Check whether Chrome started.
pause
exit /b 1

:ready
echo.
echo [OK] Debug port is ready: http://127.0.0.1:%PORT%
echo      Log in to the creator center, then go back to the agent.
pause
