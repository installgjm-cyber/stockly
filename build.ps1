$ErrorActionPreference = "Stop"

if (-not $IsWindows -and $env:OS -ne "Windows_NT") {
    throw "Executable CetakKu hanya dapat dibangun di Windows."
}

python -m PyInstaller --noconfirm --clean --onefile --windowed --name CetakKu-Server `
    --collect-all pymupdf --collect-all pystray --collect-all PIL `
    --hidden-import win32timezone --hidden-import win32print server_main.py
if ($LASTEXITCODE -ne 0) {
    throw "Build CetakKu-Server gagal."
}

python -m PyInstaller --noconfirm --clean --onefile --windowed --name CetakKu-Client `
    --collect-all pystray --collect-all PIL client_main.py
if ($LASTEXITCODE -ne 0) {
    throw "Build CetakKu-Client gagal."
}

New-Item -ItemType Directory -Force -Path ".\downloads" | Out-Null
Copy-Item ".\dist\CetakKu-Server.exe" ".\downloads\CetakKu-Server.exe" -Force
Copy-Item ".\dist\CetakKu-Client.exe" ".\downloads\CetakKu-Client.exe" -Force

Write-Output "Executable tersedia di dist\CetakKu-Server.exe dan dist\CetakKu-Client.exe"
