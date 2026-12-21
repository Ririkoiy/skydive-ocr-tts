@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "PATH=%USERPROFILE%\.local\bin;%PATH%"
uv run --locked python -m skydive_ocr_tts %*
set "rc=%errorlevel%"
if not "%rc%"=="0" pause
popd
exit /b %rc%
