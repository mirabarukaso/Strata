@echo off
rem Optional source build for the planning PC: CUDA 13.5, Visual Studio 2022, sm_75.
rem Compiles in build folders, then copies only the runtime files into dist-ready folders.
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
set "PATH=%CUDA135%\bin;%CUDA135%\bin\x64;%PATH%"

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
set "VISION_DIR=%CD%\build-portable-vision"
set "OUT_DIR=%BUILD_DIR%\out"

echo CUDA_PATH=%CUDA_PATH%
echo STRATA_NVCC=%STRATA_NVCC%
echo VCVARS=%VCVARS%
echo Build folder: %BUILD_DIR%
echo Vision folder: %VISION_DIR%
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

if not exist "%BUILD_DIR%\strata.exe" (
  echo Build finished without %BUILD_DIR%\strata.exe
  exit /b 1
)

echo Building the picture reader for mmproj files...
cmake -S terminal\tools\vision -B "%VISION_DIR%" -G Ninja -DCMAKE_BUILD_TYPE=Release -DSTRATA_VISION_CUDA=ON -DSTRATA_PORTABLE=ON -DCMAKE_CUDA_ARCHITECTURES=75 -DCMAKE_CUDA_COMPILER="%STRATA_NVCC%" -DCUDAToolkit_ROOT="%CUDA_PATH%"
if errorlevel 1 (
  echo Vision CMake configure failed.
  exit /b 1
)

cmake --build "%VISION_DIR%" --target strata-vision
if errorlevel 1 (
  echo Vision build failed.
  exit /b 1
)

if not exist "%VISION_DIR%\bin\strata-vision.exe" (
  echo Vision build finished without %VISION_DIR%\bin\strata-vision.exe
  exit /b 1
)

if exist "%OUT_DIR%" rmdir /s /q "%OUT_DIR%"
mkdir "%OUT_DIR%"
copy /y "%BUILD_DIR%\strata.exe" "%OUT_DIR%\strata.exe" >nul
copy /y "%VISION_DIR%\bin\strata-vision.exe" "%OUT_DIR%\strata-vision.exe" >nul

if exist "%CUDA135%\bin\x64\cublas64_13.dll" copy /y "%CUDA135%\bin\x64\cublas64_13.dll" "%OUT_DIR%\" >nul
if exist "%CUDA135%\bin\x64\cublasLt64_13.dll" copy /y "%CUDA135%\bin\x64\cublasLt64_13.dll" "%OUT_DIR%\" >nul
if exist "%CUDA135%\bin\x64\cudart64_13.dll" copy /y "%CUDA135%\bin\x64\cudart64_13.dll" "%OUT_DIR%\" >nul

if not exist "%OUT_DIR%\strata.exe" (
  echo Could not stage %OUT_DIR%\strata.exe
  exit /b 1
)
if not exist "%OUT_DIR%\strata-vision.exe" (
  echo Could not stage %OUT_DIR%\strata-vision.exe
  exit /b 1
)

echo Built %OUT_DIR%\strata.exe
echo Built %OUT_DIR%\strata-vision.exe
echo The compile folders still hold objects. The clean runtime files are in %OUT_DIR%
echo Next: PORTABLE-MAKE-RUN.bat ^<local-model-path^>
exit /b 0
