param(
    [Parameter(Mandatory=$true)][string]$VersionName,
    [Parameter(Mandatory=$true)][int]$VersionCode,
    [Parameter(Mandatory=$true)][string[]]$Changes,
    [switch]$Lifetime,
    [string]$ProjectsRepoUrl = "https://github.com/beyondexcelsolution-web/Projects.git",
    [string]$Subfolder = "mahala_project"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

# 1. Update pubspec.yaml version
$pubspec = Join-Path $root "mahala_android\pubspec.yaml"
(Get-Content $pubspec) -replace '^version:\s*.*$', "version: $VersionName+$VersionCode" | Set-Content $pubspec

# 2. Target GitHub raw base inside Projects/<Subfolder>/app_updates
$repoPath = ($ProjectsRepoUrl -replace '^https://github\.com/', '' -replace '^git@github\.com:', '' -replace '\.git$', '')
$rawBase = "https://raw.githubusercontent.com/$repoPath/main/$Subfolder/app_updates"

# 3. Build signed APK
Set-Location (Join-Path $root "mahala_android")
$demoFlag = if ($Lifetime) { "false" } else { "true" }
C:\src\flutter\bin\flutter.bat build apk --release --no-pub --dart-define=DEMO_MODE=$demoFlag --dart-define=UPDATE_URL="$rawBase/update.json"
if ($LASTEXITCODE -ne 0) { throw "APK build failed!" }

# 4. Copy APK + write app_updates/update.json
$apkDest = Join-Path $root "app_updates\Mahala_Enterprises_Latest.apk"
Copy-Item "build\app\outputs\flutter-apk\app-release.apk" $apkDest -Force

$manifest = [ordered]@{
    version_name = $VersionName
    version_code = $VersionCode
    released_at  = (Get-Date -Format "yyyy-MM-dd")
    apk_url      = "$rawBase/Mahala_Enterprises_Latest.apk"
    changes      = $Changes
} | ConvertTo-Json -Depth 4
[System.IO.File]::WriteAllText((Join-Path $root "app_updates\update.json"), $manifest, (New-Object System.Text.UTF8Encoding($false)))

# 5. Commit local workspace repo
Set-Location $root
git add app_updates/ mahala_android/ pubspec.yaml 2>$null
git add app_updates/ mahala_android/
git commit -m "Release v$VersionName ($VersionCode)" | Out-Null

# 6. Sync subfolder to Projects monorepo and push
$tempClone = Join-Path $env:TEMP "Projects_mahala_sync"
if (Test-Path $tempClone) { Remove-Item -Recurse -Force $tempClone }
git clone --depth 1 --branch main $ProjectsRepoUrl $tempClone
if ($LASTEXITCODE -ne 0) { throw "Failed to clone $ProjectsRepoUrl" }

$targetSub = Join-Path $tempClone $Subfolder
New-Item -ItemType Directory -Force -Path $targetSub | Out-Null
robocopy $root $targetSub /MIR /XD .git venv build .dart_tool .gradle dist backups __pycache__ releases /XF *.jks *.keystore *.db *.log | Out-Null
if ($LASTEXITCODE -ge 8) { throw "robocopy failed with exit code $LASTEXITCODE" }

Set-Location $tempClone
git add $Subfolder
git commit -m "[$Subfolder] Release v$VersionName ($VersionCode)"
git push origin main
if ($LASTEXITCODE -ne 0) { throw "git push to $ProjectsRepoUrl failed!" }

Set-Location $root
Remove-Item -Recurse -Force $tempClone -ErrorAction SilentlyContinue
Write-Host "`nPushed v$VersionName ($VersionCode) to $rawBase/update.json !" -ForegroundColor Green
