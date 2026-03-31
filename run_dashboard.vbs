' تشغيل سيرفر لوحة التحكم في الخلفية وفتح المتصفح تلقائياً
Dim strDir, strCmd, objShell
strDir = "C:\Users\THE ONE\.gemini\antigravity\scratch\rl_trading_bot"
strCmd = """" & strDir & "\venv\Scripts\pythonw.exe"" """ & strDir & "\dashboard_server.py"""
Set objShell = CreateObject("WScript.Shell")
objShell.CurrentDirectory = strDir
objShell.Run strCmd, 0, False
Set objShell = Nothing
