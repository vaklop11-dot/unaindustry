@echo off
title FabAgent - profil arhive
cd /d "%~dp0."
".venv\Scripts\python.exe" profil_arhive.py %1
echo.
pause
