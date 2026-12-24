@echo off
rem Same start as PORTABLE-START.bat, with the optional offline switches.
rem Daily PORTABLE-START.bat still allows a download you ask for.
setlocal
set "STRATA_NO_ACQUIRE=1"
set "STRATA_NO_AUTO_UPDATE=1"
set "STRATA_UPDATE_CHECK=0"
set "STRATA_FEED_MODELS=0"
call "%~dp0PORTABLE-START.bat" %*
exit /b %errorlevel%
