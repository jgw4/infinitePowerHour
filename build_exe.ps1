param(
    [string]$Python = "py"
)

$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

& $Python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name InfinitePowerHour `
    --add-data "img\beer_icon.png;img" `
    app.py

Write-Host ""
Write-Host "Build complete:"
Write-Host "dist\InfinitePowerHour.exe"
