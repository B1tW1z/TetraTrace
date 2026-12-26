@echo off
rem TetraTrace installer for Windows: checks for a container engine and, if it is
rem missing, asks before installing Docker Desktop with winget.
rem   install.bat          ask before installing
rem   install.bat -Check   only report (exit code 1 if something is missing)
setlocal
set CHECK=0
if /I "%~1"=="-Check" set CHECK=1

echo TetraTrace dependency check (Windows)
docker compose version >nul 2>&1
if not errorlevel 1 (
  echo   ok       Docker with Compose v2
  goto :done
)
podman compose version >nul 2>&1
if not errorlevel 1 (
  echo   ok       Podman with compose
  goto :done
)
echo   missing  container engine: Docker Desktop (or Podman Desktop^)
if "%CHECK%"=="1" exit /b 1

where winget >nul 2>&1
if errorlevel 1 (
  echo   winget is not available. Install Docker Desktop from
  echo   https://www.docker.com/products/docker-desktop/ and run start.bat again.
  exit /b 1
)
choice /C YN /M "Install Docker Desktop with winget (needs WSL 2; may ask for admin rights)"
if errorlevel 2 exit /b 1
winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
if errorlevel 1 (
  echo   Installing Docker Desktop failed. Install it manually, then run start.bat.
  exit /b 1
)
echo.
echo Docker Desktop is installed. Start it once (and sign out and in if Windows asks),
echo wait until it says "Engine running", then run start.bat.
exit /b 1

:done
echo.
echo Everything TetraTrace needs is installed. Run start.bat
exit /b 0
