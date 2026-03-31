import requests
from config import Config

def send_telegram_message(message):
    token = Config.TELEGRAM_BOT_TOKEN
    chat_id = Config.TELEGRAM_CHAT_ID
    
    if not token:
        return
    
    # If chat_id is missing, try to fetch it automatically from recent messages
    if not chat_id:
        try:
            url = f"https://api.telegram.org/bot{token}/getUpdates"
            resp = requests.get(url, timeout=5).json()
            if resp.get("ok") and len(resp["result"]) > 0:
                chat_id = str(resp["result"][-1]["message"]["chat"]["id"])
                print(f"✅ Auto-detected Telegram Chat ID: {chat_id}")
                
                # Auto-save it to the .env file for future runs
                try:
                    with open(".env", "a") as f:
                        f.write(f"{chat_id}\n") # Just replacing the empty right side of TELEGRAM_CHAT_ID=
                except:
                    pass
                # Better implementation to find and replace in .env
                try:
                    with open(".env", "r") as file:
                        env_content = file.read()
                    
                    if "TELEGRAM_CHAT_ID=" in env_content:
                        env_content = env_content.replace("TELEGRAM_CHAT_ID=", f"TELEGRAM_CHAT_ID={chat_id}")
                    else:
                        env_content += f"\nTELEGRAM_CHAT_ID={chat_id}\n"
                        
                    with open(".env", "w") as file:
                        file.write(env_content)
                except Exception as ex:
                    print("Could not auto-save chat_id to .env", ex)
                    
            else:
                print("⚠️ Telegram Warning: Please send ANY message to your Bot to link it.")
                return
        except Exception as e:
            print(f"Error fetching Chat ID: {e}")
            return
            
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": message,
        "parse_mode": "Markdown"
    }
    
    try:
        requests.post(url, json=payload, timeout=5)
    except Exception as e:
        print(f"Telegram notification failed: {e}")
