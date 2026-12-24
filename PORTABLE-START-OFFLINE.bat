@echo off
rem Same HTTP start as PORTABLE-START.bat, with the optional offline switches.
rem Engine-only start does not use the network. Daily HTTP start stays able to reach a host you ask for.
setlocal
if /i "%~1"=="--engine" (
  echo PORTABLE-START-OFFLINE.bat is for the HTTP start. Use PORTABLE-START.bat --engine for the engine.
  exit /b 1
)
set "STRATA_NO_ACQUIRE=1"
set "STRATA_NO_AUTO_UPDATE=1"
set "STRATA_UPDATE_CHECK=0"
set "STRATA_FEED_MODELS=0"
call "%~dp0PORTABLE-START.bat" %*
exit /b %errorlevel%
