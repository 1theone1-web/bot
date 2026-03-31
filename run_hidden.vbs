' ============================================================
' Binance RL Trading Bot - Silent Background Launcher v2
' Uses Python directly without cmd shell to avoid redirection issues
' ============================================================

Dim strDir, strPython, strScript, objShell, objFSO

strDir    = "C:\Users\THE ONE\.gemini\antigravity\scratch\rl_trading_bot"
strPython = strDir & "\venv\Scripts\pythonw.exe"
strScript = strDir & "\live_trader.py"

Set objShell = CreateObject("WScript.Shell")
objShell.CurrentDirectory = strDir

' Run pythonw.exe directly (no console window, no cmd needed)
' Output is handled inside live_trader.py via file logging
objShell.Run """" & strPython & """ """ & strScript & """", 0, False

Set objShell = Nothing
