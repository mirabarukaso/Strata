@echo off
rem Assemble a copyable dist from the built engine and a local model. Does not download or run setup.py.
setlocal
cd /d "%~dp0"
call "%~dp0PORTABLE-ENV.bat"

if "%~1"=="" (
  echo Usage: PORTABLE-MAKE-RUN.bat ^<model-path^> [--mmproj PATH] [--chat-template PATH] [--context 32768] [--port 8080] [--name NAME]
  echo Pass a local model file. This script does not download a model.
  exit /b 1
)
if /i "%~1"=="--help" goto :usage
if /i "%~1"=="-h" goto :usage

if exist "build-portable-sm75\out\strata.exe" goto :have_engine
if exist "build-portable-sm75\strata.exe" goto :have_engine
echo build-portable-sm75\out\strata.exe is missing. Run PORTABLE-BUILD.bat first.
exit /b 1

:have_engine
if not exist "%~1" (
  echo model path not found: %~1
  echo Pass a local model file. This script does not download a model.
  exit /b 1
)

call :findpy
if not defined PY (
  echo Python 3.10 or newer was not found.
  echo Install 64-bit Python yourself, then run PORTABLE-MAKE-RUN.bat again.
  echo This script does not use winget or python.org.
  exit /b 1
)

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

"terminal\.venv\Scripts\python.exe" -c "import regex,jinja2,numpy" >nul 2>nul
if errorlevel 1 (
  echo Installing terminal\requirements.txt into terminal\.venv ...
  "terminal\.venv\Scripts\python.exe" -m pip install -r "terminal\requirements.txt"
  if errorlevel 1 (
    echo pip install failed.
    exit /b 1
  )
)

"terminal\.venv\Scripts\python.exe" "terminal\tools\portable_make_run.py" %*
exit /b %errorlevel%

:usage
echo Usage: PORTABLE-MAKE-RUN.bat ^<model-path^> [--mmproj PATH] [--chat-template PATH] [--context 32768] [--port 8080] [--name NAME]
echo After MAKE, copy the dist folder. START.bat inside dist keeps the program in that folder.
echo Pass a local model file. This script does not download a model.
exit /b 0

:findpy
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul
if not errorlevel 1 set "PY=py -3" & goto :eof
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) and sys.maxsize > 2**32 else 1)" >nul 2>nul
if not errorlevel 1 set "PY=python" & goto :eof
for %%V in (313 312 311 310) do if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PY="%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"" & goto :eof
if exist "C:\Python313\python.exe" set "PY=C:\Python313\python.exe" & goto :eof
goto :eof
