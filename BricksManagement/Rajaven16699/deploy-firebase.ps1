param(
  [string]$ProjectId = "rsconstruction-416b7",
  [string]$RtdbUrl = "https://rsconstruction-416b7-default-rtdb.asia-southeast1.firebasedatabase.app",
  [switch]$NonInteractive
)

$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$pwaDir = Join-Path $scriptDir "employee_pwa"
Set-Location $pwaDir

# Export Windows Root CAs so Node.js/Firebase CLI verifies Google HTTPS cleanly
$pemPath = Join-Path $env:TEMP "rs-win-root-cas.pem"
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

$env:PATH = "$env:ProgramFiles\nodejs;$env:APPDATA\npm;$env:PATH"
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  Write-Host "Installing OpenJS.NodeJS.LTS via winget..." -ForegroundColor Yellow
  winget install --id OpenJS.NodeJS.LTS -e --accept-package-agreements --accept-source-agreements
  $env:PATH = "$env:ProgramFiles\nodejs;$env:APPDATA\npm;$env:PATH"
}

$fbExe = Join-Path $env:APPDATA "npm\firebase.cmd"
if (-not (Test-Path $fbExe)) {
  Write-Host "Installing firebase-tools globally..." -ForegroundColor Yellow
  & "$env:ProgramFiles\nodejs\npm.cmd" install -g firebase-tools --no-audit --no-fund
}
if (-not (Test-Path $fbExe)) { $fbExe = "firebase.cmd" }

if (-not $NonInteractive) {
  $inputPid = Read-Host "Enter Firebase Project ID [$ProjectId]"
  if ($inputPid -and $inputPid.Trim()) { $ProjectId = $inputPid.Trim() }
  $inputRtdb = Read-Host "Enter Firebase RTDB URL [$RtdbUrl]"
  if ($inputRtdb -and $inputRtdb.Trim()) { $RtdbUrl = $inputRtdb.Trim().TrimEnd("/") }
}

$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText((Join-Path $pwaDir ".firebaserc"), ((@{ projects = @{ default = $ProjectId } } | ConvertTo-Json -Depth 3) + "`n"), $utf8NoBom)
$cfgJs = @"
window.RS_FIREBASE_CONFIG = {
  projectId: "$ProjectId",
  rtdbUrl: "$RtdbUrl"
};
"@
[System.IO.File]::WriteAllText((Join-Path $pwaDir "firebase-config.js"), ($cfgJs + "`n"), $utf8NoBom)

$loginOut = (& $fbExe login:list 2>&1) | Out-String
if ($loginOut -match "No authorized accounts" -or $LASTEXITCODE -ne 0) {
  Write-Host "Opening Google Sign-In in browser (Allow with your Firebase Google account)..." -ForegroundColor Yellow
  & $fbExe login
  if ($LASTEXITCODE -ne 0) {
    Write-Host "Google Login cancel ya fail ho gaya. Dobara try karein." -ForegroundColor Red
    exit 1
  }
}

# Pick or create a clean Hosting site ID WITHOUT random suffix like -416b7
$candidates = @("rsconstruction", "rsconstruction-app", "rsconstruction-portal", "rsconstruction-web", "rsconstruction-in", "vr-rsconstruction")
$chosenSite = ""

$sitesJson = (& $fbExe hosting:sites:list --project $ProjectId --json 2>$null) | Out-String
if ($sitesJson) {
  try {
    $parsed = $sitesJson | ConvertFrom-Json
    $siteObjs = @()
    if ($parsed.result -and $parsed.result.sites) { $siteObjs = $parsed.result.sites }
    elseif ($parsed.sites) { $siteObjs = $parsed.sites }
    foreach ($so in $siteObjs) {
      $sname = ($so.name -split "/")[-1]
      if ($sname -and $sname -ne $ProjectId -and $sname -notmatch "416b7") {
        $chosenSite = $sname
        break
      }
    }
  } catch {}
}

if (-not $chosenSite) {
  foreach ($cand in $candidates) {
    Write-Host "Checking clean link https://$cand.web.app ..." -ForegroundColor Cyan
    & $fbExe hosting:sites:create $cand --project $ProjectId 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) {
      $chosenSite = $cand
      break
    }
  }
}

if (-not $chosenSite) {
  $chosenSite = $ProjectId
}

# Update firebase.json with clean Hosting site
$fbConfig = @{
  database = @{ rules = "database.rules.json" }
  hosting  = @{
    site   = $chosenSite
    public = "."
    ignore = @("firebase.json", ".firebaserc", "database.rules.json", "**/.*")
  }
}
$fbConfig | ConvertTo-Json -Depth 4 | ForEach-Object { [System.IO.File]::WriteAllText((Join-Path $pwaDir "firebase.json"), ($_ + "`n"), $utf8NoBom) }

$liveUrl = "https://$chosenSite.web.app"
Write-Host ""
Write-Host "Deploying RS Construction Employee PWA to $liveUrl ..." -ForegroundColor Green
& $fbExe deploy --only hosting,database --project $ProjectId
if ($LASTEXITCODE -ne 0) {
  Write-Host "Retrying hosting-only deploy..." -ForegroundColor Yellow
  & $fbExe deploy --only hosting --project $ProjectId
}

if ($LASTEXITCODE -eq 0) {
  # Save clean URL directly into local RS Construction SQLite database if Python exists
  $pyExe = Join-Path $scriptDir ".venv\Scripts\python.exe"
  if (Test-Path $pyExe) {
    Set-Location $scriptDir
    & $pyExe -c "from firebase_sync import relay_manager; relay_manager.save_config('$ProjectId', '$RtdbUrl', '$liveUrl')" 2>$null
  }
  Write-Host ""
  Write-Host "==========================================================" -ForegroundColor Green
  Write-Host "  SUCCESS! Employee Mobile & Laptop PWA is LIVE at:" -ForegroundColor Green
  Write-Host "  $liveUrl" -ForegroundColor Cyan
  Write-Host "==========================================================" -ForegroundColor Green
  Write-Host ""
} else {
  Write-Host "Deploy failed. Make sure you logged in with the Google account owning $ProjectId." -ForegroundColor Red
}
