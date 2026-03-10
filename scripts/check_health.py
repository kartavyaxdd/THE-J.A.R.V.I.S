import requests

try:
    r = requests.get("http://localhost:8000/health/deep")
    print(r.json().get("threading", {}).get("background_daemons", {}))
except Exception as e:
    print("Health check failed:", e)
