@echo off
rem plantimg launcher: double-click to start the analyzer screen in the web browser.
rem Keep this file ASCII only with CRLF line endings (docs/PHASE4_PLAN.md section 11).
rem Korean messages are printed by Python (python -m plantimg.app), not by this file.
rem Do not use parenthesized blocks with path variables here. Branch with goto only.
setlocal EnableExtensions DisableDelayedExpansion
title plantimg
pushd "%~dp0"
if %ERRORLEVEL% NEQ 0 goto nofolder

set "PY="
set "PYARGS="

rem Each candidate is really run once, so the fake Store python (exit code 9009) is skipped.
rem Input comes from nul, so a candidate that asks a question cannot wait unseen.
rem 1. Virtual environment of this project
if not exist ".venv\Scripts\python.exe" goto trypy
".venv\Scripts\python.exe" -c "import sys" <nul >nul 2>&1
if %ERRORLEVEL% NEQ 0 goto trypy
set "PY=.venv\Scripts\python.exe"
goto found

:trypy
rem 2. Python launcher for Windows
py -3 -c "import sys" <nul >nul 2>&1
if %ERRORLEVEL% NEQ 0 goto trypython
set "PY=py"
set "PYARGS=-3"
goto found

:trypython
rem 3. python on PATH
python -c "import sys" <nul >nul 2>&1
if %ERRORLEVEL% NEQ 0 goto notfound
set "PY=python"
goto found

:found
rem Python checks its own version and packages and explains in Korean.
"%PY%" %PYARGS% -m plantimg.app %*
set "CODE=%ERRORLEVEL%"
popd
if "%CODE%"=="0" goto done
pause
:done
endlocal & exit /b %CODE%

:notfound
echo.
echo Python 3.11 or later was not found on this PC.
echo The help file opens in Notepad. Follow it, then run this file again.
if not exist "??_???.txt" goto nohelp
for %%F in ("??_???.txt") do start "" notepad.exe "%%~fF"
goto fail

:nohelp
echo The help file was not found in this folder.
goto fail

:nofolder
echo Could not open the folder of this file.
echo Copy the program folder to a local drive such as C: or D: and run this file again.
pause
endlocal & exit /b 1

:fail
pause
popd
endlocal & exit /b 1
