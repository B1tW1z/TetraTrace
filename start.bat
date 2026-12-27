@echo off
rem Start all of TetraTrace on Windows (Docker Desktop or Podman Desktop).
rem   start.bat             everything, including the optional upstream workers
rem   start.bat -Minimal    without the upstream workers (smaller download)
rem   start.bat -Rebuild    rebuild images after changing ui\, server\ or workers\
rem   start.bat -NoAI       without the local AI model (Ollama + Qwen2.5 3B, ~7 GB)
rem The admin password is printed on first run. Missing Docker? Run install.bat.
setlocal
cd /d "%~dp0"
call "%~dp0install.bat" -Check >nul 2>&1
if errorlevel 1 (
  echo Docker or Podman is missing or not running.
  choice /C YN /M "Run the installer now"
  if errorlevel 2 exit /b 1
  call "%~dp0install.bat" || exit /b 1
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\start.ps1" %*
exit /b %errorlevel%
