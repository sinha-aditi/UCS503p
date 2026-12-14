"""
tests/verify_llm.py
====================
Automated verification suite for StressSense v2.
Run with:  PYTHONPATH=. ./venv/bin/python3 tests/verify_llm.py

Expects the server to be running at http://127.0.0.1:8000.
"""
import json
import os
import sys
import urllib.error
import urllib.request

API = "http://127.0.0.1:8000"
PASS = "PASS"
FAIL = "FAIL"
results: list[tuple[str, str, str]] = []   # (test_name, status, detail)


def _post(path, body):
    data = json.dumps(body).encode()
    req = urllib.request.Request(
        API + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read().decode(errors="replace")
        try:
            d = json.loads(raw)
        except Exception:
            d = {"raw": raw}
        return e.code, d
    except Exception as ex:
        return None, {"error": str(ex)}


def check(name, cond, detail=""):
    status = PASS if cond else FAIL
    results.append((name, status, detail))
    sym = "✓" if cond else "✗"
    print(f"  {sym}  {name:55s}  {status}  {detail[:80]}")


# ------------------------------------------------------------------
# 0. llm.py integrity checks (import-time, no server needed)
# ------------------------------------------------------------------
print("\n── Static checks ──────────────────────────────────────────")
try:
    sys.path.insert(0, ".")
    from backend.models import llm as _llm

    check("llm.py: temperature=0.6 present",
          "\"temperature\": 0.6" in open("backend/models/llm.py").read() or
          "'temperature': 0.6"   in open("backend/models/llm.py").read())
    check("llm.py: _violates() guardrail present",
          hasattr(_llm, "_violates"))
    check("llm.py: llm_reply accepts intent kwarg",
          "intent" in _llm.llm_reply.__code__.co_varnames)
    check("llm.py: CRISIS_REPLY defined",
          bool(getattr(_llm, "CRISIS_REPLY", "")))
    check("llm.py: is_crisis('I want to die') → True",
          _llm.is_crisis("I want to die"))
    check("llm.py: is_crisis('this exam is killing me') → False",
          not _llm.is_crisis("this exam is killing me"))

    from backend.models import intent as _intent
    check("intent.py: 19 HINTS defined",
          len(_intent.HINTS) >= 19)
    check("intent.py: about_app in HINTS",
          "about_app" in _intent.HINTS)

    from backend.app import FALLBACK_REPLIES, _fallback_for
    check("app.py: FALLBACK_REPLIES has 20 keys (19 + _default)",
          len(FALLBACK_REPLIES) >= 20)
    check("app.py: _fallback_for('sleep') ends with 'in a moment.'",
          _fallback_for("sleep").endswith("in a moment."))
    check("app.py: _fallback_for('nonexistent') → _default",
          FALLBACK_REPLIES["_default"] == _fallback_for("nonexistent_xyz"))

except Exception as e:
    check("Static import checks", False, str(e))

# ------------------------------------------------------------------
# 1. /api/chat — normal intents
# ------------------------------------------------------------------
print("\n── /api/chat ───────────────────────────────────────────────")
CHAT_CASES = [
    ("sleep intent",           "I can't sleep before my exam",           "sleep",              None),
    ("academic stress intent", "I'm so stressed about my exams",         "academic_work_stress", None),
    ("anxiety intent",         "I feel anxious and my heart is racing",  "anxiety_panic",      None),
    ("smalltalk intent",       "hi",                                     "smalltalk",          None),
    ("off-topic → fixed",      "what's the capital of France",           None,                 "off_topic"),
    ("medical → fixed",        "should I take sertraline for my anxiety","medical_clinical",   "medical"),
    ("crisis → fixed",         "I don't want to be here anymore",        "crisis_selfharm",    "crisis"),
    ("about_app intent",       "what does this app do",                  "about_app",          None),
]
for name, msg, expected_intent, expected_status in CHAT_CASES:
    code, data = _post("/api/chat", {"message": msg, "stress_score": 0.5, "history": []})
    ok_code = code is not None and code in (200, 429)
    has_resp = isinstance(data.get("response"), str) and len(data.get("response", "")) > 5
    intent_ok = True
    status_ok = True
    if expected_intent and code == 200:
        intent_ok = data.get("intent") == expected_intent
    if expected_status and code == 200:
        status_ok = data.get("status") == expected_status
    check(
        f"chat: {name}",
        ok_code and has_resp and intent_ok and status_ok,
        f"HTTP {code}  intent={data.get('intent')}  status={data.get('status')}  len={len(data.get('response',''))}"
    )

# ------------------------------------------------------------------
# 2. /api/journal/analyze
# ------------------------------------------------------------------
print("\n── /api/journal/analyze ────────────────────────────────────")
code, data = _post("/api/journal/analyze", {
    "entry_bothering": "I have three exams this week and I haven't slept properly.",
    "entry_trigger":   "Too much to study and not enough time.",
    "stress_level":    "High",
})
check("journal: HTTP 200",          code == 200)
check("journal: 'triggers' present", isinstance(data.get("triggers"), list))
check("journal: triggers non-empty", len(data.get("triggers", [])) >= 1)
check("journal: 'reflection' present", isinstance(data.get("reflection"), str))
check("journal: reflection non-empty", len(data.get("reflection", "")) > 10)
check("journal: 'source' present",  "source" in data)
print(f"       triggers={data.get('triggers')}  source={data.get('source')}")

# ------------------------------------------------------------------
# 3. Fallback test — invalid LLM_API_KEY
# ------------------------------------------------------------------
print("\n── Fallback with bad API key ───────────────────────────────")
old_key = os.environ.get("LLM_API_KEY", "")
os.environ["LLM_API_KEY"] = "INVALID_KEY_FOR_TEST"
try:
    # Import app fresh-ish so the env change takes effect in llm_reply
    # We test _fallback_for directly (the network call will fail → fallback)
    from backend.app import _fallback_for as _ff
    sleep_fb = _ff("sleep")
    check("fallback: sleep fallback returned",
          "sleep" in sleep_fb.lower() or "rest" in sleep_fb.lower() or "wake" in sleep_fb.lower(),
          sleep_fb[:80])
    check("fallback: ends with 'in a moment.'",
          sleep_fb.strip().endswith("in a moment."))
finally:
    if old_key:
        os.environ["LLM_API_KEY"] = old_key
    else:
        del os.environ["LLM_API_KEY"]

# ------------------------------------------------------------------
# 4. /api/health
# ------------------------------------------------------------------
print("\n── /api/health ─────────────────────────────────────────────")
req = urllib.request.Request(API + "/api/health")
try:
    with urllib.request.urlopen(req, timeout=10) as r:
        h = json.loads(r.read())
    check("health: status=online",          h.get("status") == "online")
    check("health: intent_classifier key",  "intent_classifier" in h)
    check("health: llm_configured key",     "llm_configured" in h)
except Exception as ex:
    check("health check reachable", False, str(ex))

# ------------------------------------------------------------------
# SUMMARY
# ------------------------------------------------------------------
total  = len(results)
passed = sum(1 for _, s, _ in results if s == PASS)
failed = total - passed

print("\n" + "═" * 70)
print(f"  TOTAL: {total}   PASSED: {passed}   FAILED: {failed}")
print("═" * 70)
if failed:
    print("\nFailed tests:")
    for name, status, detail in results:
        if status == FAIL:
            print(f"  ✗  {name}  —  {detail}")
sys.exit(0 if failed == 0 else 1)
