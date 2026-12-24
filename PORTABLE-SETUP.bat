@echo off
rem Create terminal\.venv if needed and run this checkout's setup.py with the portable data folder.
rem Does not install Python and does not call the official installer.
setlocal
cd /d "%~dp0"
call "%~dp0PORTABLE-ENV.bat"

if not exist "terminal\setup.py" (
  echo terminal\setup.py is missing. Run this file from the Strata source folder.
  exit /b 1
)

call :findpy
if not defined PY (
  echo Python 3.10 or newer was not found.
  echo Install 64-bit Python yourself, then run PORTABLE-SETUP.bat again.
  echo This script does not use winget or python.org.
  exit /b 1
)

mkdir "%STRATA_PORTABLE_ROOT%\data" 2>nul
mkdir "%STRATA_PORTABLE_ROOT%\config" 2>nul
mkdir "%STRATA_PORTABLE_ROOT%\components" 2>nul
mkdir "%STRATA_PORTABLE_ROOT%\install" 2>nul
mkdir "%STRATA_PORTABLE_ROOT%\state" 2>nul
mkdir "%STRATA_PORTABLE_ROOT%\cache\pip" 2>nul
mkdir "%STRATA_PORTABLE_ROOT%\tmp" 2>nul

if not exist "terminal\.venv\Scripts\python.exe" (
  echo Creating terminal\.venv ...
  %PY% -m venv "terminal\.venv"
)
if not exist "terminal\.venv\Scripts\python.exe" (
  echo Could not create terminal\.venv
  exit /b 1
)

echo Portable root: %STRATA_PORTABLE_ROOT%
echo Data folder:   %STRATA_DATA_DIR%
"terminal\.venv\Scripts\python.exe" "terminal\setup.py" --data-dir "%STRATA_DATA_DIR%" %*
exit /b %errorlevel%

:findpy
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul
if not errorlevel 1 set "PY=py -3" & goto :eof
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python" & goto :eof
for %%V in (313 312 311 310) do if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"" & goto :eof
if exist "C:\Python313\python.exe" set "PY=C:\Python313\python.exe" & goto :eof
goto :eof
