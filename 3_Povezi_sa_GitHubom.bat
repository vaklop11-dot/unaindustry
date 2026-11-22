@echo off
cd /d "%~dp0"
where git >nul 2>nul
if errorlevel 1 (
  echo GRESKA: git nije instaliran ili nije u PATH-u.
  echo Instaliraj Git for Windows pa pokreni ponovo.
  pause
  exit /b 1
)

if exist ".git" (
  echo Folder je vec povezan. Povlacim izmjene...
  git pull origin fabagent
  echo.
  pause
  exit /b 0
)

echo.
echo   Ovaj folder ce biti povezan sa granom "fabagent" na:
echo   https://github.com/vaklop11-dot/unaindustry
echo.
echo   Fajlovi sa GitHuba ce prepisati istoimene fajlove ovdje.
echo   .venv, jobs, out, production i kamera se NE diraju.
echo.
echo   Pritisni Enter za nastavak ili zatvori prozor za odustajanje.
pause >nul

git init -q
git remote add origin https://github.com/vaklop11-dot/unaindustry
git fetch --depth 1 origin fabagent
if errorlevel 1 (
  echo GRESKA: ne mogu dohvatiti granu. Provjeri internet i GitHub pristup.
  pause
  exit /b 1
)
git checkout -f -B fabagent FETCH_HEAD
git branch --set-upstream-to=origin/fabagent fabagent 2>nul
echo.
echo   Povezano. Ubuduce dvoklik na ovaj fajl povlaci izmjene.
echo.
pause
