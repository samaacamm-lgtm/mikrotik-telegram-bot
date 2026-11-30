@echo off
cd /d "%~dp0"
python -m pip install -r requirements.txt
python -m PyInstaller --onefile --windowed --name MikroTikBot mikrotik_bot.py
echo.
echo Selesai! File exe ada di: dist\MikroTikBot.exe
pause
