@echo off
rem HarvestHound by LemDev - one-button launcher for Windows.
rem Double-click this file. It runs the read-only check and opens the report.
cd /d "%~dp0"
if not exist HarvestHound-Reports mkdir HarvestHound-Reports
where py >nul 2>nul
if %errorlevel%==0 (set PY=py) else (set PY=python)
%PY% harvesthound.py --out HarvestHound-Reports
if errorlevel 1 (
  echo.
  echo HarvestHound did not finish - no report was opened, so you never see a stale one.
  echo Keep this window open and tell LemDev what it says above.
  pause
  exit /b 1
)
for /f "delims=" %%F in ('dir /b /o-d HarvestHound-Reports\*.html 2^>nul') do (
  start "" "HarvestHound-Reports\%%F"
  echo.
  echo Your report opened in the browser: HarvestHound-Reports\%%F
  goto done
)
:done
echo.
pause
