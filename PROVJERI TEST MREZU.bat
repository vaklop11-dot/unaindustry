@echo off
title FabAgent - provjera test mreze
cd /d "%~dp0."
".venv\Scripts\python.exe" provjeri_test_mrezu.py > provjeri_test_mrezu_log.txt 2>&1
type provjeri_test_mrezu_log.txt
ping -n 600 127.0.0.1 >nul
