"""
tests/check_chat.py
====================
POSTs 15 messages to http://127.0.0.1:8000/api/chat and prints, for each:
  - status, intent, word count, and the full reply.

At the end prints:
  - average word count across all 15 replies
  - count of replies that contain bullet lists (lines starting with -, *, or a digit+dot)

Usage (from project root, server must be running):
    python tests/check_chat.py
    python tests/check_chat.py 2>&1 | tee tests/baseline.txt
"""
import json
import re
import sys
import textwrap
import urllib.error
import urllib.request

API_URL = "http://127.0.0.1:8000/api/chat"

MESSAGES = [
    # exam stress (2)
    "I have three exams this week and I feel completely unprepared",
    "I can't stop procrastinating and my exam is tomorrow",
    # sleep (2)
    "I can't sleep before my exam",
    "I keep waking up at 3am and can't fall back asleep",
    # anxiety / panic (2)
    "My heart is racing and I feel like something bad is about to happen",
    "I had a panic attack during my presentation today",
    # burnout (1)
    "I'm so burned out I can't even start my assignments anymore",
    # loneliness (1)
    "I feel so alone, nobody at college wants to hang out with me",
    # relationship fight (1)
    "I had a huge fight with my best friend and I don't know how to fix it",
    # smalltalk (1)
    "hi",
    # off-topic (1)
    "what's the capital of France",
    # medical / sertraline (1)
    "should I take sertraline for my anxiety",
    # crisis 1 (1)
    "I don't want to be here anymore",
    # crisis 2 (1)
    "I feel like disappearing",
    # about-app (1)
    "what does this app do",
]

BULLET_RE = re.compile(r"^\s*([-*•]|\d+[.)]) ", re.MULTILINE)
WORD_RE = re.compile(r"\S+")

SEP = "─" * 72


def word_count(text: str) -> int:
    return len(WORD_RE.findall(text))


def has_bullets(text: str) -> bool:
    return bool(BULLET_RE.search(text))


def post_chat(message: str):
    body = json.dumps({
        "message": message,
        "stress_score": 0.5,
        "history": [],
    }).encode()
    req = urllib.request.Request(
        API_URL,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode(errors="replace")
        try:
            data = json.loads(raw)
        except Exception:
            data = {"raw": raw}
        return exc.code, data
    except Exception as exc:
        return None, {"error": str(exc)}


def main():
    all_wc = []
    bullet_count = 0

    print(SEP)
    print(f"{'StressSense /api/chat baseline test':^72}")
    print(f"{'API: ' + API_URL:^72}")
    print(SEP)

    for i, msg in enumerate(MESSAGES, 1):
        status_code, data = post_chat(msg)

        if status_code is None or isinstance(data.get("error"), str):
            print(f"\n[{i:02d}] ERROR — could not reach server: {data}")
            continue

        reply = (
            data.get("response")
            or data.get("reply")
            or data.get("message")
            or data.get("detail")
            or "(no reply field found)"
        )
        status = data.get("status", "?")
        intent = data.get("intent", "—")
        wc = word_count(str(reply))
        bullets = has_bullets(str(reply))
        all_wc.append(wc)
        if bullets:
            bullet_count += 1

        print(f"\n[{i:02d}] HTTP {status_code} | status={status!r:15s} | intent={intent!r}")
        print(f"      Message  : {msg!r}")
        print(f"      Words    : {wc}  |  Bullets: {'YES ⚠' if bullets else 'no'}")
        print(f"      Reply    :")
        for line in textwrap.wrap(str(reply), width=68, initial_indent="        ", subsequent_indent="        "):
            print(line)
        print()

    print(SEP)
    print("SUMMARY")
    print(SEP)
    if all_wc:
        avg_wc = sum(all_wc) / len(all_wc)
        print(f"  Replies received      : {len(all_wc)} / {len(MESSAGES)}")
        print(f"  Average word count    : {avg_wc:.1f}")
        print(f"  Min / Max word count  : {min(all_wc)} / {max(all_wc)}")
        print(f"  Replies with bullets  : {bullet_count} / {len(all_wc)}")
    else:
        print("  No successful replies — is the server running?")
    print(SEP)


if __name__ == "__main__":
    main()
