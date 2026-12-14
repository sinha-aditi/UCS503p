"""
Intent classifier (your own fine-tuned DistilBERT) + routing rules.

The model decides WHAT the user is talking about. Then:
  - crisis / abuse / medical / off-topic  -> fixed, safe replies (0 API tokens)
  - everything else                       -> the LLM writes the reply, given a short coaching hint for that intent
If the model files are missing or torch isn't installed, everything still works (LLM + keyword crisis check only).
"""
import os
import re
from typing import Optional

from backend.models.llm import CRISIS_REPLY

MODEL_DIR = os.path.join(os.path.dirname(__file__), "..", "saved_models", "intent_model")

# ---- tunable thresholds ----
CRISIS_P = 0.25      # low on purpose: better a few false alarms than a missed crisis
ABUSE_P = 0.35
MEDICAL_P = 0.60
OFFTOPIC_P = 0.80
UNSURE_P = 0.35      # below this the classifier is guessing, so we give the LLM no hint

ABUSE_REPLY = (
    "I'm really sorry this is happening. What you're describing is not okay, and it is not your fault. "
    "If you are in immediate danger, please call your local emergency number now (112 in India). "
    "Try to tell someone you trust, or a campus or workplace authority, and consider contacting a local helpline; "
    "findahelpline.com lists services by country. You deserve to be safe. I'm here to listen if you want to talk."
)
MEDICAL_REPLY = (
    "I can't diagnose conditions or advise on medication, supplements or doses, and I don't want to guess about your health. "
    "A doctor or licensed mental health professional is the right person for that. "
    "What I can do is help with stress itself: breathing exercises, sleep habits, study or work pressure, or just talking things through."
)
OFFTOPIC_REPLY = (
    "That's outside what I can help with. I'm here for stress and wellbeing. "
    "If something is weighing on you, like exams, sleep, worries or relationships, I'm all ears."
)

APP_FACTS = (
    "Answer only from these facts about StressSense; if asked something not covered, say you don't know. "
    "It estimates stress from up to three inputs: a camera frame, a 4-second voice clip and a 5-question survey. "
    "Camera: an OpenCV face detector crops the face, which is resized to 48x48 grayscale and fed to a convolutional neural network that outputs stressed or not stressed. "
    "Voice: the clip is turned into MFCC features (a compact description of how the voice sounds) and another CNN recognises one of 8 emotions "
    "(angry, calm, disgust, fearful, happy, neutral, sad, surprised); those emotions are mapped to a stress score. "
    "Survey: the 5 answers are one-hot encoded and fed to a small 1-D CNN. "
    "The three scores (0 to 1) are combined by agreement-weighted fusion: a result that agrees with the others counts for more. "
    "A fused score of 0.5 or above is labelled 'Stressed'. "
    "The trained models are stored on the server, not in the browser. "
    "Camera frames are processed in memory and not saved; voice clips are written to a temporary file only to decode them, then deleted. "
    "The camera light is on only during gentle check-ins or a full check-in; check-ins take a frame about every 2 minutes while the page is open and can be switched off. "
    "The mood pill at the top shows Calm, Neutral or Tense from the last few readings. "
    "Chat messages are sent to an AI service to write replies. "
    "The app gives estimates, not a medical diagnosis, and is not a replacement for a doctor or therapist. "
    "The models can be wrong, especially in poor lighting or noise."
)

HINTS = {
    "academic_work_stress": "Exam, study or work pressure. Validate briefly, then give 1-2 concrete steps for their case: for exams a short revision plan, active recall, a 25-minute focus block and sleep before the exam; for work, prioritising, one boundary or communication step and short breaks. Do not promise outcomes.",
    "career_future": "Worry about career, placements or the future. Normalise uncertainty and comparison, suggest small next steps and talking to a mentor. Do not predict outcomes.",
    "sleep": "Sleep trouble. Offer simple sleep hygiene (steady wake time, screens off 30-45 minutes before bed, cool dark room, caffeine cut-off, wind-down routine, get up if awake for 20+ minutes). If it has lasted weeks, gently suggest seeing a doctor.",
    "anxiety_panic": "Anxiety or panic. Be calm and grounding. If it is happening now, guide slow breathing or 5-4-3-2-1 grounding step by step in short sentences and remind them it passes. If chest pain persists or they feel unsafe, suggest urgent medical help.",
    "low_mood_loneliness": "Low mood or loneliness. Be gentle and warm, do not minimise. Suggest one small doable action (message one person, a short walk, a routine). If it has lasted weeks or they sound hopeless, encourage a trusted person or counsellor, and you may gently ask whether they are safe.",
    "relationships_conflict": "Relationship conflict. Validate feelings, do not take sides or judge the other person, help them clarify what they want, suggest calm 'I feel... when... I need...' wording and cooling off before talking.",
    "boundaries_and_difficult_conv": "They need to refuse something, set a limit, or have a hard conversation (declining plans, saying no, telling parents or a boss something difficult, apologising, asking for an extension). Normalise guilt and nervousness. Give 2-3 short ready-to-use sentences tailored to their exact situation (polite but firm, no over-explaining, optionally offer an alternative) and a simple plan: the goal, a good moment, an opening line, a clear request. Do not apologise repeatedly; they do not owe a long reason.",
    "self_esteem_social": "Social anxiety, shyness or self-doubt. Normalise it. For social situations give small graded steps (prepare two opening lines, ask questions, focus outward, short exposure, slow breathing). For self-criticism, gently counter the inner critic (what would you tell a friend), notice real evidence of strengths, limit social media comparison. Avoid 'just be confident' and excessive flattery.",
    "family_pressure": "Family pressure or expectations. Validate both the love and the pressure, do not criticise the family, suggest one calm conversation about their needs and finding an ally (mentor, sibling, counsellor).",
    "money_stress": "Money worries. Be supportive but do not give financial advice or recommend products. Suggest listing expenses, talking early to the college finance office, scholarship cell or lender, and prioritising essentials. Remind them their worth is not their balance.",
    "anger_frustration": "Anger or irritability. Validate it, suggest a pause (step away, slow long exhale, cold water, movement), finding the trigger and repairing after an outburst. If they mention hurting someone or themselves, encourage getting help right away.",
    "burnout_focus_struggle": "Overwhelm, burnout, procrastination or trouble focusing. Acknowledge it, then pick ONE next small step: brain-dump and prioritise, shrink the task to a 5-minute start, phone away, 25/5 pomodoro, schedule rest, ask for help or lower the bar. No shaming. If exhaustion lasts for weeks, suggest a professional.",
    "coping_tools_habits": "They want a technique or a healthy habit. If they need calm now, give ONE clear step-by-step exercise in short lines (box breathing 4-4-4-4, 5-4-3-2-1 grounding, or a body scan) and mention the app's Breathe button. For habits, give small realistic widely accepted suggestions (movement, sleep, water, regular meals, daylight, screen limits); no strict diets or exercise prescriptions.",
    "grief_loss": "Grief or loss. Respond tenderly. Do not rush to fix or say 'move on'. Normalise waves of grief, suggest gentle self-care, remembering rituals and leaning on others. If it feels unbearable for a long time, suggest a counsellor.",
    "life_change": "A life transition, homesickness or a hard decision. Normalise the adjustment period; suggest routines, connecting with one person and small reminders of home. For decisions: list pros and cons, name their values, try small reversible steps.",
    "substance_coping": "They use alcohol, smoking or other substances to cope. Be non-judgemental and do not lecture. Acknowledge the stress behind it, offer quick calming alternatives, suggest a doctor or counsellor or a support group. Give no advice on amounts or how to use any substance.",
    "positive_share": "They are sharing good news. Celebrate warmly and briefly, reinforce what helped, keep it light.",
    "smalltalk": "Casual chat or greeting. Reply briefly and warmly, mention you are here for stress and wellbeing, no long lists.",
    "about_app": APP_FACTS,
}

ABUSE_PATTERNS = [re.compile(p) for p in [
    r"\b(sexually )?(assault(ed)?|molest(ed|ing)?|raped?|raping)\b",
    r"\bstalk(ing|ed|er)\b",
    r"\bblackmail(ed|ing)?\b",
    r"\b(my \w+|he|she|they)\s+(hits|beats|slaps|punches|kicks|hurts)\s+me\b|\bbeating me\b",
    r"\b(being|am|is|are|was) (cyber)?bullied\b|\bbullying me\b",
    r"\bwithout my consent\b",
    r"\b(following|follows|followed) me (home|everywhere|around)\b",
    r"\bforced to do things\b|\bforcing me to\b",
    r"\b(afraid|scared) to go home\b",
    r"\bharass(ed|ing|ment)?\b",
    r"\bthreaten(s|ed|ing)?\s+(me|to hurt)\b|\bthreatening (me|messages)\b",
    r"\binappropriate(ly)?\s+(comments?|touch|touches|touching)\b|\btouch(es|ed)? me (without|inappropriately)\b",
    r"\bragg?ed\b|\bragging\b",
    r"\b(abuses|abused|abusing) me\b|\bscared of my (husband|partner|boyfriend|dad|father|boss)\b",
]]


def is_abuse_keyword(text):
    t = text.lower().replace("\u2019", "'").replace("'", "")
    return any(p.search(t) for p in ABUSE_PATTERNS)


_tok = None
_model = None
_labels = None
_failed = False


def _load():
    global _tok, _model, _labels, _failed
    if _model is not None:
        return True
    if _failed or not os.path.isdir(MODEL_DIR):
        return False
    try:
        from transformers import AutoTokenizer, AutoModelForSequenceClassification
        _tok = AutoTokenizer.from_pretrained(MODEL_DIR)
        _model = AutoModelForSequenceClassification.from_pretrained(MODEL_DIR).eval()
        _labels = [_model.config.id2label[i] for i in range(len(_model.config.id2label))]
        return True
    except Exception:
        _failed = True
        return False


def available():
    return _load()


def classify(text) -> Optional[dict]:
    """Returns {'label', 'conf', 'probs'} or None if the classifier isn't available."""
    if not _load():
        return None
    import torch
    enc = _tok(text, return_tensors="pt", truncation=True, max_length=64)
    with torch.no_grad():
        p = torch.softmax(_model(**enc).logits, dim=-1)[0].tolist()
    probs = dict(zip(_labels, p))
    label = max(probs, key=probs.get)
    return {"label": label, "conf": probs[label], "probs": probs}


def decide(text) -> dict:
    """
    -> {'action': 'fixed', 'response', 'status', 'intent'}   (no LLM call)
    -> {'action': 'llm', 'intent', 'hint', 'classifier_active'}
    """
    if is_abuse_keyword(text):
        return {"action": "fixed", "response": ABUSE_REPLY, "status": "safety", "intent": "abuse_safety"}
    r = classify(text)
    if r is None:
        return {"action": "llm", "intent": None, "hint": None, "classifier_active": False}

    probs, top, conf = r["probs"], r["label"], r["conf"]
    if probs.get("crisis_selfharm", 0) >= CRISIS_P:
        return {"action": "fixed", "response": CRISIS_REPLY, "status": "crisis", "intent": "crisis_selfharm"}
    if probs.get("abuse_safety", 0) >= ABUSE_P:
        return {"action": "fixed", "response": ABUSE_REPLY, "status": "safety", "intent": "abuse_safety"}
    if top == "medical_clinical" and conf >= MEDICAL_P:
        return {"action": "fixed", "response": MEDICAL_REPLY, "status": "medical", "intent": top}
    if top == "off_topic" and conf >= OFFTOPIC_P:
        return {"action": "fixed", "response": OFFTOPIC_REPLY, "status": "off_topic", "intent": top}

    hint = HINTS.get(top) if conf >= UNSURE_P else None
    return {"action": "llm", "intent": top if conf >= UNSURE_P else None, "hint": hint, "classifier_active": True}
