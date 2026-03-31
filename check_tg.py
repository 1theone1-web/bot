import requests
token = "6625053078:AAG7zrPiuVY-qWxaEnm5VIsQ2Ec7yr3Z7MA"
try:
    resp = requests.get(f"https://api.telegram.org/bot{token}/getUpdates").json()
    print("Telegram Response:", resp)
except Exception as e:
    print("Error:", e)
