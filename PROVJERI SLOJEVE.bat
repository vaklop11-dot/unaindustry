@echo off
title FabAgent - provjera slojeva
cd /d "%~dp0."
".venv\Scripts\python.exe" provjeri_slojeve.py %1 > provjeri_slojeve_log.txt 2>&1
type provjeri_slojeve_log.txt
echo.
echo Prozor ostaje otvoren 5 minuta. Ispis je i u provjeri_slojeve_log.txt
ping -n 300 127.0.0.1 >nul
