@echo off
setlocal DisableDelayedExpansion
cd /d "%~dp0"
set "PYTHONUTF8=1"
call "%~dp0CONFIG.bat" --find-python
if not defined STRATA_PY (
  echo REBUILD needs 64-bit Python 3.10 or newer.
  exit /b 1
)
if /i "%STRATA_PY%"=="py -3" (
  py -3 -B -u "%~dp0profile-configuration\rebuild.py" %*
) else (
  "%STRATA_PY%" -B -u "%~dp0profile-configuration\rebuild.py" %*
)
set "RESULT=%errorlevel%"
if "%~1"=="" pause
exit /b %RESULT%
