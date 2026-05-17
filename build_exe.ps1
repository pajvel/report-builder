$ErrorActionPreference = "Stop"

Set-Location -Path (Split-Path -Parent $MyInvocation.MyCommand.Path)

function Stop-ReportBuilderProcesses {
  Write-Host "Stopping running ReportBuilder processes (if any)..."
  Get-Process -Name "ReportBuilder" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
  cmd /c "taskkill /F /IM ReportBuilder.exe /T >nul 2>nul" | Out-Null
  Start-Sleep -Milliseconds 600
}

function Remove-WithRetry([string]$PathToRemove) {
  if (-not (Test-Path $PathToRemove)) {
    return
  }
  for ($i = 0; $i -lt 20; $i++) {
    try {
      Remove-Item -Path $PathToRemove -Force -ErrorAction Stop
      return
    } catch {
      Start-Sleep -Milliseconds 250
    }
  }
  if (Test-Path $PathToRemove) {
    throw "Failed to remove file: $PathToRemove. It is likely locked by a running process."
  }
}

Stop-ReportBuilderProcesses
Remove-WithRetry ".\dist\ReportBuilder.exe"

Write-Host "Checking Python build dependencies..."
py -3 -c "import PyInstaller, webview, docx, lxml; from PIL import ImageGrab" 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Installing missing Python dependencies..."
  py -3 -m pip install pyinstaller pywebview python-docx lxml pillow
  if ($LASTEXITCODE -ne 0) {
    throw "Failed to install Python dependencies."
  }
}

Write-Host "Building frontend (ot4et_ebachilka)..."
Push-Location .\ot4et_ebachilka
if (-not (Test-Path .\node_modules)) {
  npm install
  if ($LASTEXITCODE -ne 0) {
    Pop-Location
    throw "npm install failed"
  }
}

npm run build
if ($LASTEXITCODE -ne 0) {
  Pop-Location
  throw "npm run build failed"
}
Pop-Location

if (-not (Test-Path .\ot4et_ebachilka\dist\index.html)) {
  throw "Frontend build artifact missing: .\ot4et_ebachilka\dist\index.html"
}

Write-Host "Building EXE..."
py -3 -m PyInstaller `
  --noconfirm `
  --onefile `
  --noconsole `
  --name ReportBuilder `
  --add-data "launcher.py;." `
  --add-data "desktop_backend.py;." `
  --add-data "doc_builder.py;." `
  --add-data "parser.py;." `
  --add-data "template.docx;." `
  --add-data "ot4et_ebachilka\dist;frontend_dist" `
  --collect-all webview `
  --collect-all docx `
  --collect-all lxml `
  --collect-all PIL `
  --hidden-import webview.platforms.winforms `
  --hidden-import webview.platforms.edgechromium `
  --hidden-import PIL.ImageGrab `
  launcher.py

if ($LASTEXITCODE -ne 0) {
  throw "PyInstaller build failed."
}

Write-Host "Done. EXE: .\dist\ReportBuilder.exe"
