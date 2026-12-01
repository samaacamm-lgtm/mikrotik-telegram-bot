@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
set ICON=
if exist assets\icon.ico set ICON=--icon assets\icon.ico
python -m PyInstaller --onefile --windowed --name MikroTikBot %ICON% mikrotik_bot.py
echo.
echo Selesai! File exe ada di: dist\MikroTikBot.exe
pause
