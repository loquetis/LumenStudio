@echo off
setlocal
cd /d "%~dp0"
if exist "LumenStudio.exe" (
  start "" "LumenStudio.exe" %*
) else if exist "native\LumenStudio.App\bin\Release\net8.0-windows\win-x64\LumenStudio.exe" (
  start "" "native\LumenStudio.App\bin\Release\net8.0-windows\win-x64\LumenStudio.exe" %*
) else (
  echo Build the WPF app first: dotnet build native\LumenStudio.sln -c Release
)
endlocal
