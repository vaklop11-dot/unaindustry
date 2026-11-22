@echo off
title FabAgent - provjera panela Provjera prije Starta
cd /d "%~dp0."
".venv\Scripts\python.exe" provjeri_panel.py > provjeri_panel_log.txt 2>&1
type provjeri_panel_log.txt
ping -n 600 127.0.0.1 >nul
