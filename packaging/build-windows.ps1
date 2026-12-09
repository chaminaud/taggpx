# Builds dist\taggpx-<version>-windows-x64.exe: a single portable executable
# (Python, Qt and ExifTool included; nothing to install).
#
# Run on Windows 10/11 from the project folder, in PowerShell:
#   powershell -ExecutionPolicy Bypass -File packaging\build-windows.ps1
# Requires Python 3.10+ (winget install -e --id Python.Python.3.12).
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Build = Join-Path $Root "packaging\build"
New-Item -ItemType Directory -Force -Path $Build, (Join-Path $Root "dist") | Out-Null

$Python = if ($env:PYTHON) { $env:PYTHON } elseif (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
$Venv = Join-Path $Build "venv-windows"
if (-not (Test-Path "$Venv\Scripts\python.exe")) {
    if ($Python -eq "py") { & py -3 -m venv $Venv } else { & $Python -m venv $Venv }
}
$Py = "$Venv\Scripts\python.exe"
& $Py -m pip install -q --upgrade pip
& $Py -m pip install -q ".[build]"
if ($LASTEXITCODE) { throw "pip install failed" }

# ExifTool for Windows (exiftool.exe + exiftool_files), bundled in the executable
$Et = Join-Path $Build "exiftool-windows"
if (-not (Test-Path "$Et\exiftool.exe")) {
    $Ver = (Invoke-WebRequest -UseBasicParsing https://exiftool.org/ver.txt).Content.Trim()
    $Zip = Join-Path $Build "exiftool-win.zip"
    Invoke-WebRequest -UseBasicParsing -UserAgent "Wget" -OutFile $Zip `
        "https://sourceforge.net/projects/exiftool/files/exiftool-${Ver}_64.zip/download"
    $Tmp = Join-Path $Build "exiftool-win-tmp"
    if (Test-Path $Tmp) { Remove-Item -Recurse -Force $Tmp }
    Expand-Archive $Zip $Tmp
    $Src = Get-ChildItem $Tmp -Directory | Select-Object -First 1
    if (Test-Path $Et) { Remove-Item -Recurse -Force $Et }
    New-Item -ItemType Directory -Path $Et | Out-Null
    Copy-Item (Join-Path $Src.FullName "exiftool(-k).exe") (Join-Path $Et "exiftool.exe")
    Copy-Item -Recurse (Join-Path $Src.FullName "exiftool_files") (Join-Path $Et "exiftool_files")
    Remove-Item -Recurse -Force $Tmp, $Zip
}

$env:TAGGPX_ONEFILE = "1"
& "$Venv\Scripts\pyinstaller.exe" --noconfirm --log-level WARN --distpath "$Build\pyi-dist" `
    --workpath "$Build\pyi-work" packaging\taggpx.spec
if ($LASTEXITCODE) { throw "PyInstaller failed" }

$Version = (Select-String -Path taggpx\__init__.py -Pattern '__version__ = "(.*)"').Matches[0].Groups[1].Value
$Out = Join-Path $Root "dist\taggpx-$Version-windows-x64.exe"
Move-Item -Force "$Build\pyi-dist\taggpx.exe" $Out
Write-Host ">> $Out"
