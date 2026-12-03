@echo off
rem Run Voxt Lite with a console window (handy the first time: you see the model download and any errors).
cd /d "%~dp0"
uv run --extra cuda voxt-lite %*
