@echo off
REM Renders the 30-second demo story without the window (1080x1920, 30 fps).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m studio.cli demo
echo Video: projects\demo\output\tara_and_the_rolling_mangoes_1080x1920.mp4
pause
