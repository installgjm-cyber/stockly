$ErrorActionPreference = "Stop"

if (-not $IsWindows -and $env:OS -ne "Windows_NT") {
    throw "Executable CetakKu hanya dapat dibangun di Windows."
}

python -m PyInstaller --noconfirm --clean --onefile --windowed --name CetakKu-Server `
    --collect-all pymupdf --hidden-import win32timezone --hidden-import win32print server_main.py
if ($LASTEXITCODE -ne 0) {
    throw "Build CetakKu-Server gagal."
}

python -m PyInstaller --noconfirm --clean --onefile --windowed --name CetakKu-Client `
    client_main.py
if ($LASTEXITCODE -ne 0) {
    throw "Build CetakKu-Client gagal."
}

Write-Output "Executable tersedia di dist\CetakKu-Server.exe dan dist\CetakKu-Client.exe"
