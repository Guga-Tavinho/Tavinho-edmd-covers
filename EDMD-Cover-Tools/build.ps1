# Gera o executavel da EDMD Cover Tools em dist\EDMD-Cover-Tools.exe
#   powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
python -m pip install --quiet --upgrade Pillow pyinstaller
python -m PyInstaller EDMD-Cover-Tools.spec --noconfirm --clean
Write-Host "Pronto: dist\EDMD-Cover-Tools.exe"
