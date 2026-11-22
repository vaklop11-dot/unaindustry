@echo off
title FabAgent - sta asistent zna
cd /d "%~dp0."
".venv\Scripts\python.exe" provjeri_znanje.py > provjeri_znanje_log.txt 2>&1
type provjeri_znanje_log.txt
ping -n 600 127.0.0.1 >nul
