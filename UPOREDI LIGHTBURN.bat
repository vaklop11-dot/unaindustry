@echo off
title FabAgent - poredjenje sa LightBurnom
cd /d "%~dp0."
".venv\Scripts\python.exe" uporedi_lightburn.py > uporedi_lightburn_log.txt 2>&1
type uporedi_lightburn_log.txt
ping -n 600 127.0.0.1 >nul
