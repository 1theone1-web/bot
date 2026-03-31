import requests
token = "6625053078:AAG7zrPiuVY-qWxaEnm5VIsQ2Ec7yr3Z7MA"
chat_id = "1178167333"

url = f"https://api.telegram.org/bot{token}/sendMessage"
payload = {
    "chat_id": chat_id,
    "text": "🟢 *TEST MESSAGE*",
    "parse_mode": "Markdown"
}
try:
    resp = requests.post(url, json=payload, timeout=5)
    print("Send Response:", resp.text)
except Exception as e:
    print("Send Error:", e)
