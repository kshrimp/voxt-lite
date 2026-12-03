@echo off
rem Run Voxt Lite in the background, with only the tray icon. Put a shortcut to this in shell:startup to start it at login.
cd /d "%~dp0"
uv sync --extra cuda --quiet
start "" ".venv\Scripts\pythonw.exe" -m voxt_lite
