@echo off
title Binance RL Trading Bot Launcher
echo ============================================
echo   Binance RL Trading Bot - Starting...
echo ============================================
echo.
echo [INFO] Launching bot in background...
echo [INFO] Bot will continue running after this window closes.
echo.
wscript.exe //nologo "%~dp0run_hidden.vbs"
echo.
echo [OK] Bot launched successfully in background!
echo [OK] Check Task Manager to verify it's running.
echo [OK] Telegram will notify you of all trades.
echo.
timeout /t 5
