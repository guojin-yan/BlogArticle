@echo off
setlocal
cd /d "%~dp0"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Validation.ps1" %*
set "ROCM_KIT_EXIT=%ERRORLEVEL%"
echo.
echo Finished. Return the ZIP file shown above from the results folder.
pause
exit /b %ROCM_KIT_EXIT%
