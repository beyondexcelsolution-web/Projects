param(
  [string]$ProjectId = "rsconstruction-416b7",
  [string]$RtdbUrl = "https://rsconstruction-416b7-default-rtdb.asia-southeast1.firebasedatabase.app",
  [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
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

if (-not (Get-Command firebase.cmd -ErrorAction SilentlyContinue)) {
  Write-Host "Installing firebase-tools globally..." -ForegroundColor Yellow
  & "$env:ProgramFiles\nodejs\npm.cmd" install -g firebase-tools
  $env:PATH = "$env:APPDATA\npm;$env:PATH"
}

if (-not $NonInteractive) {
  $inputPid = Read-Host "Enter Firebase Project ID [$ProjectId]"
  if ($inputPid -and $inputPid.Trim()) { $ProjectId = $inputPid.Trim() }
  $inputRtdb = Read-Host "Enter Firebase RTDB URL [$RtdbUrl]"
  if ($inputRtdb -and $inputRtdb.Trim()) { $RtdbUrl = $inputRtdb.Trim().TrimEnd("/") }
}

@{ projects = @{ default = $ProjectId } } | ConvertTo-Json -Depth 3 | Set-Content (Join-Path $pwaDir ".firebaserc") -Encoding UTF8
$cfgJs = @"
window.RS_FIREBASE_CONFIG = {
  projectId: "$ProjectId",
  rtdbUrl: "$RtdbUrl"
};
"@
Set-Content (Join-Path $pwaDir "firebase-config.js") $cfgJs -Encoding UTF8

$fbExe = Join-Path $env:APPDATA "npm\firebase.cmd"
if (-not (Test-Path $fbExe)) { $fbExe = "firebase.cmd" }

$loginOut = (& $fbExe login:list 2>&1) | Out-String
if ($loginOut -match "No authorized accounts" -or $LASTEXITCODE -ne 0) {
  Write-Host "Opening Google Sign-In for Firebase..." -ForegroundColor Yellow
  & $fbExe login
}

Write-Host "Deploying Employee PWA & Database Rules to https://$ProjectId.web.app ..." -ForegroundColor Green
& $fbExe deploy --only hosting,database --project $ProjectId
if ($LASTEXITCODE -eq 0) {
  Write-Host "SUCCESS! LIVE AT: https://$ProjectId.web.app" -ForegroundColor Green
} else {
  Write-Host "Retrying hosting-only deploy..." -ForegroundColor Yellow
  & $fbExe deploy --only hosting --project $ProjectId
}
