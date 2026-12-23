<#
.SYNOPSIS
    Deploy Twiggy Genie (FastAPI + /mcp + React SPA) to Google Cloud Run (always-active).
.DESCRIPTION
    Builds remotely via Google Cloud Build (no local Docker required) and deploys to Cloud Run
    with min-instances=1, auto-HTTPS, 300s streaming timeout, and Google Secret Manager bindings.
.EXAMPLE
    .\scripts\deploy-gcp.ps1 -ProjectId "my-gcp-project-id"
    .\scripts\deploy-gcp.ps1 -ProjectId "my-gcp-project-id" -CloudSqlInstance "my-proj:asia-south1:twiggy-pg"
#>
[CmdletBinding()]
param(
    [string]$ProjectId = "",
    [string]$Region = "asia-south1",
    [string]$ServiceName = "twiggy-genie",
    [string]$CloudSqlInstance = "",
    [string]$LlmProvider = "gemini",
    [string]$LlmModel = "gemini-2.5-flash",
    [string]$DatabaseSecretName = "twiggy-database-url",
    [string]$LlmApiKeySecretName = "twiggy-llm-api-key",
    [int]$MinInstances = 1,
    [int]$MaxInstances = 3
)

$ErrorActionPreference = "Stop"

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

# Hard safety guard: only allow production deploys from a clean `main` branch
Push-Location $repoRoot
try {
    $currentBranch = (git rev-parse --abbrev-ref HEAD 2>$null).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $currentBranch) {
        throw "Unable to determine current Git branch. Run this script inside the Twiggy git repository."
    }
    if ($currentBranch -ne "main") {
        throw "Refusing to deploy from branch '$currentBranch'. Production Cloud Run deploys are strictly locked to 'main' (promote via staging -> CI -> main first)."
    }

    $dirtyFiles = @(git status --porcelain 2>$null)
    if ($dirtyFiles.Count -gt 0) {
        $preview = ($dirtyFiles | Select-Object -First 10) -join "`n  "
        throw "Refusing to deploy with an unclean working tree on 'main'. Commit or stash changes first:`n  $preview"
    }

    $gitSha = (git rev-parse --short HEAD).Trim()
} finally {
    Pop-Location
}

# Ensure gcloud is available even if installed in a fresh shell
$gcloudCmd = Get-Command gcloud -ErrorAction SilentlyContinue
if (-not $gcloudCmd) {
    $candidatePaths = @(
        "$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin",
        "$env:ProgramFiles(x86)\Google\Cloud SDK\google-cloud-sdk\bin",
        "$env:ProgramFiles\Google\Cloud SDK\google-cloud-sdk\bin"
    )
    foreach ($p in $candidatePaths) {
        if (Test-Path (Join-Path $p "gcloud.cmd")) {
            $env:Path = "$p;$env:Path"
            $gcloudCmd = Get-Command gcloud -ErrorAction SilentlyContinue
            break
        }
    }
}
if (-not $gcloudCmd) {
    throw "gcloud CLI not found. Install Google Cloud SDK first (winget install --id Google.CloudSDK --exact)."
}

if (-not $ProjectId) {
    $ProjectId = (gcloud config get-value project 2>$null).Trim()
}
if (-not $ProjectId -or $ProjectId -eq "(unset)") {
    throw "No GCP ProjectId provided or configured. Pass -ProjectId '<your-project-id>' or run 'gcloud config set project <id>'."
}

Write-Host "Deploying '$ServiceName' from clean 'main' ($gitSha) to Cloud Run (project: $ProjectId, region: $Region, min-instances: $MinInstances)..." -ForegroundColor Cyan

$envVars = @(
    "APP_ENV=production",
    "AUTO_SEED_ON_STARTUP=true",
    "SERVE_FRONTEND=true",
    "LLM_PROVIDER=$LlmProvider",
    "LLM_MODEL=$LlmModel"
) -join ","

$secrets = @(
    "DATABASE_URL=${DatabaseSecretName}:latest",
    "LLM_API_KEY=${LlmApiKeySecretName}:latest"
) -join ","

$deployArgs = @(
    "run", "deploy", $ServiceName,
    "--project", $ProjectId,
    "--region", $Region,
    "--source", $repoRoot,
    "--allow-unauthenticated",
    "--min-instances", "$MinInstances",
    "--max-instances", "$MaxInstances",
    "--cpu", "1",
    "--memory", "512Mi",
    "--timeout", "300",
    "--port", "8080",
    "--set-env-vars", $envVars,
    "--set-secrets", $secrets,
    "--labels", "branch=main,git-sha=$gitSha",
    "--quiet"
)

if ($CloudSqlInstance) {
    $deployArgs += @("--add-cloudsql-instances", $CloudSqlInstance)
}

& gcloud @deployArgs
if ($LASTEXITCODE -ne 0) {
    throw "Cloud Run deployment failed with exit code $LASTEXITCODE."
}

$serviceUrl = (gcloud run services describe $ServiceName --project $ProjectId --region $Region --format "value(status.url)").Trim()
Write-Host "`nDeployed successfully: $serviceUrl" -ForegroundColor Green

Write-Host "Verifying $serviceUrl/health ..." -ForegroundColor Cyan
$health = Invoke-RestMethod -Uri "$serviceUrl/health" -Method Get -TimeoutSec 30
$health | ConvertTo-Json -Depth 4
