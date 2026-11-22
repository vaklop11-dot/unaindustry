@echo off
title FabAgent - profil Cigar
cd /d "%~dp0."
".venv\Scripts\python.exe" profil_arhive.py "%USERPROFILE%\Desktop\NAPRAVITI\102836_Cigar.zip"
echo.
pause
