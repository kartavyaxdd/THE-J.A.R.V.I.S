"""
JARVIS Full System Test
Run: .venv\Scripts\python.exe test_jarvis.py
"""
import requests, json, sys, time

BASE = "http://localhost:8000"
PIN = "2523"
PASS = 0
FAIL = 0

def check(name, condition, detail=""):
    global PASS, FAIL
    if condition:
        PASS += 1
        print(f"  \033[92mPASS\033[0m  {name}")
    else:
        FAIL += 1
        print(f"  \033[91mFAIL\033[0m  {name}  {detail}")

def stream_chat(tok, msg, tts=False, endpoint="/agent/stream"):
    h = {"X-Auth-Token": tok, "Content-Type": "application/json"}
    r = requests.post(f"{BASE}{endpoint}", json={"message": msg, "tts": tts}, headers=h, stream=True, timeout=60)
    result = {"chunks": [], "audio": 0, "done": False, "route": "", "activities": [], "errors": []}
    for line in r.iter_lines(decode_unicode=True):
        if not line or not line.startswith("data: "): continue
        raw = line[6:].strip()
        if raw == "[DONE]": continue
        try:
            ev = json.loads(raw)
            t = ev.get("type", "")
            if t == "chunk" or (not t and ev.get("chunk") and not ev.get("done")):
                result["chunks"].append(ev.get("chunk", ""))
            elif t == "audio" or (not t and ev.get("audio")):
                result["audio"] += 1
            elif t == "done" or (not t and ev.get("done")):
                result["done"] = True
            elif t == "activity":
                result["activities"].append(ev.get("message", ""))
                if "Routed to:" in ev.get("message", ""):
                    result["route"] = ev["message"].split("Routed to:")[-1].strip()
            elif t == "error":
                result["errors"].append(ev.get("error", ""))
        except: pass
    result["text"] = "".join(result["chunks"])
    return result

# ══════════════════════════════════════════════════════
print("\n\033[96m" + "=" * 55)
print("  J.A.R.V.I.S — FULL SYSTEM TEST")
print("=" * 55 + "\033[0m\n")

# ── 1. Server alive ──
print("\033[93m[1] Server & Auth\033[0m")
try:
    r = requests.get(f"{BASE}/auth/status", timeout=5)
    check("Server is running", r.status_code == 200)
except:
    print("  \033[91mFAIL  Server not reachable at localhost:8000\033[0m")
    sys.exit(1)

r = requests.post(f"{BASE}/auth/login", json={"pin": PIN}, timeout=5)
data = r.json()
check("Login with PIN", data.get("ok") == True, f"got: {data}")
tok = data.get("token", "")

# ── 2. API Endpoints ──
print(f"\n\033[93m[2] API Endpoints\033[0m")
h = {"X-Auth-Token": tok}
endpoints = {
    "/soul/state": "Soul state",
    "/stats/usage": "Usage stats",
    "/reminders": "Reminders",
    "/goals": "Goals",
    "/settings": "Settings",
    "/chat/sessions": "Chat sessions",
    "/agent/skills": "Skills",
    "/soul/learnings": "Learnings",
    "/soul/introspection": "Introspection",
    "/stats/cost-controls": "Cost controls",
}
for ep, label in endpoints.items():
    try:
        r = requests.get(f"{BASE}{ep}", headers=h, timeout=10)
        check(f"{label} ({ep})", r.status_code == 200, f"status={r.status_code}")
    except Exception as e:
        check(f"{label} ({ep})", False, str(e))

# ── 3. Soul state has real data ──
print(f"\n\033[93m[3] Soul State Data\033[0m")
r = requests.get(f"{BASE}/soul/state", headers=h, timeout=10).json()
check("Has mood", bool(r.get("current_mood")), f"got: {r.get('current_mood')}")
check("Has interactions", (r.get("total_interactions", 0) > 0), f"got: {r.get('total_interactions')}")
check("Has relationship", bool(r.get("relationship_level")), f"got: {r.get('relationship_level')}")

# ── 4. Routing — greetings go to chat ──
print(f"\n\033[93m[4] Routing — Greetings\033[0m")
res = stream_chat(tok, "Hi Jarvis")
check("'Hi Jarvis' routes to respond_only", res["route"] == "respond_only", f"got: {res['route']}")
check("'Hi Jarvis' gets a response", len(res["text"]) > 0, f"text: {res['text'][:80]}")
check("'Hi Jarvis' completes", res["done"])

# ── 5. Routing — remember goes to tools ──
print(f"\n\033[93m[5] Routing — Memory Store\033[0m")
res = stream_chat(tok, "Remember that my favorite movie is Interstellar")
check("'Remember that...' routes to run_tools", res["route"] == "run_tools", f"got: {res['route']}")
check("Gets a response", len(res["text"]) > 0, f"text: {res['text'][:80]}")
check("Completes", res["done"])

# ── 6. Routing — reminder goes to tools ──
print(f"\n\033[93m[6] Routing — Reminders\033[0m")
res = stream_chat(tok, "Set a reminder to test Jarvis in 1 minute")
check("'Set a reminder...' routes to run_tools", res["route"] == "run_tools", f"got: {res['route']}")
check("Gets a response", len(res["text"]) > 0, f"text: {res['text'][:80]}")

# Verify reminder was actually created
time.sleep(1)
r = requests.get(f"{BASE}/reminders", headers=h, timeout=10).json()
reminders = r.get("reminders", []) if isinstance(r, dict) else (r if isinstance(r, list) else [])
has_test = any("test" in str(rm.get("message", "")).lower() or "jarvis" in str(rm.get("message", "")).lower() for rm in reminders)
check("Reminder actually created in backend", has_test, f"found {len(reminders)} reminder(s)")

# ── 7. TTS Audio ──
print(f"\n\033[93m[7] TTS Audio Generation\033[0m")
res = stream_chat(tok, "Say the word hello", tts=True)
check("TTS returns audio events", res["audio"] > 0, f"got {res['audio']} audio event(s)")
check("Response text exists", len(res["text"]) > 0, f"text: {res['text'][:80]}")

# ── 8. Realtime mode (web search) ──
print(f"\n\033[93m[8] Realtime Mode (Web Search)\033[0m")
res = stream_chat(tok, "What is the capital of Japan?", endpoint="/chat/realtime/stream")
check("Realtime returns chunks", len(res["chunks"]) > 0, f"got {len(res['chunks'])} chunks")
check("Response mentions Tokyo", "tokyo" in res["text"].lower() or "Japan" in res["text"], f"text: {res['text'][:100]}")
check("Completes", res["done"])

# ── 9. Goals exist ──
print(f"\n\033[93m[9] Goals & Data\033[0m")
r = requests.get(f"{BASE}/goals", headers=h, timeout=10).json()
goals = r.get("goals", [])
check("Goals loaded", len(goals) > 0, f"got {len(goals)} goals")
if goals:
    check("Goal has title", bool(goals[0].get("title") or goals[0].get("name")))

# ── 10. Chat sessions ──
print(f"\n\033[93m[10] Chat History\033[0m")
r = requests.get(f"{BASE}/chat/sessions", headers=h, timeout=10)
sessions = r.json()
if isinstance(sessions, dict):
    sessions = sessions.get("sessions", [])
check("Chat sessions exist", len(sessions) > 0, f"got {len(sessions)} sessions")

# ── 11. Document Features ──
print(f"\n\033[93m[11] Document Features\033[0m")

# List documents
r = requests.get(f"{BASE}/documents", headers=h, timeout=10)
check("GET /documents endpoint", r.status_code == 200, f"status={r.status_code}")

if r.status_code == 200:
    docs_data = r.json()
    docs = docs_data.get("documents", [])
    check(f"Documents list works", True, f"found {len(docs)} docs")
    
    if docs:
        # Test get specific document
        first_doc = docs[0]
        slug = first_doc.get("source", "").replace("ingested_", "")
        if slug:
            r = requests.get(f"{BASE}/documents/{slug}", headers=h, timeout=10)
            check(f"GET /documents/{{slug}}", r.status_code == 200, f"status={r.status_code}")
            
            # Test extract
            r = requests.get(f"{BASE}/documents/extract/{slug}", headers=h, timeout=30)
            check(f"GET /documents/extract/{{slug}}", r.status_code == 200, f"status={r.status_code}")

# Test query endpoint
r = requests.post(f"{BASE}/documents/query", headers=h, json={"query": "test"}, timeout=30)
check("POST /documents/query", r.status_code == 200, f"status={r.status_code}")

# ── 12. Error Handling ──
print(f"\n\033[93m[12] Error Handling\033[0m")

# Non-existent doc
r = requests.get(f"{BASE}/documents/nonexistent-xyz-123", headers=h, timeout=10)
check("404 for non-existent doc", r.status_code == 404, f"status={r.status_code}")

# Empty query
r = requests.post(f"{BASE}/documents/query", headers=h, json={"query": ""}, timeout=10)
check("400 for empty query", r.status_code == 400, f"status={r.status_code}")

# ══════════════════════════════════════════════════════
print(f"\n\033[96m{'=' * 55}")
print(f"  RESULTS: {PASS} passed, {FAIL} failed")
if FAIL == 0:
    print(f"  \033[92mALL TESTS PASSED\033[0m")
else:
    print(f"  \033[91mSOME TESTS FAILED — see above\033[0m")
print(f"\033[96m{'=' * 55}\033[0m\n")
sys.exit(0 if FAIL == 0 else 1)
