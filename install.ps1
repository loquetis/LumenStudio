$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root
Write-Host "Installing Lumen Studio 1.0.2 from source..."
if (-not (Test-Path ".venv")) {
  python -m venv .venv
}
& .\.venv\Scripts\python.exe -m pip install -U pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
Write-Host "Done. Start with 'Start Lumen Studio.bat' or: .\.venv\Scripts\python.exe -m app"
