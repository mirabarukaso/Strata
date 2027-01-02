@echo off
rem Open the portable profile app. Compile scripts and start scripts are generated from that window.
setlocal
cd /d "%~dp0"
set "PYTHONUTF8=1"

call :findpy
if /i "%~1"=="--find-python" (
  endlocal & set "STRATA_PY=%PY%"
  exit /b 0
)
if not defined PY (
  > "%~dp0profile-configuration\config.log" echo CONFIG.bat: Python 3.10 or newer was not found.
  echo Python 3.10 or newer was not found.
  echo Install 64-bit Python yourself, then run CONFIG.bat again.
  exit /b 1
)

if /i "%PY%"=="py -3" (
  py -3 "%~dp0profile-configuration\app.py"
) else if /i "%PY%"=="python" (
  python "%~dp0profile-configuration\app.py"
) else (
  "%PY%" "%~dp0profile-configuration\app.py"
)
exit /b %errorlevel%

:findpy
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul
if not errorlevel 1 (set "PY=py -3" & goto :eof)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul
if not errorlevel 1 (set "PY=python" & goto :eof)
for %%V in (313 312 311 310) do if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" (set "PY=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" & goto :eof)
if exist "C:\Python313\python.exe" set "PY=C:\Python313\python.exe" & goto :eof
goto :eof
