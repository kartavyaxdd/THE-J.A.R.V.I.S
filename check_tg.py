import os
import requests
from dotenv import load_dotenv

load_dotenv()

token = os.getenv("TELEGRAM_BOT_TOKEN")
url = f"https://api.telegram.org/bot{token}/getUpdates"
try:
    r = requests.get(url, params={"limit": 5})
    print(r.json())
except Exception as e:
    print(e)
