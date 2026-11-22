@echo off
title FabAgent - provjera lanca Razgovor - Laser
cd /d "%~dp0."
".venv\Scripts\python.exe" provjeri_lanac.py > provjeri_lanac_log.txt 2>&1
type provjeri_lanac_log.txt
echo.
echo Prozor ostaje otvoren 10 minuta. Ispis je i u provjeri_lanac_log.txt
ping -n 600 127.0.0.1 >nul
