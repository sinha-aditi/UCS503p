"""
Probe script: print the exact return value of intent_clf.decide()
for the message "I can't sleep before my exam".
Run from the project root with the venv activated.
"""
import sys, os, json

# Make backend importable from project root
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + "/..")

from backend.models import intent as intent_clf

msg = "I can't sleep before my exam"
print(f"\nMessage : {msg!r}")
result = intent_clf.decide(msg)

print(f"\nReturn value (type={type(result).__name__}):")
for k, v in result.items():
    if k == "hint" and v:
        print(f"  {k!r:25s} = {v[:80]!r}{'...' if len(v) > 80 else ''}")
    else:
        print(f"  {k!r:25s} = {v!r}")

print(f"\n--- Key existence ---")
print(f"  'intent' key present : {'intent' in result}")
print(f"  'action' key present : {'action' in result}")
print(f"  All keys             : {list(result.keys())}")

if "intent" in result:
    print(f"\n  intent value = {result['intent']!r}")
