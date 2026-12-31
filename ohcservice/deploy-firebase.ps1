$ErrorActionPreference = "Stop"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

Write-Host ""
Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "  AttendPro PWA -> Firebase Hosting Deployer" -ForegroundColor Cyan
Write-Host "  Target: https://attendpro-portal.web.app" -ForegroundColor Green
Write-Host "====================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Export Windows Root CAs so Node.js verifies Google HTTPS cleanly
$pemPath = Join-Path $env:TEMP "ohc-win-root-cas.pem"
$certs = @(Get-ChildItem Cert:\LocalMachine\Root; Get-ChildItem Cert:\CurrentUser\Root) | Sort-Object Thumbprint -Unique
$sb = New-Object System.Text.StringBuilder
foreach ($c in $certs) {
  $b64 = [Convert]::ToBase64String($c.RawData, [Base64FormattingOptions]::InsertLineBreaks)
  [void]$sb.AppendLine("-----BEGIN CERTIFICATE-----")
  [void]$sb.AppendLine($b64)
  [void]$sb.AppendLine("-----END CERTIFICATE-----")
}
[System.IO.File]::WriteAllText($pemPath, $sb.ToString())
$env:NODE_EXTRA_CA_CERTS = $pemPath

# 2. Locate local cached Firebase CLI (zero npm download needed!)
$fbCli = Join-Path $env:USERPROFILE ".cache\firebase\tools\lib\node_modules\firebase-tools\lib\bin\firebase.js"
if (-not (Test-Path $fbCli)) {
  Write-Host "Installing Firebase CLI..." -ForegroundColor Yellow
  npm install -g firebase-tools
  $fbCmd = "firebase"
} else {
  $fbCmd = $null
}

function Run-Firebase {
  param([string[]]$ArgsList)
  if ($fbCmd) {
    & $fbCmd @ArgsList
  } else {
    & node $fbCli @ArgsList
  }
}

# 3. Sign in to Google if not already authorized
$loginOut = (Run-Firebase @("login:list") 2>&1) | Out-String
if ($loginOut -match "No authorized accounts") {
  Write-Host "Opening Google Sign-In in your browser (sign in with the account that owns virendermobileapp)..." -ForegroundColor Yellow
  Run-Firebase @("login")
  if ($LASTEXITCODE -ne 0) {
    Write-Host "Login failed or cancelled." -ForegroundColor Red
    exit 1
  }
}

# 4. Deploy PWA (web/ folder) to Firebase Hosting
Write-Host ""
Write-Host "Deploying AttendPro PWA to https://attendpro-portal.web.app ..." -ForegroundColor Green
Run-Firebase @("deploy", "--only", "hosting:attendpro-portal", "--project", "virendermobileapp")

if ($LASTEXITCODE -eq 0) {
  Write-Host ""
  Write-Host "SUCCESS! Your AttendPro PWA is LIVE at:" -ForegroundColor Green
  Write-Host "  https://attendpro-portal.web.app" -ForegroundColor Cyan
  Write-Host ""
} else {
  Write-Host ""
  Write-Host "Deploy failed. Make sure you logged in with the Google account that owns 'virendermobileapp'." -ForegroundColor Red
}
