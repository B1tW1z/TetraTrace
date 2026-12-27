# TetraTrace start script for Windows (called by start.bat).
# Same steps as deployment/Dockerfile/start.sh: secrets, containers, migrations,
# admin user, workflow templates.
param(
    [switch]$Minimal,  # skip the optional upstream workers
    [switch]$Rebuild,  # rebuild images after changing ui/, server/ or workers/
    [switch]$NoAI      # skip the local AI model (Ollama + Qwen2.5 3B, ~7 GB)
)
$ErrorActionPreference = "Stop"
Set-Location ([System.IO.Path]::Combine($PSScriptRoot, "..", "deployment", "Dockerfile"))

function Get-RandomString([int]$Length) {
    $chars = [char[]]"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
    $bytes = New-Object byte[] $Length
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

# --- Container engine -----------------------------------------------------------
$compose = $null
docker compose version *> $null
if ($LASTEXITCODE -eq 0) { $compose = @("docker", "compose") }
else {
    podman compose version *> $null
    if ($LASTEXITCODE -eq 0) { $compose = @("podman", "compose") }
}
if (-not $compose) {
    Write-Host "Docker Desktop (or Podman) is not running or not installed. Run install.bat first." -ForegroundColor Yellow
    exit 1
}
$composeArgs = @("--env-file", "config_latest.env", "-f", "docker-compose_latest.yml")
if (-not $Minimal) { $composeArgs += @("--profile", "extra") }
# Local AI: the server only reports a model when these are set (empty = AI off).
$aiModel = ""
if (-not $NoAI) {
    $composeArgs += @("--profile", "ai")
    $aiModel = if ($env:TETRATRACE_AI_MODEL) { $env:TETRATRACE_AI_MODEL } else {
        ((Get-Content "config_latest.env" | Where-Object { $_ -match "^TETRATRACE_AI_MODEL=" }) -replace "^TETRATRACE_AI_MODEL=", "")
    }
    $env:TETRATRACE_OLLAMA_URL = "http://tetratrace-ollama:11434"
} else { $env:TETRATRACE_OLLAMA_URL = "" }
$env:TETRATRACE_AI_MODEL = $aiModel
function Invoke-Compose { & $compose[0] $compose[1..($compose.Length - 1)] @composeArgs @args }

New-Item -ItemType Directory -Force -Path "data/postgresql", "config/prometheus" | Out-Null

# --- Secrets --------------------------------------------------------------------
if (-not (Test-Path "secrets.env")) {
    if (Get-ChildItem "data/postgresql" -Force | Select-Object -First 1) {
        $pg = "openrelik"
        Write-Host "WARNING: existing database uses the old default password 'openrelik'." -ForegroundColor Yellow
    } else { $pg = Get-RandomString 32 }
    Set-Content -Path "secrets.env" -Value "POSTGRES_PASSWORD=$pg" -NoNewline -Encoding ascii
    Write-Host "Generated secrets.env"
}
$env:POSTGRES_PASSWORD = ((Get-Content "secrets.env" | Where-Object { $_ -like "POSTGRES_PASSWORD=*" }) -split "=", 2)[1]

# Only the SHA-256 hashes of the keys that used to be committed to git are kept.
$leakedHashes = @("4e384d2636ae716e3c338d75aaadf71ce5257fee7cd66b6a203fd13b014174c0", "3ebf7d751558162753e30df769d4a49993e45b5c5fc71973aba6d1e6c762e25b")
function Test-LeakedKey {
    $sha = [System.Security.Cryptography.SHA256]::Create()
    foreach ($m in [regex]::Matches((Get-Content "config/settings.toml" -Raw), '(?m)^secret_(?:session|jwt)_key = "([^"]*)"')) {
        $hash = -join ($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($m.Groups[1].Value)) | ForEach-Object { $_.ToString("x2") })
        if ($leakedHashes -contains $hash) { return $true }
    }
    return $false
}
if (-not (Test-Path "config/settings.toml")) {
    (Get-Content "config/settings.toml.template" -Raw) `
        -replace "__SECRET_SESSION_KEY__", (Get-RandomString 64) `
        -replace "__SECRET_JWT_KEY__", (Get-RandomString 64) `
        -replace "__POSTGRES_PASSWORD__", $env:POSTGRES_PASSWORD |
        Set-Content "config/settings.toml" -NoNewline -Encoding utf8
    Write-Host "Generated config/settings.toml with new session and JWT keys"
} elseif (Test-LeakedKey) {
    (Get-Content "config/settings.toml" -Raw) `
        -replace '(?m)^secret_session_key = .*$', "secret_session_key = `"$(Get-RandomString 64)`"" `
        -replace '(?m)^secret_jwt_key = .*$', "secret_jwt_key = `"$(Get-RandomString 64)`"" |
        Set-Content "config/settings.toml" -NoNewline -Encoding utf8
    Write-Host "Rotated the session and JWT keys (everyone must sign in again)"
}
if (-not ((Get-Content "config/settings.toml" -Raw) -match '(?m)^\[auth\.registration\]')) {
    Add-Content "config/settings.toml" "`n[auth.registration]`nenabled = true`nrequire_approval = true`ndefault_role = `"viewer`""
}

# --- Containers -----------------------------------------------------------------
if ($Rebuild) {
    Write-Host "[1/5] Rebuilding images and recreating containers..."
    Invoke-Compose up -d --build --force-recreate
} else {
    Write-Host "[1/5] Starting containers..."
    Invoke-Compose up -d
}
if ($LASTEXITCODE -ne 0) { Write-Host "Starting the containers failed." -ForegroundColor Red; exit 1 }

Write-Host "[2/5] Waiting for the server on http://localhost:8710 ..."
$up = $false
for ($i = 0; $i -lt 90; $i++) {
    try { Invoke-WebRequest -UseBasicParsing -Uri "http://localhost:8710" -TimeoutSec 2 | Out-Null; $up = $true; break }
    catch { if ($_.Exception.Response) { $up = $true; break }; Start-Sleep -Seconds 2 }
}
if (-not $up) { Write-Host "Server did not come up; check: docker logs tetratrace-server" -ForegroundColor Red; exit 1 }

Write-Host "[3/5] Running database migrations..."
Invoke-Compose exec -T tetratrace-server bash -c "cd /app/openrelik/datastores/sql && alembic upgrade head"

Write-Host "[4/5] Ensuring admin user exists..."
Invoke-Compose exec -T tetratrace-server python admin.py user-details admin *> $null
if ($LASTEXITCODE -eq 0) {
    if ($env:TETRATRACE_ADMIN_PASSWORD) {
        Invoke-Compose exec -T tetratrace-server python admin.py change-password admin --password $env:TETRATRACE_ADMIN_PASSWORD | Out-Null
        Write-Host "Updated the password of user 'admin'."
    } else { Write-Host "User 'admin' already exists." }
} else {
    $password = if ($env:TETRATRACE_ADMIN_PASSWORD) { $env:TETRATRACE_ADMIN_PASSWORD } else { Get-RandomString 16 }
    Invoke-Compose exec -T tetratrace-server python admin.py create-user admin --password $password --admin | Out-Null
    Write-Host "Created user 'admin' with password: $password" -ForegroundColor Green
}

Write-Host "[5/5] Adding ready-made workflow templates..."
for ($i = 0; $i -lt 20; $i++) {
    $seed = (Invoke-Compose exec -T tetratrace-server python admin.py seed-templates 2>&1 | Out-String)
    if ($seed -notmatch "skipped: worker tetratrace-") { break }
    Start-Sleep -Seconds 6
}
$seed -split "`n" | Where-Object { $_ -match "^TetraTrace:|template\(s\) created" } | ForEach-Object { "  $_" }

Write-Host ""
if (-not $NoAI) {
    Write-Host "Local AI: making sure the model $aiModel is downloaded..."
    Invoke-Compose exec -T tetratrace-ollama ollama pull $aiModel | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Host "  $aiModel ready (offline, CPU)" }
    else { Write-Host "  Could not download the model; the assistant works without it. Retry: start.bat" -ForegroundColor Yellow }
}

Write-Host "TetraTrace is running: http://localhost:8711" -ForegroundColor Green
