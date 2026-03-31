@echo off
title Stop Binance RL Trading Bot
echo ============================================
echo   Binance RL Trading Bot - Stopping...
echo ============================================
echo.
echo [INFO] Searching for running bot process...
echo.

tasklist /FI "IMAGENAME eq python.exe" /FO LIST | findstr /i "live_trader"
if %ERRORLEVEL% == 0 (
    echo [FOUND] Bot is running. Terminating...
    taskkill /F /IM python.exe /T
    echo [OK] Bot stopped successfully!
) else (
    echo [INFO] Checking for python processes...
    tasklist /FI "IMAGENAME eq python.exe"
    echo.
    echo [WARN] Could not auto-detect the bot process.
    echo [INFO] If bot is still running, end "python.exe" manually from Task Manager.
)

echo.
pause
