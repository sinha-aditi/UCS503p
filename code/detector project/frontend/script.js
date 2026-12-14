// ============================================================
// StressSense  —  script.js  v2.0
// Tasks: 2 (Adaptive Interventions), 3 (Journaling), 4 (Dashboard), 5 (X-ray)
// ============================================================

const API_BASE = "";
const CHECKIN_MS = 2 * 60 * 1000;
const ALERT_AVG  = 0.6;
const COOLDOWN_MS = 10 * 60 * 1000;

const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));

const QUESTIONS = {
  C2: "What activity are you currently engaged in?",
  C3: "Who are you currently with?",
  C4: "Do you feel under pressure right now?",
  C5: "Do you feel tired?",
  C6: "Do you feel energetic right now?"
};

let stream = null, timer = null;
let faceBlob = null, audioBlob = null;
let history = [], lastAlert = 0, latestScore = null;
let chat = [];

// ============================================================
// LOCALSTORAGE HELPERS
// ============================================================
const LS = {
  get: (k, def) => { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : def; } catch { return def; } },
  set: (k, v)  => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} }
};

function getStressLog()   { return LS.get("ss_stress_log",  []); }
function getExerciseLogs(){ return LS.get("ss_exercises",   []); }
function getJournalLog()  { return LS.get("ss_journal",     []); }

function logStressScore(score) {
  const log = getStressLog();
  log.push({ ts: Date.now(), score });
  LS.set("ss_stress_log", log.slice(-200));  // keep last 200
}

// Count how many *recent* (last 7 days) elevated stress readings
function recentElevatedCount() {
  const cutoff = Date.now() - 7 * 86400 * 1000;
  return getStressLog().filter(e => e.ts >= cutoff && e.score >= 0.5).length;
}

function logExercise(name, feedback) {
  const log = getExerciseLogs();
  log.push({ ts: Date.now(), name, feedback });
  LS.set("ss_exercises", log.slice(-500));
}

function logJournal(entry) {
  const log = getJournalLog();
  log.push({ ts: Date.now(), ...entry });
  LS.set("ss_journal", log.slice(-200));
}

// ============================================================
// SOUND
// ============================================================
let audioCtx = null;
function unlockAudio() {
  try {
    if (!audioCtx) audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    if (audioCtx.state === "suspended") audioCtx.resume();
  } catch(e) {}
}
document.addEventListener("click", unlockAudio);
function ping() {
  if (!audioCtx || !$("soundToggle").checked) return;
  const t = audioCtx.currentTime;
  [[880,0],[1318.5,.13]].forEach(([freq,d]) => {
    const o = audioCtx.createOscillator(), g = audioCtx.createGain();
    o.type = "sine"; o.frequency.value = freq;
    g.gain.setValueAtTime(0.0001, t+d);
    g.gain.exponentialRampToValueAtTime(0.18, t+d+.02);
    g.gain.exponentialRampToValueAtTime(0.0001, t+d+.5);
    o.connect(g); g.connect(audioCtx.destination);
    o.start(t+d); o.stop(t+d+.55);
  });
}

// ============================================================
// CHAT
// ============================================================
function addMsg(role, text, actions = []) {
  const m = document.createElement("div");
  m.className = "msg " + role;
  m.textContent = text;
  if (actions.length) {
    const row = document.createElement("div");
    row.className = "acts";
    actions.forEach(a => {
      const b = document.createElement("button");
      b.textContent = a.label;
      b.onclick = () => { row.remove(); a.fn(); };
      row.appendChild(b);
    });
    m.appendChild(row);
  }
  $("chatLog").appendChild(m);
  $("chatLog").scrollTop = $("chatLog").scrollHeight;
  return m;
}
const botSay = (t, a) => addMsg("bot", t, a);
function nudge(text, actions) {
  const m = addMsg("bot pop", text, actions);
  ping();
  return m;
}

async function send(text) {
  text = text.trim();
  if (!text) return;
  const past = chat.slice(-10);
  addMsg("me", text);
  chat.push({ role: "user", content: text });
  const typing = addMsg("bot typing", "…");
  try {
    const res = await fetch(`${API_BASE}/api/chat`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, stress_score: latestScore, history: past })
    });
    const data = await res.json();
    typing.remove();
    if (!res.ok) {
      chat.pop();
      botSay(typeof data.detail === "string" ? data.detail : "Something went wrong. Please try again.");
      return;
    }
    const reply = typeof data === "string" ? data : (data.response || data.reply || data.message || "");
    const intent = data.intent || "";

    // Show reply; for anxiety_panic also offer breathing button inline
    if (intent === "anxiety_panic") {
      botSay(reply, [{ label: "Try breathing exercise", fn: () => openIntervention("breathing") }]);
    } else {
      botSay(reply);
    }
    chat.push({ role: "assistant", content: reply });
  } catch(e) { typing.remove(); chat.pop(); botSay("I couldn't reach the server. Please try again."); }
}

$("chatForm").onsubmit = e => { e.preventDefault(); const v = $("chatInput").value; $("chatInput").value = ""; send(v); };
["I feel overwhelmed", "Help me sleep", "Exam stress", "Breathing exercise"].forEach(t => {
  const b = document.createElement("button");
  b.textContent = t; b.onclick = () => send(t);
  $("chips").appendChild(b);
});

// ============================================================
// MOOD INDICATOR
// ============================================================
const avg = a => a.reduce((x,y) => x+y, 0) / a.length;
function recordScore(s) {
  latestScore = s;
  history.push(s); history = history.slice(-5);
  logStressScore(s);
  const m = avg(history.slice(-3));
  const [cls, label] = m < 0.4 ? ["calm","Calm"] : m < 0.6 ? ["neutral","Neutral"] : ["tense","Tense"];
  $("moodDot").className = "dot " + cls;
  $("moodText").textContent = label;
  if (panelDashVisible) renderDashboard();
}

// ============================================================
// CAMERA + CHECK-INS
// ============================================================
async function startCamera() {
  if (stream) return true;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 } });
    $("video").srcObject = stream; $("video").hidden = false;
    await $("video").play();
    return true;
  } catch(e) { $("sideStatus").textContent = "Camera unavailable: " + e.message; stream = null; return false; }
}
function stopCamera() {
  if (stream) stream.getTracks().forEach(t => t.stop());
  stream = null; $("video").hidden = true;
}
function grabFrame(videoEl) {
  return new Promise(res => {
    if (!videoEl.videoWidth) return res(null);
    const c = document.createElement("canvas");
    c.width = videoEl.videoWidth; c.height = videoEl.videoHeight;
    c.getContext("2d").drawImage(videoEl, 0, 0);
    c.toBlob(res, "image/jpeg", 0.9);
  });
}
async function predict(fd) {
  const r = await fetch(`${API_BASE}/api/predict`, { method: "POST", body: fd });
  const d = await r.json();
  if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : JSON.stringify(d.detail));
  return d;
}

async function runCheckin(manual = false) {
  if (!stream || (document.hidden && !manual)) return;
  try {
    const blob = await grabFrame($("video"));
    if (!blob) return;
    const fd = new FormData(); fd.append("image", blob, "frame.jpg");
    const d = await predict(fd);
    recordScore(d.stress_score);
    $("sideStatus").textContent = "Last check-in: " + new Date().toLocaleTimeString([], { hour:"2-digit", minute:"2-digit" });
    if (manual) botSay(d.stress_score >= 0.6 ? "You look a little tense right now." : d.stress_score < 0.4 ? "You look fairly calm right now." : "Looks like a neutral moment.");

    const recent = history.slice(-3);
    if (!manual && recent.length === 3 && avg(recent) >= ALERT_AVG && Date.now() - lastAlert > COOLDOWN_MS) {
      lastAlert = Date.now();
      const count = recentElevatedCount();
      triggerAdaptiveIntervention(count, true);
    }
  } catch(e) { if (manual) botSay("The check-in didn't work: " + e.message); }
}

$("autoToggle").onchange = async e => {
  if (e.target.checked) {
    unlockAudio();
    if (!(await startCamera())) { e.target.checked = false; return; }
    botSay("Check-ins are on. I'll look in every couple of minutes, quietly.");
    setTimeout(runCheckin, 4000);
    timer = setInterval(runCheckin, CHECKIN_MS);
  } else {
    clearInterval(timer); stopCamera();
    $("sideStatus").textContent = "Check-ins are off.";
  }
};

$("checkNow").onclick = async () => {
  const wasOn = !!stream;
  if (!(await startCamera())) return;
  if (!wasOn) await sleep(1200);
  await runCheckin(true);
  if (!wasOn && !$("autoToggle").checked) stopCamera();
};

// ============================================================
// TASK 2 — ADAPTIVE STRESS INTERVENTIONS
// ============================================================

/**
 * Choose which intervention to offer based on how many times
 * the user has had elevated stress in the last 7 days.
 *   1st:          Breathing (1st occurrence)
 *   2nd–3rd:      Offer Grounding, PMR, or Journaling
 *   4+:           Personalized tips + Journal shortcut + counselor nudge
 */
function triggerAdaptiveIntervention(count, proactive = false) {
  const say = proactive ? nudge : botSay;
  if (count <= 1) {
    say(
      "I've noticed a few tense moments in a row. Want to try a short breathing exercise?",
      [{ label: "Start breathing", fn: () => openIntervention("breathing") },
       { label: "Not now", fn: () => {} }]
    );
  } else if (count <= 3) {
    say(
      "You've been under some pressure lately. Here are a few things that might help — pick one:",
      [
        { label: "5-4-3-2-1 Grounding",   fn: () => openIntervention("grounding") },
        { label: "Muscle Relaxation",      fn: () => openIntervention("pmr") },
        { label: "Guided Journal",         fn: openJournal },
        { label: "Not now",                fn: () => {} }
      ]
    );
  } else {
    // Build personalized tips from journal triggers
    const jLog   = getJournalLog();
    const tagCts = {};
    jLog.forEach(e => (e.triggers || []).forEach(t => { tagCts[t] = (tagCts[t] || 0) + 1; }));
    const topTags = Object.entries(tagCts).sort((a,b) => b[1]-a[1]).slice(0,2).map(e => e[0]);
    const tipLine = topTags.length
      ? `Your most common triggers are ${topTags.join(" and ")}. `
      : "";
    say(
      `${tipLine}You've had several tense periods recently. It may help to talk to a counselor or trusted person alongside any self-care.`,
      [
        { label: "Open Journal",         fn: openJournal },
        { label: "Breathing exercise",   fn: () => openIntervention("breathing") },
        { label: "Not now",              fn: () => {} }
      ]
    );
  }
}

function openIntervention(type) {
  if (type === "breathing")  openBreath();
  else if (type === "grounding") openGrounding();
  else if (type === "pmr")       openPMR();
}

// ---- Breathing Circle ----
let breathRunning = false, breathInterval = null, breathCycleCount = 0, breathPhase = "idle";
const BREATH_CYCLES = 3;

function openBreath() {
  document.body.classList.add("dim");
  $("breath").hidden = false;
  $("breathToggle").textContent = "Start";
  $("breathText").textContent = "Press Start when ready";
  $("breathCycle").textContent = "";
  $("breathOrb").className = "orb";
  breathRunning = false; breathCycleCount = 0;
  $("breathToggle").focus();
}
function closeBreath() {
  clearInterval(breathInterval);
  breathRunning = false;
  $("breath").hidden = true;
  document.body.classList.remove("dim");
  if (breathCycleCount >= BREATH_CYCLES) {
    botSay("Well done on finishing the breathing exercise. How do you feel now?");
    showFeedback("Breathing");
  }
}

$("breathToggle").onclick = () => {
  if (!breathRunning) {
    breathRunning = true; breathCycleCount = 0;
    $("breathToggle").textContent = "Stop";
    doBreathPhase("inhale");
  } else {
    clearInterval(breathInterval);
    breathRunning = false;
    $("breathToggle").textContent = "Start";
    $("breathText").textContent = "Paused — press Start to continue";
    $("breathOrb").className = "orb";
  }
};
$("breathClose").onclick = closeBreath;

function doBreathPhase(phase) {
  const orb = $("breathOrb");
  if (phase === "inhale") {
    $("breathText").textContent = "Breathe in…";
    orb.className = "orb inhale";
    breathInterval = setTimeout(() => doBreathPhase("exhale"), 4000);
  } else {
    $("breathText").textContent = "Breathe out…";
    orb.className = "orb exhale";
    breathInterval = setTimeout(() => {
      breathCycleCount++;
      $("breathCycle").textContent = `Cycle ${breathCycleCount} of ${BREATH_CYCLES}`;
      if (breathCycleCount >= BREATH_CYCLES) {
        $("breathText").textContent = "Done — well done.";
        orb.className = "orb";
        $("breathToggle").textContent = "Start again";
        breathRunning = false;
        setTimeout(closeBreath, 1800);
      } else {
        doBreathPhase("inhale");
      }
    }, 6000);
  }
}

// Side-panel breathe button
$("breatheBtn").onclick = openBreath;

// ---- 5-4-3-2-1 Grounding ----
const GROUND_STEPS = [
  { n: 5, sense: "see",   prompt: "Look around and name <strong>5 things you can see</strong> right now. Take your time." },
  { n: 4, sense: "touch", prompt: "Notice <strong>4 things you can touch</strong> — feel their texture. Rough, smooth, warm, cold?" },
  { n: 3, sense: "hear",  prompt: "Listen carefully. What are <strong>3 sounds you can hear</strong>, even faint ones?" },
  { n: 2, sense: "smell", prompt: "Breathe in gently. Can you notice <strong>2 smells</strong>? Fresh air, fabric, food?" },
  { n: 1, sense: "taste", prompt: "Notice <strong>1 thing you can taste</strong> right now. Take a sip of water if you have it." },
];
let groundIdx = 0;

function openGrounding() {
  document.body.classList.add("dim");
  groundIdx = 0;
  $("groundPanel").hidden = false;
  renderGroundStep();
  $("groundNext").focus();
}
function renderGroundStep() {
  const s = GROUND_STEPS[groundIdx];
  $("groundContent").innerHTML = `
    <div style="font-size:2rem;margin-bottom:.5rem">${s.n}</div>
    <div>${s.prompt}</div>
    <div class="note" style="margin-top:.8rem">When you're ready, tap Next.</div>`;
  $("groundNext").textContent = groundIdx < GROUND_STEPS.length - 1 ? "Next" : "Done";
}
$("groundNext").onclick = () => {
  if (groundIdx < GROUND_STEPS.length - 1) {
    groundIdx++;
    renderGroundStep();
  } else {
    closeGrounding(true);
  }
};
$("groundClose").onclick = () => closeGrounding(false);
function closeGrounding(completed) {
  $("groundPanel").hidden = true;
  document.body.classList.remove("dim");
  if (completed) {
    botSay("Grounding exercise complete — your senses are anchored back to the present. How do you feel?");
    showFeedback("Grounding");
  }
}

// ---- Progressive Muscle Relaxation ----
const PMR_STEPS = [
  { text: "Squeeze your hands into tight fists.", hold: 7, rest: 10 },
  { text: "Tense your shoulders — pull them up toward your ears.", hold: 7, rest: 10 },
  { text: "Tighten your face — scrunch your eyes and jaw.", hold: 5, rest: 8 },
  { text: "Tense your stomach muscles as if bracing for a punch.", hold: 7, rest: 10 },
  { text: "Curl your toes and tense your feet.", hold: 7, rest: 10 },
];
let pmrIdx = 0, pmrPhase = "hold", pmrTimer = null;

function openPMR() {
  document.body.classList.add("dim");
  pmrIdx = 0; pmrPhase = "hold";
  $("pmrPanel").hidden = false;
  runPMRStep();
}
function runPMRStep() {
  if (pmrIdx >= PMR_STEPS.length) {
    closePMR(true);
    return;
  }
  const s = PMR_STEPS[pmrIdx];
  if (pmrPhase === "hold") {
    $("pmrStep").textContent = `Step ${pmrIdx+1}/${PMR_STEPS.length}: ${s.text}`;
    animatePMRBar(s.hold, "#f0b27a", () => {
      $("pmrStep").textContent = "Now release — let your muscles completely relax.";
      pmrPhase = "rest";
      animatePMRBar(s.rest, "#9fd9b8", () => {
        pmrIdx++; pmrPhase = "hold"; runPMRStep();
      });
    });
  }
}
function animatePMRBar(seconds, color, cb) {
  const bar = $("pmrBar");
  bar.style.background = color;
  bar.style.width = "0%";
  const start = Date.now();
  const tick = () => {
    const elapsed = (Date.now() - start) / 1000;
    const pct = Math.min(elapsed / seconds * 100, 100);
    bar.style.width = pct + "%";
    $("pmrCounter").textContent = Math.ceil(seconds - elapsed) + "s";
    if (elapsed < seconds) { pmrTimer = requestAnimationFrame(tick); }
    else { cancelAnimationFrame(pmrTimer); cb(); }
  };
  pmrTimer = requestAnimationFrame(tick);
}
$("pmrClose").onclick = () => closePMR(false);
function closePMR(completed) {
  cancelAnimationFrame(pmrTimer);
  $("pmrPanel").hidden = true;
  document.body.classList.remove("dim");
  if (completed) {
    botSay("Progressive muscle relaxation complete. Your body should feel a little lighter now. How do you feel?");
    showFeedback("PMR");
  }
}

// ============================================================
// TASK 2 — EXERCISE FEEDBACK
// ============================================================
let _pendingFeedbackExercise = "";

function showFeedback(exerciseName) {
  _pendingFeedbackExercise = exerciseName;
  $("feedbackPrompt").hidden = false;
}

["fbBetter","fbSame","fbWorse"].forEach(id => {
  $(id).onclick = () => {
    const fb = id === "fbBetter" ? "Better" : id === "fbSame" ? "Same" : "Worse";
    logExercise(_pendingFeedbackExercise, fb);
    $("feedbackPrompt").hidden = true;
    if (fb === "Better") botSay("Glad that helped a little. Feel free to come back whenever you need it.");
    else if (fb === "Same") botSay("That's okay — sometimes it takes a few tries. You can try a different exercise anytime.");
    else botSay("I'm sorry it didn't help. Would you like to try something different, or just talk?");
    if (panelDashVisible) renderDashboard();
  };
});

// ============================================================
// TASK 3 — GUIDED AI JOURNALING
// ============================================================
function openJournal() {
  $("jBothering").value = "";
  $("jTrigger").value = "";
  $("journalResult").hidden = true;
  $("journalForm").hidden = false;
  document.body.classList.add("dim");
  $("journalDialog").showModal();
}

$("journalBtn").onclick = openJournal;
$("journalCancel").onclick = () => { $("journalDialog").close(); document.body.classList.remove("dim"); };
$("journalDialog").addEventListener("close", () => document.body.classList.remove("dim"));

$("journalForm").onsubmit = async e => {
  e.preventDefault();
  const bothering = $("jBothering").value.trim();
  const trigger   = $("jTrigger").value.trim();
  if (!bothering || !trigger) return;

  $("journalForm").hidden = true;
  $("journalResult").hidden = false;
  $("journalTriggerTags").innerHTML = `<span class="note">Analysing…</span>`;
  $("journalReflectionBox").textContent = "";

  const stressLabel = latestScore == null ? null : latestScore >= 0.6 ? "High" : latestScore >= 0.4 ? "Medium" : "Low";

  try {
    const res = await fetch(`${API_BASE}/api/journal/analyze`, {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ entry_bothering: bothering, entry_trigger: trigger, stress_level: stressLabel })
    });
    const data = await res.json();
    const triggers   = data.triggers   || ["Stress"];
    const reflection = data.reflection || "Thank you for writing this down. Noticing what's on your mind is a meaningful first step.";

    // Render tags
    $("journalTriggerTags").innerHTML = triggers.map(t => `<span class="trigger-tag">${t}</span>`).join("");
    // Render reflection
    $("journalReflectionBox").textContent = reflection;

    // Save to localStorage
    logJournal({ bothering, trigger, triggers, reflection, stressLabel });
    if (panelDashVisible) renderDashboard();
  } catch {
    $("journalTriggerTags").innerHTML = `<span class="trigger-tag">Stress</span>`;
    $("journalReflectionBox").textContent = "Thank you for writing this down. Noticing what's happening is already a step forward.";
    logJournal({ bothering, trigger, triggers: ["Stress"], reflection: "", stressLabel });
  }
};

$("journalDone").onclick = () => {
  $("journalDialog").close();
  document.body.classList.remove("dim");
  botSay("Journal entry saved. It's good to put feelings into words.");
  showFeedback("Journaling");
};

// ============================================================
// TASK 4 — DASHBOARD
// ============================================================
let panelDashVisible = false;

$("tabChat").onclick = () => { showTab("Chat"); };
$("tabDash").onclick = () => { showTab("Dash"); renderDashboard(); };

function showTab(which) {
  panelDashVisible = which === "Dash";
  $("panelChat").hidden = which !== "Chat";
  $("panelDash").hidden = which !== "Dash";
  $("tabChat").classList.toggle("active", which === "Chat");
  $("tabDash").classList.toggle("active", which === "Dash");
}

// Demo data
const DEMO_SCORES = [
  { ts: Date.now() - 13*86400e3, score: 0.3 },
  { ts: Date.now() - 12*86400e3, score: 0.4 },
  { ts: Date.now() - 11*86400e3, score: 0.65},
  { ts: Date.now() - 10*86400e3, score: 0.72},
  { ts: Date.now() -  9*86400e3, score: 0.68},
  { ts: Date.now() -  8*86400e3, score: 0.55},
  { ts: Date.now() -  7*86400e3, score: 0.42},
  { ts: Date.now() -  6*86400e3, score: 0.35},
  { ts: Date.now() -  5*86400e3, score: 0.60},
  { ts: Date.now() -  4*86400e3, score: 0.78},
  { ts: Date.now() -  3*86400e3, score: 0.70},
  { ts: Date.now() -  2*86400e3, score: 0.50},
  { ts: Date.now() -    86400e3, score: 0.44},
  { ts: Date.now(),              score: 0.38},
];
const DEMO_JOURNAL = [
  { ts: Date.now() - 10*86400e3, triggers: ["Exams","Sleep"],    reflection: "", stressLabel: "High"   },
  { ts: Date.now() -  8*86400e3, triggers: ["Exams","Workload"], reflection: "", stressLabel: "High"   },
  { ts: Date.now() -  5*86400e3, triggers: ["Exams"],            reflection: "", stressLabel: "Medium" },
  { ts: Date.now() -  3*86400e3, triggers: ["Sleep","Social"],   reflection: "", stressLabel: "Medium" },
  { ts: Date.now() -    86400e3, triggers: ["Workload"],         reflection: "", stressLabel: "Low"    },
];
const DEMO_EXERCISES = [
  { ts: Date.now() - 9*86400e3, name: "Breathing",  feedback: "Better" },
  { ts: Date.now() - 7*86400e3, name: "Grounding",  feedback: "Same"   },
  { ts: Date.now() - 4*86400e3, name: "Breathing",  feedback: "Better" },
  { ts: Date.now() - 2*86400e3, name: "PMR",        feedback: "Better" },
  { ts: Date.now() -   86400e3, name: "Journaling", feedback: "Better" },
];

$("demoDataBtn").onclick = () => {
  LS.set("ss_stress_log",  [...getStressLog(),  ...DEMO_SCORES]);
  LS.set("ss_journal",     [...getJournalLog(),  ...DEMO_JOURNAL]);
  LS.set("ss_exercises",   [...getExerciseLogs(),...DEMO_EXERCISES]);
  renderDashboard();
};
$("clearDataBtn").onclick = () => {
  if (!confirm("Clear all stored data? This cannot be undone.")) return;
  ["ss_stress_log","ss_journal","ss_exercises"].forEach(k => localStorage.removeItem(k));
  renderDashboard();
};

function renderDashboard() {
  renderTrendChart();
  renderTriggerChart();
  renderInterventions();
}

// --- Stress Trend SVG bar chart ---
function renderTrendChart() {
  const svg    = $("trendSvg");
  const W = 500, H = 120, PL = 8, PR = 8, PT = 8, PB = 24;
  const cW = W - PL - PR, cH = H - PT - PB;

  // Bucket scores by day (last 14 days)
  const buckets = {};
  const now = Date.now();
  for (let d = 13; d >= 0; d--) {
    const dayKey = Math.floor((now - d * 86400e3) / 86400e3);
    buckets[dayKey] = [];
  }
  getStressLog().forEach(e => {
    const dayKey = Math.floor(e.ts / 86400e3);
    if (buckets[dayKey] !== undefined) buckets[dayKey].push(e.score);
  });

  const days  = Object.keys(buckets).map(Number).sort();
  const vals  = days.map(d => buckets[d].length ? avg(buckets[d]) : null);
  const n     = days.length;
  const bw    = cW / n - 2;

  let bars = "", line = "", circles = "";
  const color = s => s < 0.4 ? "#8fe0b0" : s < 0.6 ? "#e8d98a" : "#f0b27a";

  vals.forEach((v, i) => {
    const x = PL + i * (cW / n) + (cW / n - bw) / 2;
    if (v === null) return;
    const barH = Math.max(4, v * cH);
    const y    = PT + cH - barH;
    bars += `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${barH.toFixed(1)}" rx="3" fill="${color(v)}" opacity=".85"/>`;

    // Line chart overlay
    const cx = x + bw / 2, cy = PT + cH - v * cH;
    if (i === 0 || vals[i - 1] === null) line += `M${cx.toFixed(1)},${cy.toFixed(1)}`;
    else line += ` L${cx.toFixed(1)},${cy.toFixed(1)}`;
    circles += `<circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="3" fill="${color(v)}"/>`;

    // Label every 7th day
    if (i % 7 === 0 || i === n - 1) {
      const label = new Date(days[i] * 86400e3).toLocaleDateString([], { month:"short", day:"numeric" });
      bars += `<text x="${(x+bw/2).toFixed(1)}" y="${(H-5).toFixed(1)}" text-anchor="middle" font-size="9" fill="#c5d6cb">${label}</text>`;
    }
  });

  svg.innerHTML = `
    <rect width="${W}" height="${H}" fill="none"/>
    ${bars}
    <path d="${line}" fill="none" stroke="rgba(255,255,255,.35)" stroke-width="1.5"/>
    ${circles}`;
}

// --- Trigger frequency bars ---
function renderTriggerChart() {
  const jLog   = getJournalLog();
  const tagCts = {};
  jLog.forEach(e => (e.triggers || []).forEach(t => { tagCts[t] = (tagCts[t] || 0) + 1; }));
  const sorted = Object.entries(tagCts).sort((a,b) => b[1]-a[1]).slice(0, 7);
  const max    = sorted.length ? sorted[0][1] : 1;
  const el     = $("triggerChart");
  $("triggerEmpty").hidden = sorted.length > 0;

  el.innerHTML = sorted.map(([tag, cnt]) => `
    <div class="trig-row">
      <div class="trig-name">${tag}</div>
      <div class="trig-track"><div class="trig-fill" style="width:${(cnt/max*100).toFixed(1)}%"></div></div>
      <div class="trig-count">${cnt}</div>
    </div>`).join("");
}

// --- Intervention stats ---
function renderInterventions() {
  const logs   = getExerciseLogs();
  const names  = ["Breathing","Grounding","PMR","Journaling"];
  const stats  = {};
  names.forEach(n => { stats[n] = { total: 0, better: 0 }; });
  logs.forEach(e => {
    if (stats[e.name]) {
      stats[e.name].total++;
      if (e.feedback === "Better") stats[e.name].better++;
    }
  });
  const el = $("interventionStats");
  $("intervEmpty").hidden = logs.length > 0;
  el.innerHTML = names.map(n => {
    const { total, better } = stats[n];
    const pct = total ? Math.round(better / total * 100) : 0;
    return `<div class="interv-card">
      <div class="ic-name">${n}</div>
      <div class="ic-count">${total}</div>
      <div class="ic-pct">${total ? pct + "% felt better" : "—"}</div>
    </div>`;
  }).join("");
}

// ============================================================
// FULL CHECK-IN DIALOG  (unchanged from original + X-ray)
// ============================================================
const dlg = $("fullDialog");
const setBadge = (id, text, done) => { const b = $(id); b.textContent = text; b.classList.toggle("done", !!done); };

async function buildSurvey() {
  try {
    const options = await (await fetch(`${API_BASE}/api/survey-options`)).json();
    Object.entries(QUESTIONS).forEach(([key, label]) => {
      const row = document.createElement("div");
      row.className = "q";
      row.innerHTML = `<label for="${key}">${label}</label><select id="${key}"><option value="">-</option>
        ${(options[key] || []).map(o => `<option>${o}</option>`).join("")}</select>`;
      $("survey").appendChild(row);
    });
  } catch(e) { $("survey").textContent = "Survey unavailable."; }
}
buildSurvey();

function readSurvey() {
  const out = {};
  for (const k of Object.keys(QUESTIONS)) {
    const el = $(k);
    if (!el || !el.value) return null;
    out[k] = el.value;
  }
  return out;
}
$("survey").addEventListener("change", () => {
  const n = Object.keys(QUESTIONS).filter(k => $(k) && $(k).value).length;
  setBadge("surveyBadge", `${n} of 5`, n === 5);
});

dlg.querySelectorAll(".part").forEach(p => p.addEventListener("click", () => {
  dlg.querySelectorAll(".part").forEach(x => x.classList.remove("active")); p.classList.add("active");
}));

$("fullBtn").onclick = () => {
  $("fullError").textContent = "";
  $("xraySection").hidden = true;
  unlockAudio();
  dlg.showModal();
  document.body.classList.add("dim");
};
$("fullCancel").onclick = () => dlg.close();
dlg.addEventListener("close", () => {
  document.body.classList.remove("dim");
  $("fullVideo").hidden = true;
  if (!$("autoToggle").checked) stopCamera();
});

$("faceCamBtn").onclick = async () => {
  if (!(await startCamera())) { $("fullError").textContent = "Camera unavailable."; return; }
  $("fullVideo").srcObject = stream; await $("fullVideo").play();
  $("fullVideo").hidden = false; $("facePreview").hidden = true;
  $("faceSnapBtn").disabled = false; $("faceCamBtn").textContent = "Retake";
  faceBlob = null; setBadge("faceBadge", "Not captured", false);
};
$("faceSnapBtn").onclick = async () => {
  const blob = await grabFrame($("fullVideo"));
  if (!blob) { $("fullError").textContent = "Camera isn't ready yet."; return; }
  faceBlob = blob;
  $("facePreview").src = URL.createObjectURL(blob);
  $("facePreview").hidden = false; $("fullVideo").hidden = true; $("faceSnapBtn").disabled = true;
  setBadge("faceBadge", "Captured", true);
};

$("recBtn").onclick = async () => {
  try {
    const mic = await navigator.mediaDevices.getUserMedia({ audio: true });
    const rec = new MediaRecorder(mic), chunks = [];
    rec.ondataavailable = e => chunks.push(e.data);
    rec.onstop = () => {
      mic.getTracks().forEach(t => t.stop());
      audioBlob = new Blob(chunks, { type: rec.mimeType });
      setBadge("voiceBadge", "Recorded", true); $("recBtn").disabled = false; $("recBtn").textContent = "Record again";
    };
    rec.start(); $("recBtn").disabled = true; setBadge("voiceBadge", "Recording… speak now", false);
    setTimeout(() => rec.stop(), 4000);
  } catch(e) { setBadge("voiceBadge", "Mic blocked", false); }
};

// ============================================================
// TASK 5 — PIPELINE X-RAY (after full check-in Analyse)
// ============================================================
$("fullRun").onclick = async () => {
  $("fullError").textContent = "";
  const fd = new FormData();
  const survey = readSurvey();
  if (faceBlob)  fd.append("image",       faceBlob,  "frame.jpg");
  if (audioBlob) fd.append("audio",       audioBlob, "voice.webm");
  if (survey)    fd.append("survey_data", JSON.stringify(survey));
  fd.append("debug", "1");   // request X-ray

  if (!faceBlob && !audioBlob && !survey) {
    $("fullError").textContent = "Complete at least one section.";
    return;
  }
  $("fullRun").disabled = true;
  try {
    const d = await predict(fd);
    recordScore(d.stress_score);
    const parts = Object.entries(d.modality_breakdown || {}).map(
      ([k, v]) => `${k}: ${v.pred_class} (${Math.round(v.confidence * 100)}%)`
    );
    botSay(`Result: ${d.stress_level} (score ${d.stress_score.toFixed(2)}, confidence ${Math.round(d.confidence * 100)}%)\n${parts.join("  |  ")}`);
    if (d.stress_level === "Stressed") offerBreathing("That sounds like a lot. Would a short breathing exercise help?");
    else botSay("Glad you're doing okay. I'm here if anything's on your mind.");

    // Render X-ray
    if (d.debug) renderXray(d);

    faceBlob = audioBlob = null;
    setBadge("faceBadge", "Not captured", false); setBadge("voiceBadge", "Not recorded", false);
    $("facePreview").hidden = true; $("faceCamBtn").textContent = "Open camera"; $("recBtn").textContent = "Record";
  } catch(e) { $("fullError").textContent = e.message; }
  $("fullRun").disabled = false;
};

function renderXray(d) {
  const dbg = d.debug;
  const breakdown = d.modality_breakdown || {};
  const stages = [];

  // Stage 1: Face crop
  if (dbg.face_crop_b64) {
    stages.push(`
      <div class="xray-stage">
        <h4>Stage 1 — Face Detection & Crop</h4>
        <img src="data:image/png;base64,${dbg.face_crop_b64}" alt="48×48 grayscale face crop" style="max-width:96px">
        <p>Your face was cropped using Haar Cascade and resized to 48×48 grayscale — the exact format the facial CNN expects.</p>
      </div>`);
  }

  // Stage 2: Audio spectrogram
  if (dbg.audio_spectrogram_b64) {
    stages.push(`
      <div class="xray-stage">
        <h4>Stage 2 — Voice MFCC Spectrogram</h4>
        <img src="data:image/png;base64,${dbg.audio_spectrogram_b64}" alt="MFCC spectrogram">
        <p>Your 4-second voice clip was converted into 40 MFCC features over 100 time steps — a compact fingerprint of how your voice sounds.</p>
      </div>`);
  }

  // Stage 3: Per-model probability bars
  const perModelHtml = Object.entries(dbg.per_model_probs || {}).map(([mod, probs]) => `
    <div style="margin-bottom:.6rem">
      <div style="font-size:.82rem;font-weight:600;text-transform:capitalize;margin-bottom:.3rem">${mod}</div>
      ${["Low","Medium","High"].map(lv => {
        const val = probs[lv] || 0;
        const pct = (val * 100).toFixed(0);
        return `<div class="prob-row">
          <div class="prob-label">${lv}</div>
          <div class="prob-track"><div class="prob-fill" style="width:${pct}%"></div></div>
          <div class="prob-val">${pct}%</div>
        </div>`;
      }).join("")}
    </div>`).join("");

  if (perModelHtml) {
    stages.push(`
      <div class="xray-stage">
        <h4>Stage 3 — Per-Model Stress Scores</h4>
        ${perModelHtml}
        <p>Each model independently scores the stress level. The facial model uses facial expressions; the audio model uses voice tone; the survey model uses your answers.</p>
      </div>`);
  }

  // Stage 4: Fusion weights
  const fusion = dbg.fusion || {};
  if (fusion.weights) {
    const wRows = Object.entries(fusion.weights).map(([m, w]) =>
      `<div class="prob-row"><div class="prob-label">${m}</div><div class="prob-track"><div class="prob-fill" style="width:${(w*100).toFixed(0)}%"></div></div><div class="prob-val">${(w*100).toFixed(0)}%</div></div>`
    ).join("");
    stages.push(`
      <div class="xray-stage">
        <h4>Stage 4 — Agreement-Weighted Fusion</h4>
        ${wRows}
        <p>Models that agree with each other get more weight. The combined score is <strong>${(fusion.fused_score * 100).toFixed(0)}%</strong>.</p>
      </div>`);
  }

  // Stage 5: Final label
  stages.push(`
    <div class="xray-stage">
      <h4>Stage 5 — Final Result</h4>
      <div style="font-size:1.4rem;font-weight:700;color:var(--accent);margin:.4rem 0">${dbg.label}</div>
      <div class="note">Confidence: ${((dbg.confidence || 0) * 100).toFixed(0)}%</div>
      <p>A score of 0.5 or above is labelled Stressed. These models give estimates, not medical diagnoses.</p>
    </div>`);

  $("xrayStages").innerHTML = stages.join("");
  $("xraySection").hidden = false;
}

function offerBreathing(text, proactive = false) {
  const actions = [{ label: "Start breathing", fn: openBreath }, { label: "Not now", fn: () => {} }];
  proactive ? nudge(text, actions) : botSay(text, actions);
}

// ============================================================
// SCENE SWITCHER
// ============================================================
let sceneIdx = 0;
$("sceneBtn").onclick = () => {
  sceneIdx = (sceneIdx + 1) % 3;
  const s = $("scene"); s.className = "scene"; void s.offsetWidth; s.classList.add("s" + sceneIdx);
};

// ============================================================
// BOOT MESSAGE
// ============================================================
botSay("Hi, I'm here to help you unwind. Tell me what's on your mind, or turn on gentle check-ins and I'll keep an eye out.");

// === UI ENHANCEMENTS: PAST JOURNALS ===
(() => {
  const esc = s => { const d = document.createElement('div'); d.textContent = String(s || ''); return d.innerHTML; };

  function formatDate(ts) {
    if (!ts) return "Saved entry";
    try {
      return new Date(ts).toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
    } catch { return "Saved entry"; }
  }

  function renderEntriesInto(container, emptyEl) {
    if (!container) return;
    const raw = getJournalLog();
    const entries = raw.map((item, idx) => ({ item, idx })).reverse();
    if (emptyEl) emptyEl.hidden = entries.length > 0;

    if (!entries.length) {
      container.innerHTML = emptyEl ? "" : `<div class="j-empty">No past journal entries yet.<br>Write your first reflection under <strong>New Entry</strong>, or click <strong>Load demo data</strong> in My Progress.</div>`;
      return;
    }

    container.innerHTML = entries.map(({ item, idx }) => {
      const tags = Array.isArray(item.triggers) ? item.triggers : [];
      const mainText = item.bothering || item.text || item.entry || item.note || "";
      const trigText = typeof item.trigger === "string" ? item.trigger.trim() : "";
      const reflText = item.reflection || "";
      const stress = item.stressLabel || item.stress || "";
      return `
        <article class="j-entry">
          <div class="j-entry-head">
            <span class="j-date">${esc(formatDate(item.ts))}</span>
            <div class="j-meta">
              ${stress ? `<span class="j-stress">${esc(stress)}</span>` : ""}
              <button type="button" class="j-del" data-jdel="${idx}" title="Delete entry" aria-label="Delete entry">×</button>
            </div>
          </div>
          ${tags.length ? `<div class="trigger-tag-row">${tags.map(t => `<span class="trigger-tag">${esc(t)}</span>`).join("")}</div>` : ""}
          ${mainText ? `<p class="j-text">${esc(mainText)}</p>` : ""}
          ${trigText ? `<p class="j-sub"><strong>Trigger:</strong> ${esc(trigText)}</p>` : ""}
          ${reflText ? `<div class="reflection-box">${esc(reflText)}</div>` : ""}
        </article>`;
    }).join("");

    container.querySelectorAll("[data-jdel]").forEach(btn => {
      btn.onclick = () => {
        const i = Number(btn.getAttribute("data-jdel"));
        const list = getJournalLog();
        if (i >= 0 && i < list.length) {
          list.splice(i, 1);
          LS.set("ss_journal", list);
          syncJournalUI();
          if (typeof renderDashboard === "function") renderDashboard();
        }
      };
    });
  }

  function setJournalMode(mode) {
    const isHist = mode === "history";
    const tabW = $("jTabWrite"), tabH = $("jTabHistory");
    const form = $("journalForm"), res = $("journalResult"), hist = $("journalHistory"), note = $("journalPrivacyNote");
    if (tabW) tabW.classList.toggle("active", !isHist);
    if (tabH) tabH.classList.toggle("active", isHist);
    if (hist) hist.hidden = !isHist;
    if (note) note.hidden = isHist;
    if (isHist) {
      if (form) form.hidden = true;
      if (res) res.hidden = true;
      renderEntriesInto(hist);
    } else {
      if (form) form.hidden = false;
      if (res) res.hidden = true;
    }
  }

  function syncJournalUI() {
    const count = getJournalLog().length;
    if ($("jCountBadge")) $("jCountBadge").textContent = count;
    if ($("sideJournalCount")) $("sideJournalCount").textContent = count;
    renderEntriesInto($("dashJournalList"), $("dashJournalEmpty"));
    if ($("journalHistory") && !$("journalHistory").hidden) {
      renderEntriesInto($("journalHistory"));
    }
  }

  if ($("jTabWrite")) $("jTabWrite").onclick = () => setJournalMode("write");
  if ($("jTabHistory")) $("jTabHistory").onclick = () => { syncJournalUI(); setJournalMode("history"); };

  if ($("journalBtn")) {
    $("journalBtn").addEventListener("click", () => { syncJournalUI(); setJournalMode("write"); });
  }
  if ($("pastJournalsBtn")) {
    $("pastJournalsBtn").onclick = () => { openJournal(); syncJournalUI(); setJournalMode("history"); };
  }
  if ($("dashNewJournalBtn")) {
    $("dashNewJournalBtn").onclick = () => { openJournal(); syncJournalUI(); setJournalMode("write"); };
  }

  ["tabDash", "demoDataBtn", "clearDataBtn", "journalDone"].forEach(id => {
    if ($(id)) $(id).addEventListener("click", () => setTimeout(syncJournalUI, 50));
  });
  if ($("journalDialog")) {
    $("journalDialog").addEventListener("close", () => { setJournalMode("write"); setTimeout(syncJournalUI, 50); });
  }
  if ($("journalReflectionBox")) {
    new MutationObserver(() => syncJournalUI()).observe($("journalReflectionBox"), { childList: true, characterData: true, subtree: true });
  }

  syncJournalUI();
})();

// === SIDEBAR EXERCISES & DEMO HIGH STRESS ===
(() => {
  if ($("groundBtn")) $("groundBtn").onclick = () => openGrounding();
  if ($("pmrBtn")) $("pmrBtn").onclick = () => openPMR();

  if ($("demoStressBtn")) {
    let demoStep = 0;
    $("demoStressBtn").onclick = () => {
      demoStep = (demoStep % 3) + 1;
      const simulatedScore = 0.84;
      if (typeof unlockAudio === "function") unlockAudio();
      if (typeof recordScore === "function") recordScore(simulatedScore);
      if (typeof logStressScore === "function") logStressScore(simulatedScore);
      if ($("soundToggle") && $("soundToggle").checked && typeof ping === "function") ping();
      if ($("sideStatus")) {
        $("sideStatus").textContent = "Demo mode: simulated High Stress (0.84) — escalation level " + demoStep;
      }
      if (typeof triggerAdaptiveIntervention === "function") {
        const count = demoStep === 1 ? 1 : (demoStep === 2 ? 2 : 4);
        triggerAdaptiveIntervention(count, true);
      }
    };
  }
})();
