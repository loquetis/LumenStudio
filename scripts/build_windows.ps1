$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$Version = (Get-Content (Join-Path $Root "VERSION") -Raw).Trim()
$Name = "LumenStudio-$Version-win-x64"
Write-Host "Building $Name"

python -m PyInstaller --noconfirm --clean packaging/lumen_engine.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$Publish = Join-Path $Root "dist\wpf"
if (Test-Path $Publish) { Remove-Item $Publish -Recurse -Force }
dotnet publish native/LumenStudio.App/LumenStudio.App.csproj -c Release -r win-x64 --self-contained true -o $Publish
if ($LASTEXITCODE -ne 0) { throw "WPF publish failed" }

$Out = Join-Path $Root "dist\$Name"
if (Test-Path $Out) { Remove-Item $Out -Recurse -Force }
New-Item -ItemType Directory -Path $Out | Out-Null
Copy-Item -Recurse (Join-Path $Publish "*") $Out
New-Item -ItemType Directory -Path (Join-Path $Out "engine") | Out-Null
Copy-Item -Recurse (Join-Path $Root "dist\LumenEngine\*") (Join-Path $Out "engine")
Copy-Item (Join-Path $Root "README.md") $Out
Copy-Item (Join-Path $Root "LICENSE") $Out
Copy-Item (Join-Path $Root "VERSION") $Out

$Zip = Join-Path $Root "dist\$Name.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path $Out -DestinationPath $Zip

$Inno = @(
  "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
  "${env:ProgramFiles}\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Inno) { throw "Inno Setup compiler not found" }
& $Inno (Join-Path $Root "packaging\installer.iss")
Write-Host "Wrote $Out, $Zip and installer"
