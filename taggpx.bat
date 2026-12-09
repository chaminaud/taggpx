@echo off
rem Starts taggpx from the sources (installed by install-windows.bat).
rem Lance taggpx depuis les sources (installees par install-windows.bat).
cd /d "%~dp0"
if not exist .venv\Scripts\pythonw.exe (
  echo Run install-windows.bat first / Lancez d'abord install-windows.bat
  pause
  exit /b 1
)
start "" .venv\Scripts\pythonw.exe -m taggpx %*
