@echo off
chcp 65001 >nul 2>&1
cd /d "%~dp0"

echo ============================================
echo   Polymarket Weather Bot v5.0 (Paper Trading)
echo ============================================
echo.
echo This is a SIMULATION mode - no real money!
echo.
echo Make sure dependencies are installed:
echo   pip install -r requirements.txt
echo.
pause
echo.
echo Starting bot... Press Ctrl+C to stop
echo.

python weather_bot_final.py

pause