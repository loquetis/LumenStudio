$ErrorActionPreference = "Stop"
$Root = Split-Path $PSScriptRoot -Parent
Set-Location $Root
$Version = (python -c "from app.version import __version__; print(__version__)").Trim()
$Name = "LumenStudio-$Version-win-x64"
Write-Host "Building $Name"

python -m PyInstaller --noconfirm --clean --windowed --name LumenStudio `
  --add-data "web;web" `
  --add-data "app/version.py;app" `
  --add-data "app/tools/transcribe.py;app/tools" `
  --hidden-import uvicorn.logging `
  --hidden-import uvicorn.loops.auto `
  --hidden-import uvicorn.protocols.http.auto `
  --hidden-import uvicorn.protocols.websockets.auto `
  --hidden-import uvicorn.lifespan.on `
  --collect-all webview `
  app/main.py

$Out = Join-Path $Root "dist\$Name"
if (Test-Path $Out) { Remove-Item $Out -Recurse -Force }
New-Item -ItemType Directory -Path $Out | Out-Null
Copy-Item -Recurse (Join-Path $Root "dist\LumenStudio\*") $Out
Copy-Item (Join-Path $Root "README.md") $Out
Copy-Item (Join-Path $Root "LICENSE") $Out
Copy-Item (Join-Path $Root "Start Lumen Studio.bat") $Out -ErrorAction SilentlyContinue

$Zip = Join-Path $Root "dist\$Name.zip"
if (Test-Path $Zip) { Remove-Item $Zip -Force }
Compress-Archive -Path $Out -DestinationPath $Zip
Write-Host "Wrote $Out and $Zip"
