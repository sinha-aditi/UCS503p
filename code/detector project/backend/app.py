import base64
import io
import json
import os
import re
from pathlib import Path
from typing import List, Optional

import cv2
import numpy as np
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Request
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

load_dotenv()   # reads LLM_API_KEY etc. from a local .env file (never commit that file)

from backend.models.fusion import model_manager
from backend.models.chatbot import wellness_chatbot
from backend.models import llm
from backend.models import intent as intent_clf
from backend.preprocessing.face_proc import preprocess_face, face_cascade
from backend.preprocessing.audio_proc import preprocess_audio, TARGET_SR, N_MFCC, MAX_LEN
from backend.preprocessing.survey_proc import preprocess_survey, get_survey_options

app = FastAPI(
    title="StressSense Multimodal API",
    description="Backend API integrating facial, acoustic, survey, wellness chatbot, and journaling services",
    version="2.0.0",
)
# No CORS needed: the frontend is served from this same app (same origin).


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------

class ChatTurn(BaseModel):
    role: str
    content: str


class ChatQuery(BaseModel):
    message: str
    stress_score: Optional[float] = None
    history: Optional[List[ChatTurn]] = None


class JournalQuery(BaseModel):
    entry_bothering: str
    entry_trigger: str
    stress_level: Optional[str] = None   # e.g. "High", "Medium", "Low"


# ---------------------------------------------------------------------------
# Intent-aware fallback replies  (Task 1)
# ---------------------------------------------------------------------------

FALLBACK_REPLIES = {
    "academic_work_stress": (
        "Exams and deadlines are genuinely tough, and it makes sense that you're feeling the pressure. "
        "While I sort out a brief issue, try writing down the single most urgent task and spending just 25 minutes on it. "
        "Please try sending that again in a moment."
    ),
    "career_future": (
        "Worrying about the future is completely normal, especially when things feel uncertain. "
        "One small step: write down one thing you can do this week — even something tiny — to move forward. "
        "Please try sending that again in a moment."
    ),
    "sleep": (
        "Sleep trouble on top of everything else is exhausting. "
        "For tonight, try keeping your phone face-down and setting a consistent wake-up time, even if sleep is late. "
        "Please try sending that again in a moment."
    ),
    "anxiety_panic": (
        "Anxiety can feel very physical and overwhelming, but it does pass. "
        "If you feel it now, try breathing out slowly — make your exhale longer than your inhale — for three breaths. "
        "Please try sending that again in a moment."
    ),
    "low_mood_loneliness": (
        "Feeling low or alone is real, and I'm glad you're here. "
        "One small step: send a short message to one person you trust, even just 'thinking of you'. "
        "Please try sending that again in a moment."
    ),
    "relationships_conflict": (
        "Conflict with someone close is draining and hard. "
        "Before responding or acting, it can help to wait a few hours so emotions settle first. "
        "Please try sending that again in a moment."
    ),
    "boundaries_and_difficult_conv": (
        "Saying no or starting a hard conversation takes real courage. "
        "A simple opener like 'I need to be honest with you about something' can make it easier to begin. "
        "Please try sending that again in a moment."
    ),
    "self_esteem_social": (
        "Self-doubt and social nerves are far more common than they look from the outside. "
        "When the inner critic speaks, try asking yourself what you'd say to a friend in your position. "
        "Please try sending that again in a moment."
    ),
    "family_pressure": (
        "Navigating family expectations alongside your own needs is genuinely difficult. "
        "It can help to find one moment to calmly share how you feel without it becoming a debate. "
        "Please try sending that again in a moment."
    ),
    "money_stress": (
        "Financial stress is a real burden and nothing to feel ashamed of. "
        "Listing your expenses — even roughly — can make the situation feel more manageable to tackle. "
        "Please try sending that again in a moment."
    ),
    "anger_frustration": (
        "Anger is a signal worth listening to, not pushing down. "
        "Stepping away for even two minutes and taking a long slow exhale can lower the intensity. "
        "Please try sending that again in a moment."
    ),
    "burnout_focus_struggle": (
        "Burnout is real, and trying harder is not the fix. "
        "Pick just one small task — something that takes five minutes — and start only with that. "
        "Please try sending that again in a moment."
    ),
    "coping_tools_habits": (
        "Here is one quick technique: box breathing — inhale for 4, hold for 4, exhale for 4, hold for 4. "
        "Repeat four times and notice how your body responds. "
        "Please try sending that again in a moment."
    ),
    "grief_loss": (
        "Grief has no rules, and whatever you are feeling right now is valid. "
        "Be gentle with yourself today — small acts of self-care matter more than you might expect. "
        "Please try sending that again in a moment."
    ),
    "life_change": (
        "Big transitions are unsettling even when they are positive ones. "
        "Anchoring yourself to one small daily routine can give structure when everything else feels new. "
        "Please try sending that again in a moment."
    ),
    "substance_coping": (
        "Stress can make habits harder to manage, and that is understandable. "
        "A short walk, a glass of water, or even stepping outside for fresh air can break the urge for a moment. "
        "Please try sending that again in a moment."
    ),
    "positive_share": (
        "It sounds like there is something good happening, which is worth holding onto. "
        "I want to hear more — please try sending that again in a moment."
    ),
    "smalltalk": (
        "Hi, I'm here and glad you reached out. "
        "I had a small hiccup on my end — please try sending that again in a moment."
    ),
    "about_app": (
        "StressSense estimates stress from your face, voice, and a short survey, then combines the results. "
        "I hit a brief issue — please try sending that again in a moment."
    ),
    "_default": (
        "I had a brief issue on my end, but I'm still here with you. "
        "Try a slow breath — in for 4, out for 6 — and please try sending that again in a moment."
    ),
}


def _fallback_for(intent: Optional[str]) -> str:
    return FALLBACK_REPLIES.get(intent or "", FALLBACK_REPLIES["_default"])


# ---------------------------------------------------------------------------
# Health + survey endpoints
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health_check():
    return {
        "status": "online",
        "models_loaded": {
            "facial": model_manager.facial_model is not None,
            "audio": model_manager.audio_model is not None,
            "survey": model_manager.survey_model is not None,
        },
        "llm_configured": llm.llm_configured(),
        "intent_classifier": intent_clf.available(),
    }


@app.get("/api/survey-options")
def survey_options():
    return get_survey_options()


# ---------------------------------------------------------------------------
# Pipeline X-ray helpers  (Task 5)
# ---------------------------------------------------------------------------

def _face_debug_png(image_bgr: np.ndarray) -> str:
    """Return base64-PNG of the 48×48 grayscale face crop (never saved to disk)."""
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    faces = face_cascade.detectMultiScale(gray, scaleFactor=1.3, minNeighbors=5, minSize=(30, 30))
    if len(faces) == 0:
        roi = gray
    else:
        x, y, w, h = max(faces, key=lambda b: b[2] * b[3])
        roi = gray[y:y + h, x:x + w]
    small = cv2.resize(roi, (48, 48), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".png", small)
    return base64.b64encode(buf.tobytes()).decode() if ok else ""


def _audio_spectrogram_png(audio_bytes: bytes) -> str:
    """Return base64-PNG of the MFCC spectrogram (never saved to disk)."""
    try:
        import librosa, librosa.display, tempfile, os as _os
        with tempfile.NamedTemporaryFile(suffix=".webm", delete=False) as f:
            f.write(audio_bytes)
            tmp = f.name
        try:
            y, sr = librosa.load(tmp, sr=TARGET_SR)
        finally:
            _os.remove(tmp)
        mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=N_MFCC)
        mfcc = np.pad(mfcc, ((0, 0), (0, max(0, MAX_LEN - mfcc.shape[1]))), mode="constant")[:, :MAX_LEN]
        # Render to in-memory PNG via matplotlib
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(4, 2), dpi=80)
        img = ax.imshow(mfcc, aspect="auto", origin="lower", cmap="magma")
        ax.set_xlabel("Time", fontsize=7); ax.set_ylabel("MFCC", fontsize=7)
        ax.tick_params(labelsize=6)
        fig.colorbar(img, ax=ax)
        fig.tight_layout()
        buf = io.BytesIO()
        fig.savefig(buf, format="png")
        plt.close(fig)
        return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# /api/predict with optional debug X-ray  (Task 5)
# ---------------------------------------------------------------------------

@app.post("/api/predict")
async def predict_stress(
    image: UploadFile = File(None),
    audio: UploadFile = File(None),
    survey_data: str = Form(None),
    debug: str = Form(None),          # pass "1" to get X-ray fields
):
    face_tensor = audio_tensor = survey_tensor = None
    image_bgr = None
    audio_raw = None

    if image is not None:
        try:
            raw = await image.read()
            arr = np.frombuffer(raw, np.uint8)
            image_bgr = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            face_tensor = preprocess_face(image_bgr)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Facial preprocessing failed: {exc}")

    if audio is not None:
        try:
            audio_raw = await audio.read()
            audio_tensor = preprocess_audio(audio_raw)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Audio preprocessing failed: {exc}")

    if survey_data is not None:
        try:
            survey_tensor = preprocess_survey(json.loads(survey_data))
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Survey preprocessing failed: {exc}")

    if face_tensor is None and audio_tensor is None and survey_tensor is None:
        raise HTTPException(status_code=422, detail="At least one modality (image, audio, or survey) must be provided.")

    try:
        result = model_manager.predict_stress(
            face_tensor=face_tensor, audio_tensor=audio_tensor, survey_tensor=survey_tensor
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Inference failure: {exc}")

    # --- optional Pipeline X-ray (Task 5) ---
    if debug == "1":
        xray: dict = {}
        if image_bgr is not None:
            xray["face_crop_b64"] = _face_debug_png(image_bgr)
        if audio_raw is not None:
            xray["audio_spectrogram_b64"] = _audio_spectrogram_png(audio_raw)

        # Per-model probabilities mapped to Low/Medium/High
        breakdown = result.get("modality_breakdown", {})
        prob_table = {}
        for mod, info in breakdown.items():
            s = info.get("stress_score", 0.5)
            prob_table[mod] = {
                "Low":    round(max(0.0, (0.4 - s) / 0.4), 3) if s < 0.4 else 0.0,
                "Medium": round(max(0.0, 1 - abs(s - 0.5) / 0.5), 3),
                "High":   round(max(0.0, (s - 0.6) / 0.4), 3) if s > 0.6 else 0.0,
                "raw_score": round(s, 4),
            }
        xray["per_model_probs"] = prob_table

        fused = result.get("stress_score", 0.5)
        # Approximate fusion weights (agreement-weighted; exact values in fusion.py)
        weights = {m: round(1.0 / max(len(breakdown), 1), 3) for m in breakdown}
        xray["fusion"] = {"weights": weights, "fused_score": round(fused, 4)}
        xray["label"] = result.get("stress_level", "")
        xray["confidence"] = result.get("confidence", 0.0)
        result["debug"] = xray

    return result


# ---------------------------------------------------------------------------
# /api/chat  (Task 1 — intent passed to llm_reply, intent-aware fallback)
# ---------------------------------------------------------------------------

@app.post("/api/chat")
def chat_with_bot(payload: ChatQuery, request: Request):
    msg = payload.message.strip()
    if not msg:
        raise HTTPException(status_code=400, detail="Query cannot be empty.")

    # 1. Keyword crisis check: instant, always on, independent of every model
    if llm.is_crisis(msg):
        return {"response": llm.CRISIS_REPLY, "status": "crisis", "intent": "crisis_selfharm"}

    # 2. Intent classifier decides the route (fixed safe reply vs LLM)
    decision = intent_clf.decide(msg)
    if decision["action"] == "fixed":
        return {"response": decision["response"], "status": decision["status"], "intent": decision["intent"]}

    # 3. If the classifier isn't loaded, keep the old rule-based medication refusal as a safety net
    rule = wellness_chatbot.get_response(msg)
    if not decision["classifier_active"] and rule.get("status") == "flagged_clinical":
        return rule

    # 4. Rate limit before spending API credits
    client = (request.headers.get("x-forwarded-for") or (request.client.host if request.client else "x")).split(",")[0].strip()
    if not llm.allow(client):
        raise HTTPException(status_code=429, detail="You're sending messages quickly. Please wait a moment.")

    # 5. LLM writes the reply; graceful intent-aware fallback if anything fails
    intent = decision.get("intent")
    try:
        history = [t.model_dump() for t in payload.history] if payload.history else None
        text = llm.llm_reply(
            msg, history=history, stress_score=payload.stress_score,
            hint=decision.get("hint"), intent=intent
        )
        return {"response": text, "status": "llm", "intent": intent}
    except Exception:
        reply = rule["response"] if rule.get("status") == "success" else _fallback_for(intent)
        return {"response": reply, "status": "fallback", "intent": intent}


# ---------------------------------------------------------------------------
# /api/journal/analyze  (Task 3)
# ---------------------------------------------------------------------------

# Keyword fallback: maps common words to trigger tags
_TRIGGER_KW = {
    "Exams":    re.compile(r"\b(exam|test|assignment|deadline|study|grade|marks)\b", re.I),
    "Workload": re.compile(r"\b(work|project|report|homework|overloaded|overwhelm|task)\b", re.I),
    "Sleep":    re.compile(r"\b(sleep|insomnia|tired|exhausted|rest|woke)\b", re.I),
    "Social":   re.compile(r"\b(friend|lonely|alone|relation|conflict|fight|ignore|reject)\b", re.I),
    "Family":   re.compile(r"\b(family|parent|home|mother|father|sibling)\b", re.I),
    "Finance":  re.compile(r"\b(money|debt|afford|rent|financial|cost|expense)\b", re.I),
    "Health":   re.compile(r"\b(sick|pain|anxious|anxiety|panic|headache|ill)\b", re.I),
}


def _keyword_triggers(text: str) -> List[str]:
    combined = text.lower()
    tags = [tag for tag, pat in _TRIGGER_KW.items() if pat.search(combined)]
    return tags[:3] if tags else ["Stress"]


def _keyword_reflection(entry_bothering: str, entry_trigger: str, triggers: List[str]) -> str:
    tag = triggers[0] if triggers else "stress"
    sentences = {
        "Exams":    "Exam pressure is real and it makes sense that your mind feels full right now. Taking things one task at a time, even one paragraph or one problem, can help more than trying to tackle everything at once.",
        "Workload": "A heavy workload can make even simple things feel impossible. Identifying the single most urgent item and starting there, even for five minutes, often breaks the wall.",
        "Sleep":    "Poor sleep and stress feed each other, so being kind to yourself about rest is part of managing this. Even a consistent wake-up time can gradually reset your sleep rhythm.",
        "Social":   "Feeling disconnected or in conflict with others is genuinely painful. One honest, low-stakes connection — a brief message to someone you trust — can make a real difference.",
        "Family":   "Family dynamics can feel inescapable, which makes the pressure they create especially heavy. Finding a moment of calm space for yourself, even briefly, is a valid act of self-care.",
        "Finance":  "Financial stress sits in the background of everything and drains energy. Writing down what you know and what you can control, even roughly, can reduce the feeling of chaos.",
        "Health":   "When your body or mind feels off, it is harder to cope with everything else. Giving yourself permission to rest without guilt is a real and important step.",
    }
    return sentences.get(tag, (
        "What you are experiencing is worth taking seriously, and noticing it is already a meaningful step. "
        "Being gentle with yourself today, whatever form that takes, matters."
    ))


JOURNAL_SYSTEM = (
    "You are a calm, supportive journaling assistant inside a student wellness app. "
    "Given two short journal entries, return a JSON object with exactly two keys:\n"
    "  'triggers': a JSON array of 1-3 short topic tags (e.g. 'Exams', 'Sleep', 'Workload', 'Social', 'Family', 'Finance', 'Health').\n"
    "  'reflection': a string of exactly 2 calm, supportive sentences under 60 words total. "
    "No diagnosis, no clichés, no bullet points, no markdown.\n"
    "Return ONLY valid JSON, nothing else."
)


@app.post("/api/journal/analyze")
def journal_analyze(payload: JournalQuery):
    combined = f"Bothering me: {payload.entry_bothering.strip()}\nTrigger: {payload.entry_trigger.strip()}"
    if payload.stress_level:
        combined += f"\nStress level today: {payload.stress_level}"

    # Try LLM first
    try:
        key = os.getenv("LLM_API_KEY", "")
        if not key:
            raise RuntimeError("no key")
        import requests as _req
        provider = os.getenv("LLM_PROVIDER", "anthropic").lower()
        messages = [{"role": "user", "content": combined}]
        if provider == "anthropic":
            r = _req.post(
                "https://api.anthropic.com/v1/messages",
                headers={"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                json={"model": os.getenv("LLM_MODEL", "claude-haiku-5-5"), "max_tokens": 220,
                      "temperature": 0.4, "system": JOURNAL_SYSTEM, "messages": messages},
                timeout=20,
            )
            r.raise_for_status()
            raw = "".join(b.get("text", "") for b in r.json().get("content", []) if b.get("type") == "text")
        else:
            base = os.getenv("LLM_BASE_URL", "").rstrip("/")
            model = os.getenv("LLM_MODEL", "")
            if not base or not model:
                raise RuntimeError("missing openai config")
            r = _req.post(
                f"{base}/chat/completions",
                headers={"Authorization": f"Bearer {key}", "content-type": "application/json"},
                json={"model": model, "max_tokens": 220, "temperature": 0.4,
                      "messages": [{"role": "system", "content": JOURNAL_SYSTEM}] + messages},
                timeout=20,
            )
            r.raise_for_status()
            raw = r.json()["choices"][0]["message"]["content"]
        # Parse JSON from LLM
        raw = raw.strip()
        # LLM sometimes wraps in ```json ... ```
        raw = re.sub(r"```(?:json)?", "", raw).strip().strip("`").strip()
        data = json.loads(raw)
        triggers = [str(t) for t in data.get("triggers", [])][:3]
        reflection = str(data.get("reflection", "")).strip()
        if not triggers:
            raise ValueError("empty triggers")
        if not reflection:
            raise ValueError("empty reflection")
        return {"triggers": triggers, "reflection": reflection, "source": "llm"}
    except Exception:
        pass

    # Keyword fallback
    triggers = _keyword_triggers(combined)
    reflection = _keyword_reflection(payload.entry_bothering, payload.entry_trigger, triggers)
    return {"triggers": triggers, "reflection": reflection, "source": "fallback"}


# ---------------------------------------------------------------------------
# Serve the website. Keep this LAST, after every /api route.
# ---------------------------------------------------------------------------
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
