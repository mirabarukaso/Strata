@echo off
rem Start a model that PORTABLE-SETUP.bat already prepared. Does not run setup or the official installer.
setlocal
cd /d "%~dp0"
call "%~dp0PORTABLE-ENV.bat"

if not exist "terminal\.venv\Scripts\python.exe" (
  echo terminal\.venv is missing. Run PORTABLE-SETUP.bat first.
  echo This script will not run START-HERE.bat or install Python.
  exit /b 1
)

set "RUN="
for %%F in ("terminal\run-*.bat") do if exist "%%~fF" if not defined RUN set "RUN=%%~fF"
if not defined RUN if exist "%STRATA_INSTALL_DIR%\." (
  for %%F in ("%STRATA_INSTALL_DIR%\run-*.bat") do if exist "%%~fF" if not defined RUN set "RUN=%%~fF"
)

if defined RUN (
  echo Starting %RUN%
  call "%RUN%" %*
  exit /b %errorlevel%
)

set "CFG="
for %%F in ("terminal\strata-*.json") do if exist "%%~fF" if not defined CFG set "CFG=%%~fF"
if not defined CFG if exist "%STRATA_INSTALL_DIR%\." (
  for %%F in ("%STRATA_INSTALL_DIR%\strata-*.json") do if exist "%%~fF" if not defined CFG set "CFG=%%~fF"
)

if not defined CFG (
  echo No prepared model was found.
  echo Run PORTABLE-SETUP.bat and finish setup first. This script will not start the official installer.
  exit /b 1
)

echo Starting serve with %CFG%
"terminal\.venv\Scripts\python.exe" "terminal\serve\server.py" --engine strata --config "%CFG%" %*
exit /b %errorlevel%
