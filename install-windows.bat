@echo off
rem Installation de taggpx sous Windows (environnement Python local dans .venv)
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
  echo Python est introuvable. Installez-le avec :  winget install -e --id Python.Python.3.13
  pause
  exit /b 1
)

if not exist .venv (
  echo Creation de l'environnement Python...
  py -3 -m venv .venv || (pause & exit /b 1)
)
echo Installation des dependances...
.venv\Scripts\python -m pip install --upgrade pip >nul
.venv\Scripts\python -m pip install -e . || (pause & exit /b 1)

where exiftool >nul 2>nul
if errorlevel 1 if not exist "%ProgramFiles%\ExifTool\ExifTool.exe" (
  echo.
  echo ATTENTION : ExifTool n'est pas installe. Installez-le avec :
  echo     winget install -e --id OliverBetz.ExifTool
)
echo.
echo Installation terminee. Lancez taggpx avec taggpx.bat  /  Done. Start taggpx with taggpx.bat
pause
