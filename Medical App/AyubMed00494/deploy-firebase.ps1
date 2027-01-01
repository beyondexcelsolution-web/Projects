$ErrorActionPreference = "Continue"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $scriptDir

Write-Host ""
Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "  AyubMed00494 PWA & APK -> Firebase Hosting Deploy" -ForegroundColor Cyan
Write-Host "  Account: ayubmedicalstoreclient@gmail.com" -ForegroundColor Yellow
Write-Host "  Target : https://medstore-billing.web.app" -ForegroundColor Green
Write-Host "====================================================" -ForegroundColor Cyan
Write-Host ""

$pemPath = Join-Path $env:TEMP "medstore-win-root-cas.pem"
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

$fbCli = Join-Path $env:USERPROFILE ".cache\firebase\tools\lib\node_modules\firebase-tools\lib\bin\firebase.js"
if (Test-Path $fbCli) {
  & node $fbCli deploy --only hosting --project medstore-billing --account ayubmedicalstoreclient@gmail.com
} else {
  firebase deploy --only hosting --project medstore-billing --account ayubmedicalstoreclient@gmail.com
}

if ($LASTEXITCODE -eq 0) {
  Write-Host ""
  Write-Host "SUCCESS! AyubMed00494 PWA is LIVE at: https://medstore-billing.web.app/" -ForegroundColor Green
  Write-Host "APK Download URL: https://medstore-billing.web.app/AyubMed00494.apk" -ForegroundColor Cyan
}
