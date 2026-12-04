@echo off
REM Morsalin Animation Studio - Windows installer
cd /d "%~dp0"
echo === Morsalin Animation Studio setup ===
set "PY="
where py >nul 2>nul && (py -3.12 -c "1" >nul 2>nul && set "PY=py -3.12")
if "%PY%"=="" where py >nul 2>nul && (py -3.11 -c "1" >nul 2>nul && set "PY=py -3.11")
if "%PY%"=="" where py >nul 2>nul && (py -3 -c "1" >nul 2>nul && set "PY=py -3")
if "%PY%"=="" where python >nul 2>nul && set "PY=python"
if "%PY%"=="" (
  echo Python not found. Install Python 3.11 or 3.12 from python.org ^(tick "Add python.exe to PATH"^), then run this again.
  pause
  exit /b 1
)
echo Using %PY%
if not exist .venv (
  %PY% -m venv .venv || (echo Could not create the virtual environment & pause & exit /b 1)
)
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt || (echo Package install failed - check your internet connection. & pause & exit /b 1)
echo.
set /p OPT="Install Whisper (word timing + transcribe your own voice recording, about 200 MB)? [y/N] "
if /i "%OPT%"=="y" python -m pip install -r requirements-optional.txt
set /p KOK="Download the offline English voice Kokoro (about 340 MB)? [Y/n] "
if /i not "%KOK%"=="n" python -m studio.download_kokoro
echo.
python -m studio.doctor
echo.
echo Setup finished. If Blender is missing, install Blender 4.2 LTS from blender.org.
echo Start the app with launch.bat
pause
