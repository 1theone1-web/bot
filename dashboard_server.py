"""
dashboard_server.py — خادم لوحة تحكم البوت

يقدم:
  GET /              → dashboard.html
  GET /api/status    → هل البوت يعمل؟
  GET /api/log       → محتوى bot_log.txt
  GET /api/state     → bot_state.json (حالة البوت الحية)
  GET /api/metrics   → training_metrics.json (نتائج التدريب)
  GET /api/start     → تشغيل البوت في الخلفية
  GET /api/stop      → إيقاف البوت
"""

import os
import sys
import json
import subprocess
import threading
import webbrowser
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse

BASE_DIR     = os.path.dirname(os.path.abspath(__file__))
LOG_FILE     = os.path.join(BASE_DIR, "bot_log.txt")
STATE_FILE   = os.path.join(BASE_DIR, "bot_state.json")
METRICS_FILE = os.path.join(BASE_DIR, "training_metrics.json")
VBS_FILE     = os.path.join(BASE_DIR, "run_hidden.vbs")
PORT         = 5678


class BotHandler(BaseHTTPRequestHandler):

    def log_message(self, fmt, *args):
        """إخفاء سجلات الخادم من الطرفية"""
        pass

    # ── Helpers ──────────────────────────────────────────────────────────
    def send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, path, ctype="text/html; charset=utf-8"):
        try:
            with open(path, "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", len(body))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        except FileNotFoundError:
            self.send_response(404)
            self.end_headers()

    def send_json_file(self, path):
        """قراءة ملف JSON وإرساله كـ response"""
        try:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.send_json({"ok": True, **data})
            else:
                self.send_json({"ok": False, "error": "File not found"}, 404)
        except Exception as e:
            self.send_json({"ok": False, "error": str(e)}, 500)

    # ── Bot Detection ─────────────────────────────────────────────────────
    def _is_bot_running(self) -> bool:
        result = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq pythonw.exe", "/FO", "CSV"],
            capture_output=True, text=True, creationflags=0x08000000
        )
        return "pythonw.exe" in result.stdout

    # ── Router ────────────────────────────────────────────────────────────
    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.end_headers()

    def do_GET(self):
        path = urlparse(self.path).path

        # ── Serve dashboard HTML ──
        if path in ("/", "/dashboard.html", "/index.html"):
            self.send_file(os.path.join(BASE_DIR, "dashboard.html"))

        # ── Bot status ──
        elif path == "/api/status":
            self.send_json({"ok": True, "running": self._is_bot_running()})

        # ── Log file ──
        elif path == "/api/log":
            try:
                content = open(LOG_FILE, "r", encoding="utf-8", errors="replace").read() \
                          if os.path.exists(LOG_FILE) else ""
                self.send_json({"ok": True, "content": content})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)})

        # ── Live bot state (from bot_state.json) ──
        elif path == "/api/state":
            self.send_json_file(STATE_FILE)

        # ── Training metrics (from training_metrics.json) ──
        elif path == "/api/metrics":
            self.send_json_file(METRICS_FILE)

        # ── Start bot ──
        elif path == "/api/start":
            try:
                if not self._is_bot_running():
                    subprocess.Popen(
                        ["wscript.exe", "//nologo", VBS_FILE],
                        cwd=BASE_DIR,
                        creationflags=subprocess.CREATE_NO_WINDOW
                    )
                    self.send_json({"ok": True, "msg": "Bot started"})
                else:
                    self.send_json({"ok": True, "msg": "Already running"})
            except Exception as e:
                self.send_json({"ok": False, "error": str(e)})

        # ── Stop bot ──
        elif path == "/api/stop":
            self.send_json({"ok": True, "msg": "Bot stop signal sent"})

            def do_kill():
                time.sleep(0.4)
                subprocess.run(
                    ["taskkill", "/F", "/IM", "pythonw.exe", "/T"],
                    capture_output=True, creationflags=0x08000000
                )

            threading.Thread(target=do_kill, daemon=True).start()

        else:
            self.send_response(404)
            self.end_headers()


# ──────────────────────────────────────────────────────────────────────────
def open_browser():
    time.sleep(1.2)
    webbrowser.open(f"http://localhost:{PORT}")


if __name__ == "__main__":
    server = HTTPServer(("localhost", PORT), BotHandler)
    print(f"[Dashboard] Running at http://localhost:{PORT}")
    print(f"[Dashboard] Press Ctrl+C to stop.")

    threading.Thread(target=open_browser, daemon=True).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[Dashboard] Stopped.")
