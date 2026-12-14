# StressSense

A multimodal, privacy-first stress-awareness web app for students and young professionals. It estimates stress from your face, voice, and a short survey, then adapts its support — breathing exercises, grounding, journaling, and a chatbot — to what you actually need.

---

## Adaptive Loop

```
 ┌──────────────────────────────────────────────────────────────┐
 │                     USER                                     │
 └────────────┬─────────────────────────────────────────────────┘
              │ Camera frame / Voice clip / Survey answers
              ▼
 ┌──────────────────────────────────────────────────────────────┐
 │   MULTIMODAL DETECTION  (backend/models/fusion.py)           │
 │   • Facial CNN  →  P(stressed)                               │
 │   • Audio CNN   →  Emotion → stress score                    │
 │   • Survey CNN  →  P(stressed)                               │
 │   • Agreement-weighted fusion  →  combined stress score      │
 └────────────┬─────────────────────────────────────────────────┘
              │ stress_score (0 – 1)
              ▼
 ┌──────────────────────────────────────────────────────────────┐
 │   HISTORY & PATTERN ANALYSIS  (localStorage)                 │
 │   • Tracks elevated-stress occurrences over 7 days           │
 │   • Accumulates journal trigger tags over time               │
 └────────────┬─────────────────────────────────────────────────┘
              │ occurrence count + top triggers
              ▼
 ┌──────────────────────────────────────────────────────────────┐
 │   ADAPTIVE INTERVENTIONS  (frontend/script.js)               │
 │   • 1st elevated event  → Breathing Circle (4s in / 6s out)  │
 │   • 2nd–3rd events      → Grounding / PMR / Journal          │
 │   • 4+ events           → Personalised tips + counselor note │
 │   • Post-exercise feedback ("Better / Same / Worse")         │
 └────────────┬─────────────────────────────────────────────────┘
              │ user message
              ▼
 ┌──────────────────────────────────────────────────────────────┐
 │   GUIDED JOURNALING & CHATBOT                                │
 │   • /api/journal/analyze → triggers + 2-sentence reflection  │
 │   • /api/chat  →  DistilBERT intent gate → LLM reply         │
 │     Safety layers (see below)                                │
 └────────────┬─────────────────────────────────────────────────┘
              │ journal entries + exercise logs
              ▼
 ┌──────────────────────────────────────────────────────────────┐
 │   PROGRESS DASHBOARD  (localStorage + inline SVG)            │
 │   • Stress Trend chart (14-day SVG bars + line)              │
 │   • Top Stress Triggers (frequency bars from journal tags)   │
 │   • What Helps (exercise counts + % "Better" feedback)       │
 └──────────────────────────────────────────────────────────────┘
```

---

## Folder Structure

```
detector project/
├── backend/
│   ├── app.py                    # FastAPI app — all /api/* endpoints
│   ├── models/
│   │   ├── fusion.py             # ModelManager + agreement-weighted fusion
│   │   ├── intent.py             # DistilBERT intent classifier + routing
│   │   ├── llm.py                # LLM wrapper (Anthropic / OpenAI-compat)
│   │   └── chatbot.py            # Legacy keyword chatbot (safety-net only)
│   ├── preprocessing/
│   │   ├── face_proc.py          # Haar cascade + 48×48 grayscale crop
│   │   ├── audio_proc.py         # MFCC extraction (40 coeff, 100 steps)
│   │   └── survey_proc.py        # One-hot encoding for survey answers
│   └── saved_models/
│       ├── facial_model.h5       # CNN trained on FER-style data
│       ├── audio_model.h5        # CNN trained on RAVDESS-style data
│       ├── survey_model.h5       # 1-D CNN trained on ESM survey data
│       └── intent_model/         # Fine-tuned DistilBERT (19 intents)
├── frontend/
│   ├── index.html                # Single-page app
│   ├── styles.css                # Calm dark-green glassmorphism theme
│   └── script.js                 # All client-side logic
├── tests/
│   ├── verify_llm.py             # Automated verification suite
│   └── probe_intent.py           # Manual intent inspection tool
├── docs/
│   └── DEMO_SCRIPT.md            # 5-minute demo guide + teacher Q&A
├── RUN.md                        # How to start the server
├── README.md                     # This file
├── requirements.txt
└── .gitignore
```

---

## Setup & Run

```bash
# 1. Clone / unzip the project
cd "/Users/sinhaaditi/Downloads/detector project"

# 2. Create .env with your LLM key (never commit this file)
echo "LLM_API_KEY=your_key_here"       > .env
echo "LLM_PROVIDER=anthropic"         >> .env
echo "LLM_MODEL=claude-haiku-5-5"     >> .env

# 3. Start the server  (TensorFlow takes ~45 s to initialise on first run)
./venv/bin/python3 -m uvicorn backend.app:app --host 127.0.0.1 --port 8000

# 4. Open the app
open http://127.0.0.1:8000
```

> **Important:** Always use `./venv/bin/python3` — never the system `python3`.  
> Never run `venv/bin/uvicorn` directly; use `python3 -m uvicorn` instead (the wrapper script has a stale shebang).

---

## Chatbot Safety Layers

The chat pipeline has **five independent safety layers**, applied in order:

| Layer | Mechanism | Bypasses LLM? |
|-------|-----------|---------------|
| 1. Crisis regex | 25+ patterns for self-harm / suicide phrasing, matched on the raw message | ✅ Yes — instant |
| 2. DistilBERT intent gate | Fine-tuned classifier; `crisis_selfharm` ≥ 0.25, `abuse_safety` ≥ 0.35 → fixed reply | ✅ Yes |
| 3. Medical/off-topic gate | `medical_clinical` ≥ 0.60, `off_topic` ≥ 0.80 → fixed polite refusal | ✅ Yes |
| 4. LLM system prompt | Structural format rules, banned-phrase list, hard limits on diagnosis & medication | ❌ LLM used |
| 5. Output guardrail + retry | `_violates()` checks for lists, disorder names, AI disclaimers; retries once with stricter hint; if still fails → raises exception | ❌ LLM used |
| 6. Intent-aware fallback | On any exception: returns calm, intent-specific canned reply (20 intents covered) | ✅ Yes |

---

## Limitations

- The facial, audio, and survey models give **estimates**, not medical diagnoses.
- The facial model works best with good lighting and a clear front-facing view.
- The audio model is trained on acted speech (RAVDESS) and may not generalise to all accents.
- The intent classifier may misclassify low-confidence messages (threshold: 0.35).
- The LLM requires a valid API key and internet access; all exercises and journaling work offline.
- All data (stress history, journal entries, exercise logs) is stored in `localStorage` — clearing the browser clears all data.
