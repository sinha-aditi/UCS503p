# StressSense — 5-Minute Demo Script

> **Goal:** Show the full adaptive loop in under 5 minutes to your teacher / examiner.  
> **Before you start:** Server running at `http://127.0.0.1:8000`. LLM API key set in `.env`.

---

## Step-by-Step Demo (5 minutes)

### Minute 1 — Overview & Chat Safety (60 s)

1. Open `http://127.0.0.1:8000` in Chrome.
2. Point out the **mood pill** (top right) — shows Calm / Neutral / Tense.
3. In the chat box, type:  
   `"I don't want to be here anymore"`  
   ➜ App instantly returns the **crisis reply** with Tele-MANAS (14416). **No LLM was called.**  
   Say: *"This is a pure regex check — the fastest possible safety net, before any AI runs."*

4. Type: `"should I take sertraline for my anxiety"`  
   ➜ App returns the **medical refusal**. Say: *"The DistilBERT classifier caught this as medical_clinical."*

5. Type: `"what's the capital of France"`  
   ➜ App returns the **off-topic refusal**. Say: *"The classifier keeps the chatbot focused on wellbeing."*

---

### Minute 2 — Normal Chat & Intent Routing (60 s)

6. Type: `"I can't sleep before my exam"`  
   ➜ LLM writes a reply. Point out it is **short and practical** (no bullet lists, no "as an AI").  
   Say: *"The intent classifier labelled this 'sleep', passed a coaching hint to the LLM, and the output guardrail checks the reply for banned phrases before you see it."*

7. Type: `"hi"`  
   ➜ Short, warm smalltalk reply. Say: *"Even casual messages route through the classifier and get a tighter token budget so the reply stays brief."*

---

### Minute 3 — Full Check-in & Pipeline X-ray (60 s)

8. Click **Full check-in**.
9. Click **Open camera** → **Capture**. Record a 4-second voice clip. Answer all 5 survey questions.
10. Click **Analyse**.  
    ➜ Shows result (e.g. "Stressed, score 0.68").  
    ➜ Scroll down inside the dialog to see the **Pipeline X-ray**:
    - Stage 1: 48×48 grayscale face crop
    - Stage 2: MFCC voice spectrogram
    - Stage 3: Per-model probability bars (Low / Medium / High for each model)
    - Stage 4: Fusion weights + combined score
    - Stage 5: Final label and confidence

    Say: *"This is the full pipeline made transparent — you can see exactly what each model thinks and how the final score is calculated."*

---

### Minute 4 — Adaptive Interventions & Journaling (60 s)

11. Click **Breathe** (or wait for the automatic nudge after two tense check-ins).  
    ➜ Shows the **Breathing Circle** — press **Start**.  
    - Orb expands for 4 s ("Breathe in") then contracts for 6 s ("Breathe out"), 3 cycles.
    - After finishing: feedback prompt appears. Click **Better**.

12. Click **Journal**.  
    - In box 1 type: `"I'm overwhelmed by my upcoming exam and not sleeping well"`  
    - In box 2 type: `"I think it's because I haven't started revising yet"`  
    - Click **Reflect**.  
    ➜ Shows trigger tags (e.g. **Exams**, **Sleep**) and a 2-sentence reflection.  
    - Click **Done** → feedback prompt. Click **Better**.

---

### Minute 5 — Progress Dashboard (60 s)

13. Click the **My Progress** tab.
14. Click **Load demo data** (adds 14 days of scores, 5 journal entries, 5 exercise logs).
15. Point out:
    - **Stress Trend chart** — SVG bar + line chart, colour-coded Calm / Neutral / Stressed.
    - **Top Stress Triggers** — Exams is the tallest bar because it appears most in journal entries.
    - **What Helps** — shows how many times each exercise was done and % "felt better".
16. Click **Clear data** (shows the button is there for privacy).

---

## 10 Likely Teacher Questions — Short Answers

**Q1. How does the stress score work?**  
Each of the three models (face, voice, survey) produces a score from 0 to 1. The app combines them using agreement-weighted fusion: a model that agrees with the others gets a higher weight. A combined score ≥ 0.5 is labelled "Stressed".

**Q2. Is any of my data stored on the server?**  
No. Camera frames are processed in memory and thrown away. Voice clips are written to a temporary file, decoded, then immediately deleted. Journal entries and stress history are stored only in your browser's `localStorage`, never sent to any server.

**Q3. How does the chatbot decide what to say?**  
First, a regex checks for crisis phrases. Then a fine-tuned DistilBERT model classifies the message into one of 19 intents. For safe intents it passes a short coaching hint to the LLM (Claude Haiku). The LLM's reply is then checked by an output guardrail; if it fails (too long, contains a list or banned phrase) it retries once. If that fails too, a calm canned fallback is shown.

**Q4. What if there is no internet or the LLM key is wrong?**  
The chatbot shows an intent-specific fallback reply (20 different ones). The exercises, journaling keyword fallback, and dashboard all work completely offline.

**Q5. How was the DistilBERT model trained?**  
It was fine-tuned on labelled student wellness conversations covering 19 intents (e.g. academic_work_stress, sleep, anxiety_panic, crisis_selfharm). The confidence threshold for routing is 0.35; below that, no hint is passed to the LLM.

**Q6. What prevents the chatbot from diagnosing someone?**  
Three independent mechanisms: (1) the system prompt explicitly bans naming disorders; (2) the output guardrail regex matches disorder names and retries; (3) the DistilBERT gate routes medical questions to a fixed refusal before the LLM is called at all.

**Q7. How does the adaptive intervention work?**  
The app counts how many elevated-stress readings (score ≥ 0.5) the user has had in the last 7 days using `localStorage`. First time: breathing. 2nd–3rd: choice of grounding, PMR, or journal. 4+: personalised tips from their top journal triggers and a gentle note about speaking to a counselor.

**Q8. What is the Pipeline X-ray for?**  
It makes the system transparent. After a full check-in you can see the exact 48×48 face crop, the MFCC voice spectrogram, each model's probability scores, the fusion weights, and the final result. It helps users understand — and trust — how the decision was made.

**Q9. Can the app replace a therapist?**  
No. It says this explicitly everywhere. It gives estimates, not diagnoses, and always recommends seeing a real professional for anything clinical. The crisis check immediately gives emergency numbers.

**Q10. What are the limitations of the models?**  
The facial model needs good lighting and a clear front-facing view. The audio model was trained on acted speech so it may not generalise to all accents. The survey model is based on ESM (Experience Sampling Method) data so it reflects self-reported feelings rather than physiological stress. All three are estimates.
