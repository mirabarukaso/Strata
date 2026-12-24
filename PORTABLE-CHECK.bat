@echo off
rem Read-only check for the portable source branch. Prints the root and tool status. Changes nothing.
setlocal
cd /d "%~dp0"
call "%~dp0PORTABLE-ENV.bat"

echo Portable root: %STRATA_PORTABLE_ROOT%
echo Checkout:      %CD%
echo.

set "PY="
call :findpy
if defined PY (
  echo Python: found
  %PY% -c "import sys; print(' ', sys.executable); print(' ', sys.version.split()[0])"
) else (
  echo Python: missing. Install 64-bit Python 3.10 or newer yourself. This script will not install it.
)

echo.
if exist "%STRATA_PORTABLE_ROOT%\" (
  echo Portable root folder: exists
) else (
  echo Portable root folder: not created yet. PORTABLE-MAKE-RUN.bat creates it.
)

echo.
if exist "build-portable-sm75\out\strata.exe" (
  echo Engine: build-portable-sm75\out\strata.exe
) else if exist "build-portable-sm75\strata.exe" (
  echo Engine: build-portable-sm75\strata.exe
) else (
  echo Engine: missing. Run PORTABLE-BUILD.bat.
)
if exist "build-portable-sm75\out\strata-vision.exe" (
  echo Vision: build-portable-sm75\out\strata-vision.exe
) else (
  echo Vision: missing. PORTABLE-BUILD.bat also builds strata-vision.exe for mmproj.
)
if exist "dist\START.bat" (
  echo Dist:   dist\START.bat
) else (
  echo Dist:   missing. PORTABLE-MAKE-RUN.bat writes the copyable dist folder.
)

echo.
echo Disk free space for the portable root drive:
powershell -NoProfile -Command "$r=$env:STRATA_PORTABLE_ROOT; if ($r -and $r.Length -ge 2 -and $r[1] -eq ':') { $d=Get-PSDrive -Name $r.Substring(0,1) -ErrorAction SilentlyContinue; if ($d) { '{0:N1} GB free on {1}:' -f ($d.Free/1GB), $d.Name } else { 'drive not found' } } else { 'root is not a drive letter path' }"

echo.
echo Optional build tools:
where cmake >nul 2>nul && echo   cmake: found || echo   cmake: not on PATH
where ninja >nul 2>nul && echo   ninja: found || echo   ninja: not on PATH

set "VCVARS="
if defined STRATA_VCVARS if exist "%STRATA_VCVARS%" set "VCVARS=%STRATA_VCVARS%"
if not defined VCVARS if exist "%ProgramFiles%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%ProgramFiles%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS if exist "%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
if defined VCVARS (echo   VS 2022 vcvars64.bat: %VCVARS%) else (echo   VS 2022 vcvars64.bat: not found)

set "CUDA135=%ProgramFiles%\NVIDIA GPU Computing Toolkit\CUDA\v13.5"
if exist "%CUDA135%\bin\nvcc.exe" (
  echo   CUDA 13.5 nvcc: %CUDA135%\bin\nvcc.exe
) else (
  echo   CUDA 13.5 nvcc: not found at %CUDA135%\bin\nvcc.exe
)
if defined CUDA_PATH (
  echo   CUDA_PATH: %CUDA_PATH%
  echo %CUDA_PATH% | find /i "v13.5" >nul
  if errorlevel 1 echo   CUDA_PATH does not point at v13.5. PORTABLE-BUILD.bat pins CUDA 13.5.
) else (
  echo   CUDA_PATH: unset
)

echo.
echo This check did not create folders, install Python, or change PATH.
if not defined PY exit /b 1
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
