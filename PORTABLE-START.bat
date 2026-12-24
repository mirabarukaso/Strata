@echo off
rem Start the copyable dist written by PORTABLE-MAKE-RUN.bat. Does not run setup.py.
setlocal
cd /d "%~dp0"
call "%~dp0PORTABLE-ENV.bat"

set "ENGINE=0"
set "FORWARD=%*"
if /i "%~1"=="--engine" (
  set "ENGINE=1"
  set "FORWARD="
)

set "DIST=%CD%\dist"
if defined STRATA_PORTABLE_DIST set "DIST=%STRATA_PORTABLE_DIST%"

if "%ENGINE%"=="1" (
  if not exist "%DIST%\START-ENGINE.bat" (
    echo No dist start script was found at %DIST%\START-ENGINE.bat
    echo Run PORTABLE-MAKE-RUN.bat with a local model path first.
    echo This script will not run setup.py or START-HERE.bat.
    exit /b 1
  )
  echo Starting %DIST%\START-ENGINE.bat
  call "%DIST%\START-ENGINE.bat"
  exit /b %errorlevel%
)

if not exist "%DIST%\START.bat" (
  echo No dist start script was found at %DIST%\START.bat
  echo Run PORTABLE-MAKE-RUN.bat with a local model path first.
  echo This script will not run setup.py or START-HERE.bat.
  exit /b 1
)

echo Starting %DIST%\START.bat
call "%DIST%\START.bat" %FORWARD%
exit /b %errorlevel%
