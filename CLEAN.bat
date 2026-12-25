@echo off
rem Delete leftover portable build products inside the repo. Does not reset git, delete models, or delete the saved output directory.
setlocal
cd /d "%~dp0"

echo This removes leftover build folders and dist inside the repo, generated BUILD-*.bat files, and profile-configuration\out.
echo The saved output directory is not deleted. Model files stay where they are. Git history is not changed.

for /d %%D in (build-*) do (
  if exist "%%D\" (
    echo Removing %%D
    rmdir /s /q "%%D"
  )
)
if exist "dist\" (
  echo Removing leftover dist
  rmdir /s /q "dist"
)
if exist "profile-configuration\out\" (
  echo Removing profile-configuration\out
  rmdir /s /q "profile-configuration\out"
)
del /q "BUILD-*.bat" 2>nul

echo Clean finished.
exit /b 0
