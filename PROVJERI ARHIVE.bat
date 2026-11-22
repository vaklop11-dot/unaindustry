@echo off
title FabAgent - provjera arhiva
cd /d "%~dp0."

if not exist ".venv\Scripts\python.exe" (
  echo GRESKA: .venv ne postoji u %CD%
  ping -n 300 127.0.0.1 >nul
  exit /b 1
)

set "FOLDER=%~1"
if "%FOLDER%"=="" set "FOLDER=%USERPROFILE%\Desktop"

echo.
echo   Provjeravam arhive u:  %FOLDER%
echo   Nista se ne raspakuje i nista se ne mijenja.
echo   Izvjestaj:  %CD%\izvjestaj_arhiva.md
echo   Ispis ide i u provjera_arhiva_log.txt
echo.

".venv\Scripts\python.exe" -u provjeri_arhive.py "%FOLDER%" --nastavi --izvjestaj "izvjestaj_arhiva.md"
echo.
echo   Gotovo. Otvori izvjestaj_arhiva.md. Prozor ostaje otvoren 10 minuta.
ping -n 600 127.0.0.1 >nul
