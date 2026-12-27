<#
.SYNOPSIS
    Deploy Twiggy Genie (FastAPI + /mcp + React SPA) to Google Cloud Run (staging or production).
.DESCRIPTION
    Enforces strict branch-to-environment isolation and a clean Git working tree:
      - Environment "production" (default): requires checked-out branch `main` -> deploys `twiggy-genie` (min-instances=1).
      - Environment "staging": requires checked-out branch `staging` -> deploys `twiggy-genie-staging` (min-instances=0).
    Builds remotely via Google Cloud Build (no local Docker required) and verifies `/health`.
.EXAMPLE
    .\scripts\deploy-gcp.ps1 -Environment staging -ProjectId "twiggy-518609" -CloudSqlInstance "twiggy-518609:asia-south1:twiggy-pg" -ResendApiKeySecretName "twiggy-resend-api-key"
    .\scripts\deploy-gcp.ps1 -Environment production -ProjectId "twiggy-518609" -CloudSqlInstance "twiggy-518609:asia-south1:twiggy-pg" -ResendApiKeySecretName "twiggy-resend-api-key"
#>
[CmdletBinding()]
param(
    [ValidateSet("production", "staging")]
    [string]$Environment = "production",
    [string]$ProjectId = "",
    [string]$Region = "asia-south1",
    [string]$ServiceName = "",
    [string]$CloudSqlInstance = "",
    [string]$LlmProvider = "gemini",
    [string]$LlmBaseUrl = "https://generativelanguage.googleapis.com/v1beta/openai/",
    [string]$LlmModel = "gemini-3.5-flash-lite",
    [string]$DatabaseSecretName = "",
    [string]$LlmApiKeySecretName = "twiggy-llm-api-key",
    [string]$PublicAppUrl = "",
    [string]$CorsOrigins = "",
    [string]$AllowedOAuthOrigins = "",
    [string]$ResendFromEmail = "Twiggy Genie <twiggy@divyesh.site>",
    [string]$GoogleClientIdSecretName = "twiggy-google-client-id",
    [string]$GoogleClientSecretName = "twiggy-google-client-secret",
    [string]$ResendApiKeySecretName = "twiggy-resend-api-key",
    [string]$AuthOtpSecretName = "twiggy-auth-otp-secret",
    [int]$MinInstances = -1,
    [int]$MaxInstances = -1
)

$ErrorActionPreference = "Stop"

# Resolve strict environment defaults
if ($Environment -eq "production") {
    $requiredBranch = "main"
    if (-not $ServiceName) { $ServiceName = "twiggy-genie" }
    if (-not $DatabaseSecretName) { $DatabaseSecretName = "twiggy-database-url" }
    if (-not $PublicAppUrl) { $PublicAppUrl = "https://twiggy.divyesh.site" }
    if ($MinInstances -lt 0) { $MinInstances = 1 }
    if ($MaxInstances -lt 0) { $MaxInstances = 3 }
} else {
    $requiredBranch = "staging"
    if (-not $ServiceName) { $ServiceName = "twiggy-genie-staging" }
    if (-not $DatabaseSecretName) { $DatabaseSecretName = "twiggy-staging-database-url" }
    if (-not $PublicAppUrl) { $PublicAppUrl = "https://ttwiggy.divyesh.site" }
    if ($MinInstances -lt 0) { $MinInstances = 0 }
    if ($MaxInstances -lt 0) { $MaxInstances = 2 }
}
if (-not $CorsOrigins) { $CorsOrigins = $PublicAppUrl }
if (-not $AllowedOAuthOrigins) { $AllowedOAuthOrigins = $PublicAppUrl }

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path

# Hard safety guard: strictly match branch to target environment + require clean working tree
Push-Location $repoRoot
try {
    $currentBranch = (git rev-parse --abbrev-ref HEAD 2>$null).Trim()
    if ($LASTEXITCODE -ne 0 -or -not $currentBranch) {
        throw "Unable to determine current Git branch. Run this script inside the Twiggy git repository."
    }
    if ($currentBranch -ne $requiredBranch) {
        throw "Refusing to deploy '$Environment' from branch '$currentBranch'. '$Environment' Cloud Run deploys are strictly locked to '$requiredBranch'."
    }

    $dirtyFiles = @(git status --porcelain 2>$null)
    if ($dirtyFiles.Count -gt 0) {
        $preview = ($dirtyFiles | Select-Object -First 10) -join "`n  "
        throw "Refusing to deploy '$Environment' with an unclean working tree on '$requiredBranch'. Commit or stash changes first:`n  $preview"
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

Write-Host "Deploying '$ServiceName' ($Environment) from clean '$requiredBranch' ($gitSha) to Cloud Run (project: $ProjectId, region: $Region, min-instances: $MinInstances)..." -ForegroundColor Cyan

$envVarMap = [ordered]@{
    "APP_ENV"                     = $Environment
    "AUTO_SEED_ON_STARTUP"        = "true"
    "SERVE_FRONTEND"              = "true"
    "LLM_PROVIDER"                = $LlmProvider
    "LLM_BASE_URL"                = $LlmBaseUrl
    "LLM_MODEL"                   = $LlmModel
    "PUBLIC_APP_URL"              = $PublicAppUrl
    "CORS_ORIGINS"                = $CorsOrigins
    "ALLOWED_OAUTH_ORIGINS"       = $AllowedOAuthOrigins
    "RESEND_FROM_EMAIL"           = $ResendFromEmail
    "WEATHER_FETCH_ENABLED"       = "true"
    "CONFIRMATION_TTL_MINUTES"    = "10"
    "AUTH_OTP_TTL_MINUTES"        = "10"
    "AUTH_OTP_RESEND_COOLDOWN_SEC" = "60"
    "AUTH_OTP_MAX_ATTEMPTS"       = "5"
    "AUTH_OTP_HOURLY_LIMIT"       = "6"
}

$tempEnvFile = Join-Path ([System.IO.Path]::GetTempPath()) ("twiggy-cloudrun-env-" + [Guid]::NewGuid().ToString("N") + ".yaml")
$yamlLines = foreach ($entry in $envVarMap.GetEnumerator()) {
    $escaped = ([string]$entry.Value).Replace('\', '\\').Replace('"', '\"')
    "$($entry.Key): `"$escaped`""
}
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllText($tempEnvFile, ($yamlLines -join "`n") + "`n", $utf8NoBom)

$secretList = @(
    "DATABASE_URL=${DatabaseSecretName}:latest",
    "LLM_API_KEY=${LlmApiKeySecretName}:latest"
)
if ($GoogleClientIdSecretName) {
    $secretList += "GOOGLE_CLIENT_ID=${GoogleClientIdSecretName}:latest"
}
if ($GoogleClientSecretName) {
    $secretList += "GOOGLE_CLIENT_SECRET=${GoogleClientSecretName}:latest"
}
if ($ResendApiKeySecretName) {
    $secretList += "RESEND_API_KEY=${ResendApiKeySecretName}:latest"
} else {
    Write-Warning "No -ResendApiKeySecretName provided. Email OTP signup & password reset will return 503 EMAIL_SERVICE_NOT_CONFIGURED in $Environment unless RESEND_API_KEY is mounted."
}
if ($AuthOtpSecretName) {
    $secretList += "AUTH_OTP_SECRET=${AuthOtpSecretName}:latest"
}
$secrets = $secretList -join ","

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
    "--env-vars-file", $tempEnvFile,
    "--set-secrets", $secrets,
    "--labels", "branch=$requiredBranch,env=$Environment,git-sha=$gitSha",
    "--quiet"
)

if ($CloudSqlInstance) {
    $deployArgs += @("--add-cloudsql-instances", $CloudSqlInstance)
}

try {
    & gcloud @deployArgs
    if ($LASTEXITCODE -ne 0) {
        throw "Cloud Run deployment failed with exit code $LASTEXITCODE."
    }
} finally {
    if (Test-Path $tempEnvFile) {
        Remove-Item -Path $tempEnvFile -Force -ErrorAction SilentlyContinue
    }
}

$serviceUrl = (gcloud run services describe $ServiceName --project $ProjectId --region $Region --format "value(status.url)").Trim()
Write-Host "`nDeployed $Environment successfully: $serviceUrl" -ForegroundColor Green

Write-Host "Verifying $serviceUrl/health ..." -ForegroundColor Cyan
$health = Invoke-RestMethod -Uri "$serviceUrl/health" -Method Get -TimeoutSec 30
$health | ConvertTo-Json -Depth 4

Write-Host "Verifying $serviceUrl/api/auth/providers ..." -ForegroundColor Cyan
$providers = Invoke-RestMethod -Uri "$serviceUrl/api/auth/providers" -Method Get -TimeoutSec 30
$providers | ConvertTo-Json -Depth 4

if ($health.status -ne "ok" -or -not $health.llm_configured -or -not $health.resend_configured -or $health.email_delivery_mode -ne "resend") {
    throw "Health verification failed: expected llm_configured=true, resend_configured=true, email_delivery_mode=resend."
}
if (-not $providers.google_enabled -or -not $providers.resend_configured -or $providers.direct_signup_allowed) {
    throw "Auth provider verification failed: expected google_enabled=true, resend_configured=true, direct_signup_allowed=false."
}
Write-Host "All $Environment health & auth provider checks passed!" -ForegroundColor Green
