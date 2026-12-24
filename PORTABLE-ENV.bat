@echo off
rem Shared portable environment for the PORTABLE-*.bat launchers.
rem Does not install Python, does not change the user PATH, and does not call the official installer.
rem A dedicated STRATA_* variable that is already set is left alone.

if not defined STRATA_PORTABLE_CHECKOUT set "STRATA_PORTABLE_CHECKOUT=%~dp0"
cd /d "%STRATA_PORTABLE_CHECKOUT%"

if not defined STRATA_PORTABLE_ROOT (
  for %%I in ("%STRATA_PORTABLE_CHECKOUT%..") do set "STRATA_PORTABLE_PARENT=%%~fI"
  set "STRATA_PORTABLE_ROOT=%STRATA_PORTABLE_PARENT%\Strata-portable"
)

set "PYTHONUTF8=1"
set "PYTHONNOUSERSITE=1"
set "STRATA_HOME=%STRATA_PORTABLE_ROOT%"

if not defined STRATA_SETTINGS_FILE set "STRATA_SETTINGS_FILE=%STRATA_PORTABLE_ROOT%\config\settings.json"
if not defined STRATA_DATA_DIR set "STRATA_DATA_DIR=%STRATA_PORTABLE_ROOT%\data"
if not defined STRATA_COMPONENTS_DIR set "STRATA_COMPONENTS_DIR=%STRATA_PORTABLE_ROOT%\components"
if not defined STRATA_INSTALL_DIR set "STRATA_INSTALL_DIR=%STRATA_PORTABLE_ROOT%\install"
if not defined STRATA_RUNTIME_DIR set "STRATA_RUNTIME_DIR=%STRATA_PORTABLE_ROOT%\state\runtime"
if not defined STRATA_PROFILE_DIR set "STRATA_PROFILE_DIR=%STRATA_PORTABLE_ROOT%\config\profiles"
if not defined STRATA_PRESET_DIR set "STRATA_PRESET_DIR=%STRATA_PORTABLE_ROOT%\config\presets"
if not defined STRATA_LAUNCH_PRESET_DIR set "STRATA_LAUNCH_PRESET_DIR=%STRATA_PORTABLE_ROOT%\config\launch-presets"
if not defined STRATA_CONNECTION_DIR set "STRATA_CONNECTION_DIR=%STRATA_PORTABLE_ROOT%\config\connections"
if not defined STRATA_TUNE_DIR set "STRATA_TUNE_DIR=%STRATA_PORTABLE_ROOT%\state\tuning"
if not defined STRATA_TIMESKIP_DIR set "STRATA_TIMESKIP_DIR=%STRATA_PORTABLE_ROOT%\state\time-skip"
if not defined PIP_CACHE_DIR set "PIP_CACHE_DIR=%STRATA_PORTABLE_ROOT%\cache\pip"

set "TEMP=%STRATA_PORTABLE_ROOT%\tmp"
set "TMP=%STRATA_PORTABLE_ROOT%\tmp"
goto :eof
