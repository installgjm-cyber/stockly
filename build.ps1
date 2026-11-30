$ErrorActionPreference = "Stop"

if (-not $IsWindows -and $env:OS -ne "Windows_NT") {
    throw "Executable Maz-Print hanya dapat dibangun di Windows."
}

python -m PyInstaller --noconfirm --clean --onefile --windowed --name Maz-Print-Server `
    --icon=Logo.ico --add-data "Logo.ico;." --add-data "Logo.png;." `
    --collect-all pymupdf --collect-all pystray --collect-all PIL --collect-all zeroconf `
    --hidden-import win32timezone --hidden-import win32print server_main.py
if ($LASTEXITCODE -ne 0) {
    throw "Build Maz-Print-Server gagal."
}

python -m PyInstaller --noconfirm --clean --onefile --windowed --name Maz-Print-Client `
    --icon=Logo.ico --add-data "Logo.ico;." --add-data "Logo.png;." `
    --collect-all pymupdf --collect-all pystray --collect-all PIL --collect-all zeroconf `
    --hidden-import pythoncom --hidden-import pywintypes --hidden-import win32timezone `
    client_main.py
if ($LASTEXITCODE -ne 0) {
    throw "Build Maz-Print-Client gagal."
}

New-Item -ItemType Directory -Force -Path ".\downloads" | Out-Null
Copy-Item ".\dist\Maz-Print-Server.exe" ".\downloads\Maz-Print-Server.exe" -Force
Copy-Item ".\dist\Maz-Print-Client.exe" ".\downloads\Maz-Print-Client.exe" -Force

Write-Output "Executable tersedia di dist\Maz-Print-Server.exe dan dist\Maz-Print-Client.exe"
