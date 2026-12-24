@echo off
rem Optional source build for the planning PC: CUDA 13.5, Visual Studio 2022, sm_75.
rem Does not install tools and does not call the official installer.
setlocal
cd /d "%~dp0"
call "%~dp0PORTABLE-ENV.bat"

set "CUDA135=%ProgramFiles%\NVIDIA GPU Computing Toolkit\CUDA\v13.5"
if not exist "%CUDA135%\bin\nvcc.exe" (
  echo CUDA 13.5 was not found at %CUDA135%\bin\nvcc.exe
  echo Install the CUDA 13.5 toolkit, then run PORTABLE-BUILD.bat again.
  exit /b 1
)

set "CUDA_PATH=%CUDA135%"
set "CUDA_HOME=%CUDA135%"
set "STRATA_NVCC=%CUDA135%\bin\nvcc.exe"
set "PATH=%CUDA135%\bin;%PATH%"

set "VCVARS="
if defined STRATA_VCVARS if exist "%STRATA_VCVARS%" set "VCVARS=%STRATA_VCVARS%"
if not defined VCVARS if exist "%ProgramFiles%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%ProgramFiles%\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS if exist "%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=%ProgramFiles%\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS (
  echo Visual Studio 2022 vcvars64.bat was not found.
  echo Install the VS 2022 C++ tools, or set STRATA_VCVARS to vcvars64.bat.
  exit /b 1
)

where cmake >nul 2>nul
if errorlevel 1 (
  echo cmake is not on PATH.
  exit /b 1
)

mkdir "%STRATA_PORTABLE_ROOT%\tmp" 2>nul
set "BUILD_DIR=%CD%\build-portable-sm75"

echo CUDA_PATH=%CUDA_PATH%
echo STRATA_NVCC=%STRATA_NVCC%
echo VCVARS=%VCVARS%
echo Build folder: %BUILD_DIR%
echo Architecture: sm_75
echo Toolkit version detection is not a successful build. This script configures and compiles.

call "%VCVARS%"
if errorlevel 1 (
  echo vcvars64.bat failed.
  exit /b 1
)

cmake -S engine -B "%BUILD_DIR%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSTRATA_ENABLE_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=75 -DCMAKE_CUDA_COMPILER="%STRATA_NVCC%" -DCUDAToolkit_ROOT="%CUDA_PATH%"
if errorlevel 1 (
  echo CMake configure failed.
  exit /b 1
)

cmake --build "%BUILD_DIR%" --target strata
if errorlevel 1 (
  echo Build failed.
  exit /b 1
)

echo Built %BUILD_DIR%
exit /b 0
