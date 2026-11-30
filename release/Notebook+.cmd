@echo off
rem Notebook+ for Windows. Double-click to start Notebook+ and open it in your browser.
rem Also: "Notebook+.cmd" start ^| stop ^| status ^| password
rem The first start installs Python and the app's packages (internet needed once).
setlocal
cd /d "%~dp0"
title Notebook+
"%~dp0bin\uv.exe" run --frozen --project "%~dp0app" --extra claude-code python "%~dp0launcher.py" %*
if errorlevel 1 pause
