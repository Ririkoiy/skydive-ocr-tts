@echo off
setlocal EnableExtensions DisableDelayedExpansion
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PYTHONHOME="
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where.exe /q uv.exe
if errorlevel 1 goto python
if "%SKYDIVE_WINDOWED%"=="1" (
    uv.exe sync --locked --inexact
    if errorlevel 1 goto failed
    start "" ".venv\Scripts\pythonw.exe" "desktop.py"
    goto done
)
uv.exe run --locked python -m skydive_ocr_tts %*
goto done

:python
set "exe=.venv-pip\Scripts\python.exe"
set "stamp=.venv-pip\installed-requirements.txt"
set "probe=import sys,sysconfig; sys.exit(0 if sys.implementation.name=='cpython' and sys.version_info[:2]==(3,12) and sysconfig.get_platform()=='win-amd64' else 1)"
if not exist "requirements.txt" goto missing
if not exist "%exe%" goto create
"%exe%" -I -c "%probe%" >nul 2>&1
if errorlevel 1 goto invalid
if not exist "%stamp%" goto install
fc.exe /b requirements.txt "%stamp%" >nul 2>&1
if not errorlevel 1 goto run
del /q "%stamp%" || goto failed
goto install

:create
echo Looking for Python 3.12 x64...
for %%P in ("py -3.12" "python" "python3") do (
    %%~P -I -c "%probe%" >nul 2>&1
    if not errorlevel 1 (
        echo Creating .venv-pip...
        %%~P -I -m venv .venv-pip
        if errorlevel 1 goto failed
        goto install
    )
)
echo Install Python 3.12 x64 from python.org with the Python launcher or add it to PATH, then restart. 1>&2
goto failed

:install
echo Installing dependencies from requirements.txt...
"%exe%" -I -m pip --version >nul 2>&1
if errorlevel 1 (
    "%exe%" -I -m ensurepip --upgrade
    if errorlevel 1 goto failed
)
"%exe%" -I -m pip install --disable-pip-version-check -r requirements.txt
if errorlevel 1 goto failed
copy /y requirements.txt "%stamp%" >nul
if errorlevel 1 goto failed

:run
if "%SKYDIVE_WINDOWED%"=="1" (
    start "" ".venv-pip\Scripts\pythonw.exe" "desktop.py"
    goto done
)
"%exe%" -m skydive_ocr_tts %*
goto done

:missing
echo Missing requirements.txt. Restore the file and restart. 1>&2
goto failed

:invalid
echo Invalid .venv-pip. Rename that folder and restart with Python 3.12 x64 installed. 1>&2
:failed
set "rc=1"
goto finish

:done
set "rc=%errorlevel%"
:finish
if not "%rc%"=="0" pause
popd
exit /b %rc%
