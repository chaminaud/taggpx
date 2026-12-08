@echo off
rem Lance taggpx et ouvre le navigateur (Ctrl+C dans cette fenetre pour arreter)
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Lancez d'abord install-windows.bat
  pause
  exit /b 1
)
.venv\Scripts\python -m taggpx %*
