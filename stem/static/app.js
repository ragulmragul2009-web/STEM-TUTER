/* STEM+ Netflix-Style Copilot Controller: Fast Speech Barge-In + Instant MCQs + Handwriting Playground */

if (typeof mermaid !== "undefined") {
  mermaid.initialize({ startOnLoad: false, theme: "dark" });
}

const state = {
  course: "ALL",
  language: "Tanglish",
  emotionalStyle: "balanced",
  autoSpeak: true,
  bargeInEnabled: true,
  attachments: [],
  sessionId: "main_study",
  settings: {},
  profile: { name: "Doctor", course: "ALL", year: "2nd Year", focus_subjects: [], mcq_answered: 0, mcq_correct: 0 },
  catalog: [],
  specializations: {},
  activeSubject: "",
  isSpeaking: false,
};

const BG_MAP = {
  ALL: "/static/backgrounds/bg_hero.svg",
  BDS: "/static/backgrounds/bg_bds.svg",
  BPT: "/static/backgrounds/bg_bpt.svg",
  MBBS: "/static/backgrounds/bg_mbbs.svg",
};

const EMOTION_LABELS = {
  friendly: "😊 Friendly",
  teaching: "🩺 Teaching",
  playful_angry: "😤 Playful Strict",
  caring: "💛 Caring",
  proud: "🎉 Proud",
  focused: "🧠 Deep Focus",
  worried: "😟 Gentle",
};

const audioPlayer = document.getElementById("stem-audio-player");
const avatarEl = document.getElementById("stem-avatar");
const emotionBadge = document.getElementById("emotion-badge");
const keyBanner = document.getElementById("key-banner");
const bgImgEl = document.getElementById("nf-bg-img");

// ---------- Fast Background Rotation ----------
const bgCycle = [BG_MAP.ALL, BG_MAP.MBBS, BG_MAP.BDS, BG_MAP.BPT];
let bgIdx = 0;
setInterval(() => {
  if (state.course === "ALL") {
    bgIdx = (bgIdx + 1) % bgCycle.length;
    bgImgEl.src = bgCycle[bgIdx];
  }
}, 9000);

function updateBackgroundForCourse(course) {
  bgImgEl.src = BG_MAP[course] || BG_MAP.ALL;
}

// ---------- Exact Speech State Machine (Instant /api/tts-stream Female Voice + Safe Barge-In) ----------
let speechQueue = [];
let speechQueueActive = false;
let speechEpoch = 0;
let speechStartedAt = 0;

function setSpeaking(flag) {
  state.isSpeaking = flag;
  if (flag) speechStartedAt = performance.now();
  avatarEl.classList.toggle("speaking", flag);
  fetch("/api/pet-command", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ speaking: flag }),
  }).catch(() => {});
}

function stopAllSpeech() {
  speechEpoch++;
  speechQueue = [];
  speechQueueActive = false;
  try {
    audioPlayer.pause();
    audioPlayer.currentTime = 0;
    audioPlayer.removeAttribute("src");
  } catch {}
  try {
    window.speechSynthesis?.cancel();
  } catch {}
  setSpeaking(false);
}
window.stopAllSpeech = stopAllSpeech;

function pickFemaleBrowserVoice(text) {
  const voices = window.speechSynthesis?.getVoices() || [];
  const hasTamil = /[\u0B80-\u0BFF]/.test(text);
  const isMale = (v) => /\b(david|mark|george|ravi|hemant|valluvar|male)\b/i.test(v.name);
  const femaleList = voices.filter((v) => !isMale(v));
  return (
    femaleList.find((v) => (hasTamil ? v.lang.startsWith("ta") : /female|zira|heera|neerja|pallavi|aria|jenny|samantha/i.test(v.name))) ||
    femaleList.find((v) => v.lang.startsWith("en-IN")) ||
    femaleList[0] ||
    voices[0]
  );
}

function sanitizeSpeechText(text) {
  return String(text || "")
    .replace(/\p{Extended_Pictographic}/gu, " ")
    .replace(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g, "")
    .replace(/[#*`•→📌🩺💎]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function speakChunkBrowser(text, epoch) {
  return new Promise((resolve) => {
    const clean = sanitizeSpeechText(text);
    if (!clean || !window.speechSynthesis || epoch !== speechEpoch) return resolve();
    setTimeout(() => {
      if (epoch !== speechEpoch) return resolve();
      const utt = new SpeechSynthesisUtterance(clean);
      const chosen = pickFemaleBrowserVoice(clean);
      if (chosen) utt.voice = chosen;
      utt.pitch = 1.15;
      utt.rate = 1.0;
      utt.onend = () => resolve();
      utt.onerror = () => resolve();
      window.speechSynthesis.speak(utt);
    }, 35);
  });
}

async function speakChunkStream(text, epoch, _rate = 1.0, emotion = "friendly") {
  const clean = sanitizeSpeechText(text);
  if (!clean || epoch !== speechEpoch) return;
  const chosenVoice = state.settings.voice || "en-IN-NeerjaExpressiveNeural";
  try {
    const res = await fetch("/api/tts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: clean, emotion, voice: chosenVoice }),
    });
    if (res.ok) {
      const data = await res.json();
      if (epoch !== speechEpoch) return;
      if (data.audio_url) {
        audioPlayer.src = data.audio_url + "?t=" + Date.now();
        audioPlayer.playbackRate = 1.0;
        const ok = await new Promise((resolve) => {
          audioPlayer.onended = () => resolve(true);
          audioPlayer.onerror = () => resolve(false);
          audioPlayer.play().catch(() => resolve(false));
        });
        if (ok || epoch !== speechEpoch) return;
      }
    }
  } catch {}
  try {
    if (epoch !== speechEpoch) return;
    const streamUrl = `/api/tts-stream?text=${encodeURIComponent(clean.slice(0, 800))}&emotion=${encodeURIComponent(emotion)}&voice=${encodeURIComponent(chosenVoice)}`;
    audioPlayer.src = streamUrl;
    const okStream = await new Promise((resolve) => {
      audioPlayer.onended = () => resolve(true);
      audioPlayer.onerror = () => resolve(false);
      audioPlayer.play().catch(() => resolve(false));
    });
    if (okStream || epoch !== speechEpoch) return;
  } catch {}
  await speakChunkBrowser(clean, epoch);
}

async function processSpeechQueue(epoch) {
  if (speechQueueActive) return;
  speechQueueActive = true;
  setSpeaking(true);
  while (speechQueue.length > 0 && epoch === speechEpoch) {
    const nextChunk = speechQueue.shift();
    await speakChunkStream(nextChunk, epoch);
  }
  if (epoch === speechEpoch) {
    speechQueueActive = false;
    setSpeaking(false);
  }
}

function enqueueSpeechText(chunk) {
  if (!state.autoSpeak || !chunk) return;
  speakText(chunk, "friendly");
}

async function speakText(text, emotion = "friendly") {
  stopAllSpeech();
  const myEpoch = speechEpoch;
  setSpeaking(true);
  await speakChunkStream(text, myEpoch, 1.0, emotion);
  if (myEpoch === speechEpoch) setSpeaking(false);
}
window.speakText = speakText;

// Continuous Mic Barge-In Monitor: Stops STEM immediately when USER speaks (ignores speaker echo!)
let bargeCtx = null, bargeAnalyser = null, bargeStream = null, bargeData = null, bargeHits = 0;
async function ensureBargeInMonitor() {
  if (!state.bargeInEnabled || bargeCtx) return;
  try {
    bargeStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });
    bargeCtx = new (window.AudioContext || window.webkitAudioContext)();
    const src = bargeCtx.createMediaStreamSource(bargeStream);
    bargeAnalyser = bargeCtx.createAnalyser();
    bargeAnalyser.fftSize = 512;
    src.connect(bargeAnalyser);
    bargeData = new Float32Array(bargeAnalyser.fftSize);

    const loop = () => {
      if (!state.bargeInEnabled || !bargeAnalyser) return;
      if (state.isSpeaking && performance.now() - speechStartedAt > 450) {
        bargeAnalyser.getFloatTimeDomainData(bargeData);
        let sum = 0;
        for (let i = 0; i < bargeData.length; i++) sum += bargeData[i] * bargeData[i];
        const rms = Math.sqrt(sum / bargeData.length);
        if (rms > 0.16) {
          bargeHits++;
          if (bargeHits >= 5) {
            bargeHits = 0;
            stopAllSpeech(); // Immediately stop when user speaks!
          }
        } else {
          bargeHits = 0;
        }
      } else {
        bargeHits = 0;
      }
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  } catch {}
}

document.getElementById("btn-stop-speak").onclick = stopAllSpeech;
const btnBarge = document.getElementById("btn-barge-toggle");
btnBarge.onclick = () => {
  state.bargeInEnabled = !state.bargeInEnabled;
  btnBarge.textContent = state.bargeInEnabled ? "🛡️ Auto-Stop Voice: ON" : "🛡️ Auto-Stop Voice: OFF";
  if (state.bargeInEnabled) ensureBargeInMonitor();
};

function syncEffectiveLanguage(lang) {
  if (!lang) return;
  state.language = lang;
  const sel = document.getElementById("language-select");
  if (sel) sel.value = lang;
}

function showAuthGate(open = true) {
  const gate = document.getElementById("auth-gate");
  if (gate) gate.classList.toggle("open", open);
}

// ---------- Init, Profile & Netflix Home ----------
async function loadAppState() {
  const res = await fetch("/api/state");
  const data = await res.json();
  state.settings = data.settings || {};
  state.profile = data.profile || state.profile;
  state.catalog = data.catalog || [];
  state.specializations = data.specializations || {};
  state.course = state.profile.course || state.settings.default_course || "ALL";
  state.language = state.settings.default_language || "Tanglish";
  state.autoSpeak = state.settings.auto_speak !== false;

  if (data.auth_lock_enabled && !data.authenticated) {
    showAuthGate(true);
  } else {
    showAuthGate(false);
  }
  if (window.updateSecurityUI && data.security) {
    window.updateSecurityUI(data.security);
  }
  if (window.setupGoogleSignInButton && data.google_client_id) {
    window.setupGoogleSignInButton(data.google_client_id);
  }
  if (window.initFirebaseClient && data.security?.firebase_config?.apiKey) {
    window.initFirebaseClient(data.security.firebase_config);
  }

  keyBanner.classList.toggle("show", !data.api_key_configured);
  document.getElementById("set-model").value = state.settings.model || "gemini-3.5-flash-lite";
  document.getElementById("set-autospeak").checked = state.autoSpeak;
  const gCidEl = document.getElementById("set-google-cid");
  if (gCidEl) gCidEl.value = data.google_client_id || "";
  const lockChk = document.getElementById("set-auth-lock");
  if (lockChk) lockChk.checked = data.auth_lock_enabled !== false;
  document.getElementById("language-select").value = state.language;
  document.getElementById("quiz-course-filter").value = state.course;

  const voiceSel = document.getElementById("set-voice");
  const quickVoiceSel = document.getElementById("voice-quick-select");
  voiceSel.innerHTML = "";
  (data.voices || []).forEach((v) => {
    const opt = document.createElement("option");
    opt.value = v.id;
    opt.textContent = v.label;
    if (v.id === state.settings.voice) opt.selected = true;
    voiceSel.appendChild(opt);
  });
  if (quickVoiceSel && state.settings.voice) {
    quickVoiceSel.value = state.settings.voice;
  }

  renderProfileUI();
  renderSpecializationBars();
  renderNetflixRows();
  updateBackgroundForCourse(state.course);
  loadInstantMcqs(state.course, "");
};

function renderSpecializationBars() {
  document.querySelectorAll("#course-spec-bar .spec-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.course === state.course);
    b.onclick = () => {
      state.course = b.dataset.course;
      state.activeSubject = "";
      document.getElementById("quiz-course-filter").value = state.course;
      renderSpecializationBars();
      renderNetflixRows(globalSearch.value);
      updateBackgroundForCourse(state.course);
      loadInstantMcqs(state.course, "");
    };
  });

  const subBar = document.getElementById("subject-spec-bar");
  const subs = state.specializations[state.course] || [];
  if (!subs.length) {
    subBar.style.display = "none";
    subBar.innerHTML = "";
    return;
  }
  subBar.style.display = "flex";
  subBar.innerHTML = "";
  subs.forEach((s, idx) => {
    const btn = document.createElement("button");
    const isAll = idx === 0;
    const active = (isAll && !state.activeSubject) || state.activeSubject === s;
    btn.className = `spec-pill sub ${active ? "active" : ""}`;
    btn.textContent = s;
    btn.onclick = () => {
      state.activeSubject = isAll ? "" : s;
      renderSpecializationBars();
      renderNetflixRows(globalSearch.value);
      loadInstantMcqs(state.course, state.activeSubject);
    };
    subBar.appendChild(btn);
  });
}

function renderProfileUI() {
  const p = state.profile;
  const pct = p.mcq_answered ? Math.round((p.mcq_correct / p.mcq_answered) * 100) : 0;
  document.getElementById("profile-label").textContent = `${p.name} • ${p.course}`;
  document.getElementById("hero-title").textContent = `Welcome back, ${p.name}!`;
  document.getElementById("stat-course").textContent = p.course;
  document.getElementById("stat-year").textContent = p.year || "Student";
  document.getElementById("stat-score").textContent = `${p.mcq_correct || 0} / ${p.mcq_answered || 0} (${pct}%)`;

  document.getElementById("prof-name").value = p.name || "";
  document.getElementById("prof-course").value = p.course || "ALL";
  document.getElementById("prof-year").value = p.year || "2nd Year";
  document.getElementById("prof-focus").value = (p.focus_subjects || []).join(", ");
}

function makeCatalogCard(item) {
  const card = document.createElement("div");
  card.className = "nf-card";
  card.tabIndex = 0;
  const bg = item.color || "linear-gradient(135deg,#0f766e,#0e1d36)";
  const badge = item.badge || item.tag || "High-Yield";
  card.innerHTML = `
    <div class="nf-poster" style="background:${bg};">
      <div class="nf-poster-top">
        <span class="nf-n-badge">${escapeHtml(item.course)}</span>
        <span class="nf-match">${escapeHtml(badge)}</span>
      </div>
      <div style="font-size:11px;font-weight:700;color:#e2e8f0;">${escapeHtml(item.subject || item.tag)}</div>
    </div>
    <div class="nf-card-body">
      <div>
        <div class="nf-card-title">${escapeHtml(item.title)}</div>
        <div class="nf-card-sub">${escapeHtml(item.subtitle)}</div>
      </div>
      <div class="nf-card-actions">
        <button class="nf-mini-btn" data-act="mcq">⚡ MCQs</button>
        <button class="nf-mini-btn" data-act="teach">👩‍🏫 Teach</button>
        <button class="nf-mini-btn" data-act="visual">🎨 Visual</button>
      </div>
    </div>`;
  card.querySelector('[data-act="mcq"]').onclick = (e) => {
    e.stopPropagation();
    document.getElementById("quiz-topic").value = item.title;
    document.getElementById("quiz-course-filter").value = item.course === "LIVE" ? state.course : item.course;
    switchTab("tab-quiz");
    loadInstantMcqs(item.course === "LIVE" ? state.course : item.course, item.subject || item.title);
  };
  card.querySelector('[data-act="teach"]').onclick = (e) => {
    e.stopPropagation();
    if (window.startTeacherLesson) window.startTeacherLesson(item.title);
    else quickAsk(`Teach me '${item.title}' (${item.course}) visually and simply with exam pearls.`);
  };
  card.querySelector('[data-act="visual"]').onclick = (e) => {
    e.stopPropagation();
    switchTab("tab-visual");
    document.getElementById("vis-topic").value = item.title;
    document.getElementById("btn-gen-visual").click();
  };
  card.onclick = () => {
    if (item.onOpen) item.onOpen();
    else card.querySelector('[data-act="mcq"]').click();
  };
  return card;
}

function renderNetflixRows(filterText = "") {
  const q = filterText.trim().toLowerCase();
  const sub = (state.activeSubject || "").toLowerCase();
  const rowInstant = document.getElementById("row-instant-mcqs");
  const rowPers = document.getElementById("row-personalized");
  const rowAll = document.getElementById("row-all-courses");
  rowInstant.innerHTML = "";
  rowPers.innerHTML = "";
  rowAll.innerHTML = "";

  const matches = (item) => {
    const qOk = !q || item.title.toLowerCase().includes(q) || item.subtitle.toLowerCase().includes(q) || (item.subject || "").toLowerCase().includes(q) || item.course.toLowerCase().includes(q);
    const sOk = !sub || (item.subject || "").toLowerCase().includes(sub);
    return qOk && sOk;
  };

  const filtered = state.catalog.filter(matches);
  const courseFiltered = filtered.filter((item) => state.course === "ALL" || item.course === state.course);
  courseFiltered.slice(0, 6).forEach((item) => {
    rowInstant.appendChild(makeCatalogCard({ ...item, badge: "⚡ Instant MCQ" }));
  });

  const studyModes = [
    {
      course: state.course === "ALL" ? "COPILOT" : state.course,
      badge: "👩‍🏫 Classroom",
      subject: "Live Write & Speak",
      title: "Teacher Board Classroom",
      subtitle: "Chalkboard-ல எழுதி, சிரிச்சுகிட்டே சொல்லித் தரும் டீச்சர்!",
      color: "linear-gradient(135deg,#065f46,#0f172a)",
      onOpen: () => switchTab("tab-teacher-board"),
    },
    {
      course: state.course === "ALL" ? "ATLAS" : state.course,
      badge: "🎨 SVG + AI",
      subject: "Visual Concept Lab",
      title: "Visual Anatomy Diagrams",
      subtitle: "Labeled Vector Diagrams + Flowcharts — Instant-ஆ உருவாகும்!",
      color: "linear-gradient(135deg,#0284c7,#0f172a)",
      onOpen: () => switchTab("tab-visual"),
    },
    {
      course: state.course === "ALL" ? "CLINICAL" : state.course,
      badge: "🩺 Viva Ready",
      subject: "Bedside Scenarios",
      title: "Clinical Case Simulator",
      subtitle: "Real patient cases, Diagnosis & PG/University Viva Pearls!",
      color: "linear-gradient(135deg,#991b1b,#0f172a)",
      onOpen: () => { switchTab("tab-cases"); loadClinicalCase(); },
    },
    {
      course: state.course === "ALL" ? "LIBRARY" : state.course,
      badge: "📚 Textbooks",
      subject: "Curated Books & Imp Qs",
      title: "Medical Textbook Finder",
      subtitle: "BD Chaurasia, Guyton, Wheeler, Magee + 10-Mark Exam Qs!",
      color: "linear-gradient(135deg,#6d28d9,#0f172a)",
      onOpen: () => switchTab("tab-book"),
    },
  ];
  studyModes.forEach((m) => rowPers.appendChild(makeCatalogCard(m)));

  filtered.forEach((item) => {
    rowAll.appendChild(makeCatalogCard({ ...item, badge: item.tag || "Masterclass" }));
  });
}

// ---------- Instant Search (<1ms Catalog + Live Instant MCQs + Parallel Web Search) ----------
const globalSearch = document.getElementById("global-search");
const searchLiveRes = document.getElementById("search-live-results");

globalSearch.addEventListener("input", () => {
  const q = globalSearch.value;
  switchTab("tab-home");
  renderNetflixRows(q);
  if (q.trim().length >= 2) {
    fetch(`/api/mcqs/instant?course=${encodeURIComponent(state.course)}&q=${encodeURIComponent(q)}&limit=3`)
      .then((r) => r.json())
      .then((d) => {
        if (!d.questions?.length) { searchLiveRes.style.display = "none"; return; }
        searchLiveRes.style.display = "block";
        searchLiveRes.innerHTML = `<div class="nf-row-title"><span>⚡ Instant Matching MCQs for "${escapeHtml(q)}"</span></div>`;
        renderQuizBlock(searchLiveRes, { topic: `Instant Match: ${q}`, questions: d.questions });
      });
  } else {
    searchLiveRes.style.display = "none";
  }
});

globalSearch.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && globalSearch.value.trim()) {
    switchTab("tab-visual");
    document.getElementById("vis-topic").value = globalSearch.value.trim();
    document.getElementById("btn-web-search").click();
  }
});

// ---------- Profile & Settings Modals ----------
document.getElementById("btn-profile").onclick = () => document.getElementById("profile-modal").classList.add("open");
document.getElementById("btn-save-profile").onclick = async () => {
  const payload = {
    name: document.getElementById("prof-name").value.trim() || "Doctor",
    course: document.getElementById("prof-course").value,
    year: document.getElementById("prof-year").value,
    focus_subjects: document.getElementById("prof-focus").value.split(",").map((s) => s.trim()).filter(Boolean),
  };
  const res = await fetch("/api/profile", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  const data = await res.json();
  state.profile = data.profile;
  state.course = state.profile.course;
  document.getElementById("profile-modal").classList.remove("open");
  renderProfileUI();
  renderSpecializationBars();
  renderNetflixRows();
  updateBackgroundForCourse(state.course);
  loadInstantMcqs(state.course, "");
};

function renderSpecializationBars() {
  document.querySelectorAll("#course-spec-bar .spec-pill").forEach((b) => {
    b.classList.toggle("active", b.dataset.course === state.course);
    b.onclick = () => {
      state.course = b.dataset.course;
      state.activeSubject = "";
      document.getElementById("quiz-course-filter").value = state.course;
      renderSpecializationBars();
      renderNetflixRows(globalSearch.value);
      updateBackgroundForCourse(state.course);
      loadInstantMcqs(state.course, "");
    };
  });

  const subBar = document.getElementById("subject-spec-bar");
  const subs = state.specializations[state.course] || [];
  if (!subs.length) {
    subBar.style.display = "none";
    subBar.innerHTML = "";
    return;
  }
  subBar.style.display = "flex";
  subBar.innerHTML = "";
  subs.forEach((s, idx) => {
    const btn = document.createElement("button");
    const isAll = idx === 0;
    const active = (isAll && !state.activeSubject) || state.activeSubject === s;
    btn.className = `spec-pill sub ${active ? "active" : ""}`;
    btn.textContent = s;
    btn.onclick = () => {
      state.activeSubject = isAll ? "" : s;
      renderSpecializationBars();
      renderNetflixRows(globalSearch.value);
      loadInstantMcqs(state.course, state.activeSubject);
    };
    subBar.appendChild(btn);
  });
};

const settingsModal = document.getElementById("settings-modal");
document.getElementById("btn-settings").onclick = () => settingsModal.classList.add("open");
document.getElementById("btn-close-settings").onclick = () => settingsModal.classList.remove("open");
document.getElementById("btn-save-settings").onclick = async () => {
  const payload = {
    api_key: document.getElementById("set-api-key").value.trim() || null,
    google_client_id: document.getElementById("set-google-cid")?.value.trim() ?? null,
    auth_lock_enabled: document.getElementById("set-auth-lock")?.checked ?? true,
    model: document.getElementById("set-model").value,
    voice: document.getElementById("set-voice").value,
    auto_speak: document.getElementById("set-autospeak").checked,
    default_language: state.language,
  };
  await fetch("/api/settings", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
  state.autoSpeak = payload.auto_speak;
  document.getElementById("set-api-key").value = "";
  settingsModal.classList.remove("open");
  loadAppState();
};

// ---------- Auto Device Screen Adaptation Indicator (Mobile / Tablet / Laptop / TV) ----------
(function initDeviceLayoutIndicator() {
  const badge = document.getElementById("device-layout-badge");
  function updateDeviceBadge() {
    if (!badge) return;
    const w = window.innerWidth;
    if (w <= 640) badge.textContent = "📱 Mobile View";
    else if (w <= 1024) badge.textContent = "📲 Tablet View";
    else if (w <= 1600) badge.textContent = "💻 Laptop View";
    else badge.textContent = "📺 TV / 4K View";
  }
  updateDeviceBadge();
  window.addEventListener("resize", updateDeviceBadge);
})();

document.getElementById("language-select").onchange = (e) => (state.language = e.target.value);

const quickVoiceEl = document.getElementById("voice-quick-select");
if (quickVoiceEl) {
  quickVoiceEl.onchange = async () => {
    const v = quickVoiceEl.value;
    state.settings.voice = v;
    document.getElementById("set-voice").value = v;
    await fetch("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ voice: v }),
    });
    speakText("ஹாய்! நான் உங்க STEM, இப்போ இந்த புதிய பெண் குரல் எப்படி இருக்குன்னு கேட்டுப் பாருங்க!", "friendly");
  };
}
const btnTestVoice = document.getElementById("btn-test-voice");
if (btnTestVoice) {
  btnTestVoice.onclick = () => {
    speakText("ஹாய்! நான் உங்க STEM, BDS BPT MBBS எதுவானாலும் சிரிச்சுக்கிட்டே ஈஸியா சொல்லித் தருவேன்!", "friendly");
  };
}

// ---------- Navigation & Pet ----------
function switchTab(tabId) {
  document.querySelectorAll(".nav-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabId));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === tabId));
}
window.switchTab = switchTab;

document.querySelectorAll(".nav-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchTab(btn.dataset.tab));
});

const browserPetOverlay = document.getElementById("browser-pet-overlay");
const browserPetBtn = document.getElementById("browser-pet-btn");
function setBrowserPetMode(minimized) {
  if (window.pywebview?.api) return;
  document.querySelector(".main-area").style.display = minimized ? "none" : "flex";
  document.querySelector(".nf-navbar").style.display = minimized ? "none" : "flex";
  browserPetOverlay.style.display = minimized ? "flex" : "none";
}
if (browserPetBtn) browserPetBtn.onclick = () => setBrowserPetMode(false);
document.getElementById("btn-to-pet").onclick = () => {
  if (window.pywebview?.api) window.pywebview.api.minimize_to_pet();
  else setBrowserPetMode(true);
};

// ---------- Instant & Fast MCQs ----------
function openInstantMcqs() {
  switchTab("tab-quiz");
  loadInstantMcqs(state.course, document.getElementById("quiz-topic").value);
}
window.openInstantMcqs = openInstantMcqs;

async function loadInstantMcqs(course, topic) {
  const out = document.getElementById("quiz-results");
  const res = await fetch(`/api/mcqs/instant?course=${encodeURIComponent(course)}&q=${encodeURIComponent(topic || "")}&limit=8`);
  const data = await res.json();
  out.innerHTML = "";
  renderQuizBlock(out, {
    topic: topic ? `${course} • ${topic}` : `${course} High-Yield Instant Bank`,
    questions: data.questions || [],
  });
}

document.getElementById("btn-instant-mcq").onclick = () => {
  const c = document.getElementById("quiz-course-filter").value;
  const t = document.getElementById("quiz-topic").value;
  loadInstantMcqs(c, t);
};

document.getElementById("btn-gen-quiz").onclick = async (e) => {
  const btn = e.target;
  const out = document.getElementById("quiz-results");
  const topic = document.getElementById("quiz-topic").value || "Head and Neck Anatomy";
  const course = document.getElementById("quiz-course-filter").value;
  const count = document.getElementById("quiz-count").value || "5";

  btn.disabled = true;
  btn.textContent = "Generating Fast...";
  const fd = new FormData();
  fd.append("topic", topic);
  fd.append("course", course);
  fd.append("count", count);
  fd.append("language", state.language);
  try {
    const res = await fetch("/api/quiz-fast", { method: "POST", body: fd });
    const data = await res.json();
    out.innerHTML = "";
    for (const qz of data.quizzes || []) renderQuizBlock(out, qz);
    if (state.autoSpeak && data.reply) enqueueSpeechText(data.reply);
  } finally {
    btn.disabled = false;
    btn.textContent = "🤖 Generate Fresh AI MCQs (Fast)";
  }
};

function renderQuizBlock(container, quiz) {
  const qBox = document.createElement("div");
  qBox.className = "quiz-box";
  qBox.innerHTML = `<div style="font-weight:700;color:#38bdf8;margin-bottom:8px;">⚡ ${escapeHtml(quiz.topic)} (${(quiz.questions || []).length} Qs)</div>`;
  (quiz.questions || []).forEach((q, idx) => {
    const qDiv = document.createElement("div");
    qDiv.className = "quiz-q";
    qDiv.innerHTML = `<div style="font-weight:600;margin-bottom:6px;">Q${idx + 1}. ${escapeHtml(q.question)}</div>`;
    const expDiv = document.createElement("div");
    expDiv.className = "quiz-exp";
    expDiv.innerHTML = `<strong>Explanation:</strong> ${escapeHtml(q.explanation)}${q.high_yield_pearl ? `<br/><strong>💎 Pearl:</strong> ${escapeHtml(q.high_yield_pearl)}` : ""}`;

    (q.options || []).forEach((optText, optIdx) => {
      const btn = document.createElement("button");
      btn.className = "quiz-opt";
      btn.textContent = `${String.fromCharCode(65 + optIdx)}. ${optText}`;
      btn.onclick = () => {
        qDiv.querySelectorAll(".quiz-opt").forEach((b, i) => {
          b.disabled = true;
          if (i === q.correct_index) b.classList.add("correct");
        });
        const isCorrect = optIdx === q.correct_index;
        if (!isCorrect) btn.classList.add("wrong");
        expDiv.style.display = "block";

        // Update personalized stats live
        state.profile.mcq_answered = (state.profile.mcq_answered || 0) + 1;
        if (isCorrect) state.profile.mcq_correct = (state.profile.mcq_correct || 0) + 1;
        renderProfileUI();
        fetch("/api/profile", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mcq_answered: state.profile.mcq_answered, mcq_correct: state.profile.mcq_correct }),
        }).catch(() => {});
      };
      qDiv.appendChild(btn);
    });
    qDiv.appendChild(expDiv);
    qBox.appendChild(qDiv);
  });
  container.appendChild(qBox);
}

// ---------- Rich Block Helpers ----------
function escapeHtml(str) {
  return String(str || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}
function formatSimpleMarkdown(text) {
  return escapeHtml(text).replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>").replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\n/g, "<br/>");
}

let mermaidCounter = 0;
async function renderStemRichBlocks(container, data) {
  for (const d of data.diagrams || []) {
    const box = document.createElement("div");
    box.className = "diagram-box";
    const id = `mmd_${++mermaidCounter}`;
    const svgHtml = d.visual_svg ? `<div class="visual-svg-wrap">${d.visual_svg}</div>` : "";
    const mmdHtml = d.mermaid_code && typeof mermaid !== "undefined" ? `<div class="mermaid" id="${id}">${escapeHtml(d.mermaid_code)}</div>` : "";
    box.innerHTML = `<div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px;margin-bottom:8px;">
        <span style="font-weight:800;font-size:15px;color:#2dd4bf;">🎨 ${escapeHtml(d.title)}</span>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          ${d.visual_svg ? `<button class="speak-mini" data-act="dl-svg">💾 Download SVG</button><button class="speak-mini" data-act="send-pg">✍️ Practice Board</button>` : ""}
        </div>
      </div>
      ${svgHtml}
      ${mmdHtml}
      <ul style="margin:8px 0 0;padding-left:18px;font-size:13px;color:#cbd5e1;">${(d.key_points || []).map((p) => `<li>${escapeHtml(p)}</li>`).join("")}</ul>`;
    if (d.visual_svg) {
      box.querySelector('[data-act="dl-svg"]')?.addEventListener("click", () => {
        const blob = new Blob([d.visual_svg], { type: "image/svg+xml" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${(d.title || "stem-diagram").replace(/[^a-z0-9]/gi, "_")}.svg`;
        a.click();
      });
      box.querySelector('[data-act="send-pg"]')?.addEventListener("click", () => {
        const img = new Image();
        img.onload = () => {
          switchTab("tab-playground");
          const pgCanvas = document.getElementById("pg-draw-canvas");
          const pgCtx = pgCanvas?.getContext("2d");
          if (pgCanvas && pgCtx) {
            pgCtx.drawImage(img, 24, 40, Math.min(pgCanvas.width - 48, 760), 400);
          }
        };
        img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(d.visual_svg);
      });
    }
    container.appendChild(box);
    if (d.mermaid_code && typeof mermaid !== "undefined") {
      try {
        await mermaid.run({ nodes: [document.getElementById(id)] });
      } catch {
        const el = document.getElementById(id);
        if (el) el.style.display = "none";
      }
    }
  }
  for (const img of data.images || []) {
    if (!img.image_url) continue;
    const wrap = document.createElement("div");
    wrap.className = "diagram-box";
    wrap.innerHTML = `<div style="font-weight:700;color:#38bdf8;">🖼️ ${escapeHtml(img.prompt)}</div><img class="gen-img" src="${img.image_url}" />`;
    container.appendChild(wrap);
  }
  for (const fcSet of data.flashcards || []) {
    const wrap = document.createElement("div");
    wrap.className = "quiz-box";
    wrap.innerHTML = `<div style="font-weight:700;color:#5eead4;margin-bottom:6px;">🃏 Flashcards: ${escapeHtml(fcSet.topic)}</div>`;
    const grid = document.createElement("div");
    grid.className = "flashcards-grid";
    (fcSet.cards || []).forEach((c) => {
      const card = document.createElement("div");
      card.className = "flashcard";
      let flipped = false;
      const draw = () => {
        card.innerHTML = `<div class="fc-tag">${flipped ? "💡 ANSWER" : "❓ QUESTION"}</div><div style="font-size:13px;margin-top:6px;">${escapeHtml(flipped ? c.back : c.front)}</div>`;
      };
      draw();
      card.onclick = () => { flipped = !flipped; draw(); };
      grid.appendChild(card);
    });
    wrap.appendChild(grid);
    container.appendChild(wrap);
  }
  for (const quiz of data.quizzes || []) renderQuizBlock(container, quiz);
  for (const imp of data.important_questions || []) {
    const box = document.createElement("div");
    box.className = "quiz-box";
    const mk = (t, a) => a?.length ? `<div style="margin-top:8px;"><strong style="color:#fbbf24;">${t}</strong><ul style="margin:4px 0;padding-left:18px;">${a.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul></div>` : "";
    box.innerHTML = `<div style="font-weight:700;color:#fbbf24;">⭐ Important Questions: ${escapeHtml(imp.topic)}</div>
      ${mk("📝 Long Essays", imp.long_essays)}${mk("📄 Short Notes", imp.short_notes)}${mk("⚡ 2-Marks", imp.two_marks)}${mk("🎤 Viva", imp.viva_questions)}${mk("🧠 Mnemonics", imp.mnemonics)}`;
    container.appendChild(box);
  }
  if (data.books && (data.books.curated_books?.length || data.books.open_library?.length)) {
    const bWrap = document.createElement("div");
    bWrap.className = "book-card-grid";
    (data.books.curated_books || []).forEach((b) => {
      const bc = document.createElement("div");
      bc.className = "book-card";
      bc.innerHTML = `<div><div style="font-size:10.5px;color:#2dd4bf;font-weight:800;">${escapeHtml(b.course)} • ${escapeHtml(b.subject)}</div>
        <div style="font-size:15px;font-weight:700;margin:4px 0;">📖 ${escapeHtml(b.title)}</div>
        <div style="font-size:12px;color:#cbd5e1;">by ${escapeHtml(b.author)}</div>
        <div style="font-size:12px;color:#94a3b8;margin-top:4px;">${escapeHtml(b.focus)}</div></div>
        <div style="display:flex;gap:6px;flex-wrap:wrap;">
          <button class="nf-mini-btn" onclick="quickAsk('Teach key chapters and exam pearls from ${escapeHtml(b.title.replace(/'/g, ''))}')">💬 Teach Book</button>
          <button class="nf-mini-btn" onclick="document.getElementById('imp-topic').value='${escapeHtml(b.subject)}';document.getElementById('btn-gen-imp').click();">⭐ Imp Qs</button>
        </div>`;
      bWrap.appendChild(bc);
    });
    (data.books.open_library || []).forEach((ob) => {
      const bc = document.createElement("div");
      bc.className = "book-card";
      bc.innerHTML = `<div><div style="font-size:10.5px;color:#38bdf8;font-weight:800;">OPEN LIBRARY ${escapeHtml(ob.year || "")}</div>
        <div style="font-size:14.5px;font-weight:700;margin:4px 0;">📚 ${escapeHtml(ob.title)}</div>
        <div style="font-size:12px;color:#cbd5e1;">${escapeHtml(ob.author)}</div></div>
        ${ob.url ? `<a class="source-link" href="${ob.url}" target="_blank">🔗 View / Read on OpenLibrary</a>` : ""}`;
      bWrap.appendChild(bc);
    });
    container.appendChild(bWrap);
  }
  if (data.sources?.length) {
    const sDiv = document.createElement("div");
    sDiv.className = "sources-list";
    data.sources.slice(0, 8).forEach((s) => {
      if (!s.url) return;
      const a = document.createElement("a");
      a.className = "source-link";
      a.href = s.url;
      a.target = "_blank";
      a.textContent = `🔗 ${s.title || s.url}`;
      sDiv.appendChild(a);
    });
    container.appendChild(sDiv);
  }
}

// ---------- Fast Streaming Chat + Immediate Typed-Answer Speech ----------
const chatBox = document.getElementById("chat-messages");
const chatInput = document.getElementById("chat-input");
const fileInput = document.getElementById("chat-file-input");
const chipsEl = document.getElementById("attach-chips");

document.getElementById("btn-attach").onclick = () => fileInput.click();
fileInput.onchange = () => {
  for (const f of fileInput.files) state.attachments.push(f);
  fileInput.value = "";
  renderChips();
};

function renderChips() {
  chipsEl.innerHTML = "";
  state.attachments.forEach((f, i) => {
    const chip = document.createElement("span");
    chip.className = "chip";
    chip.innerHTML = `📎 ${escapeHtml(f.name)} <button>×</button>`;
    chip.querySelector("button").onclick = () => { state.attachments.splice(i, 1); renderChips(); };
    chipsEl.appendChild(chip);
  });
}

function quickAsk(prompt) {
  switchTab("tab-chat");
  sendChat(prompt);
}
window.quickAsk = quickAsk;

async function sendChat(customMessage = null) {
  const text = customMessage !== null ? customMessage : chatInput.value.trim();
  const files = [...state.attachments];
  if (!text && !files.length) return;

  stopAllSpeech(); // Stop any prior speech when user sends new prompt
  ensureBargeInMonitor(); // Ensure mic barge-in monitor is ready

  if (customMessage === null) {
    chatInput.value = "";
    state.attachments = [];
    renderChips();
  }

  const userDiv = document.createElement("div");
  userDiv.className = "msg user";
  userDiv.innerHTML = formatSimpleMarkdown(text || "(Attachment)");
  chatBox.appendChild(userDiv);

  const div = document.createElement("div");
  div.className = "msg stem";
  const meta = document.createElement("div");
  meta.className = "msg-meta";
  meta.innerHTML = `<span>🩺 STEM+ • ⚡ Responding...</span>`;
  const body = document.createElement("div");
  body.textContent = "⏳...";
  div.appendChild(meta);
  div.appendChild(body);
  chatBox.appendChild(div);
  chatBox.scrollTop = chatBox.scrollHeight;

  const btn = document.getElementById("btn-send");
  btn.disabled = true;

  const fd = new FormData();
  fd.append("message", text);
  fd.append("course", state.course);
  fd.append("language", state.language);
  fd.append("emotional_style", state.emotionalStyle);
  fd.append("session_id", state.sessionId);
  fd.append("auto_speak", String(state.autoSpeak));
  files.forEach((f) => fd.append("files", f));

  try {
    const res = await fetch("/api/chat-stream", { method: "POST", body: fd });
    if (res.status === 401) {
      showAuthGate(true);
      throw new Error("Please log in to continue.");
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let streamedText = "";
    let spokenBuffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split("\n\n");
      buffer = lines.pop() || "";

      for (const block of lines) {
        if (!block.startsWith("data: ")) continue;
        const evt = JSON.parse(block.slice(6));
        if (evt.type === "delta" && evt.text) {
          streamedText += evt.text;
          body.innerHTML = formatSimpleMarkdown(streamedText);
          chatBox.scrollTop = chatBox.scrollHeight;
        } else if (evt.type === "done" && evt.result) {
          const data = evt.result;
          if (data.effective_language) syncEffectiveLanguage(data.effective_language);
          const emo = data.emotion || "teaching";
          meta.innerHTML = `<span>🩺 STEM+ • ${EMOTION_LABELS[emo] || "🩺 Teaching"}</span>`;
          const spkBtn = document.createElement("button");
          spkBtn.className = "speak-mini";
          spkBtn.textContent = "🔊 Listen";
          spkBtn.onclick = () => speakText(data.reply || streamedText, emo);
          meta.appendChild(spkBtn);
          if (data.reply) body.innerHTML = formatSimpleMarkdown(data.reply);
          await renderStemRichBlocks(div, data);
          if ((data.reply || streamedText) && window.writeHandwritingOnBoard) {
            window.writeHandwritingOnBoard(data.reply || streamedText);
          }
          chatBox.scrollTop = chatBox.scrollHeight;
          if (state.autoSpeak && (data.reply || streamedText)) {
            speakText(data.reply || streamedText, emo);
          }
        }
      }
    }
  } catch (err) {
    body.textContent = `Error: ${err}`;
  } finally {
    btn.disabled = false;
  }
}

document.getElementById("btn-send").onclick = () => sendChat();
chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
});

// ---------- Voice Typing & Voice Message (Stops STEM Immediately When User Starts Speaking!) ----------
const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
const btnVoiceType = document.getElementById("btn-voice-type");
let vtRecorder = null, vtChunks = [], vtRec = null, vtActive = false;

btnVoiceType.onclick = async () => {
  stopAllSpeech(); // Stop STEM immediately when user starts speaking!
  if (vtActive) {
    vtActive = false;
    btnVoiceType.classList.remove("recording");
    btnVoiceType.textContent = "🎤 Voice Type";
    try { vtRec?.stop(); } catch {}
    if (vtRecorder && vtRecorder.state === "recording") vtRecorder.stop();
    return;
  }
  vtActive = true;
  btnVoiceType.classList.add("recording");
  btnVoiceType.textContent = "⏹️ Stop";

  let gotWebSpeech = false;
  if (SpeechRec) {
    try {
      vtRec = new SpeechRec();
      vtRec.lang = state.language === "English" ? "en-IN" : "ta-IN";
      vtRec.interimResults = true;
      const baseVal = chatInput.value ? chatInput.value + " " : "";
      vtRec.onresult = (e) => {
        stopAllSpeech();
        gotWebSpeech = true;
        let t = "";
        for (let i = 0; i < e.results.length; i++) t += e.results[i][0].transcript;
        chatInput.value = baseVal + t;
      };
      vtRec.start();
    } catch {}
  }

  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    vtChunks = [];
    vtRecorder = new MediaRecorder(stream);
    vtRecorder.ondataavailable = (e) => vtChunks.push(e.data);
    vtRecorder.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      if (gotWebSpeech && chatInput.value.trim()) return;
      const blob = new Blob(vtChunks, { type: "audio/webm" });
      if (blob.size < 800) return;
      const fd = new FormData();
      fd.append("audio", new File([blob], "vt.webm", { type: "audio/webm" }));
      fd.append("language", state.language);
      const res = await fetch("/api/transcribe", { method: "POST", body: fd });
      const data = await res.json();
      if (data.ok && data.text) chatInput.value = (chatInput.value ? chatInput.value + " " : "") + data.text;
    };
    vtRecorder.start();
  } catch {
    vtActive = false;
    btnVoiceType.classList.remove("recording");
    btnVoiceType.textContent = "🎤 Voice Type";
  }
};

let msgRecorder = null, msgChunks = [];
const btnRecord = document.getElementById("btn-voice-record");
btnRecord.onclick = async () => {
  stopAllSpeech();
  if (msgRecorder && msgRecorder.state === "recording") {
    msgRecorder.stop();
    btnRecord.classList.remove("recording");
    btnRecord.textContent = "🔴 Voice Msg";
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    msgChunks = [];
    msgRecorder = new MediaRecorder(stream);
    msgRecorder.ondataavailable = (e) => msgChunks.push(e.data);
    msgRecorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      const blob = new Blob(msgChunks, { type: "audio/webm" });
      state.attachments.push(new File([blob], "voice_question.webm", { type: "audio/webm" }));
      renderChips();
      sendChat("Listen to my voice message and teach me warmly.");
    };
    msgRecorder.start();
    btnRecord.classList.add("recording");
    btnRecord.textContent = "⏹️ Send Voice";
  } catch (err) {
    alert("Mic error: " + err.message);
  }
};

// ---------- Live Talk ----------
const btnTopLive = document.getElementById("btn-top-live");
const btnLiveToggle = document.getElementById("btn-live-toggle");
const copilotOrb = document.getElementById("copilot-orb");
const liveSub = document.getElementById("live-status-sub");
const liveMeter = document.getElementById("live-meter-fill");
const liveTransBox = document.getElementById("live-transcript-box");
const liveArtifacts = document.getElementById("live-artifacts");
const liveTextInput = document.getElementById("live-text-input");
let liveClient = null;

async function toggleGeminiLive() {
  stopAllSpeech();
  switchTab("tab-live");
  if (liveClient && liveClient.active) { liveClient.stop(); return; }
  liveTransBox.innerHTML = `<div style="color:#7dd3fc;">🔌 Starting Ultra-Fast Live Voice...</div>`;
  liveArtifacts.innerHTML = "";
  liveClient = new StemLiveClient({
    onStatus: (s) => {
      const live = s === "live";
      btnTopLive.classList.toggle("active", live);
      btnTopLive.textContent = live ? "🔴 End Live" : "🎙️ Live";
      btnLiveToggle.textContent = live ? "🔴 End Live Talk" : "🎙️ Start Live Talk";
      if (live) liveSub.textContent = "🟢 Live! Speak naturally — replies right when you pause!";
      if (!live && s === "stopped") {
        copilotOrb.classList.remove("live-speaking");
        copilotOrb.style.transform = "scale(1)";
        liveMeter.style.width = "0%";
        liveSub.textContent = "Live Talk stopped. Click Start to talk again!";
      }
    },
    onLiveStateText: (msg) => { liveSub.textContent = msg; },
    onMicLevel: (rms) => {
      liveMeter.style.width = `${Math.min(100, Math.round(rms * 140))}%`;
      if (!copilotOrb.classList.contains("live-speaking")) copilotOrb.style.transform = `scale(${1 + rms * 0.14})`;
    },
    onSpeaking: (sp) => { copilotOrb.classList.toggle("live-speaking", sp); avatarEl.classList.toggle("speaking", sp); },
    onInputTranscript: (t) => { liveTransBox.innerHTML += `<div style="color:#7dd3fc;"><strong>You:</strong> ${escapeHtml(t)}</div>`; liveTransBox.scrollTop = liveTransBox.scrollHeight; },
    onOutputTranscript: (t) => { liveTransBox.innerHTML += `<div style="color:#a7f3d0;"><strong>🩺 STEM+:</strong> ${escapeHtml(t)}</div>`; liveTransBox.scrollTop = liveTransBox.scrollHeight; if (window.writeHandwritingOnBoard) window.writeHandwritingOnBoard(t, true); },
    onToolArtifacts: async (a) => renderStemRichBlocks(liveArtifacts, a),
    onError: (msg) => { liveTransBox.innerHTML = `<div style="color:#fda4af;">⚠️ ${escapeHtml(msg)}</div>`; },
  });
  await liveClient.start({ course: state.course, language: state.language, emotionalStyle: state.emotionalStyle, voice: state.settings.voice });
}
btnTopLive.onclick = toggleGeminiLive;
btnLiveToggle.onclick = toggleGeminiLive;
copilotOrb.onclick = toggleGeminiLive;
document.getElementById("btn-live-send-now").onclick = () => liveClient?.forceSendCurrentTurn();
document.getElementById("btn-live-text-send").onclick = () => {
  const txt = liveTextInput.value.trim();
  if (!txt) return;
  liveTextInput.value = "";
  if (liveClient?.active && !liveClient.fallbackMode) {
    liveClient.sendText(txt);
  } else {
    switchTab("tab-chat");
    sendChat(txt);
  }
};
liveTextInput.addEventListener("keydown", (e) => { if (e.key === "Enter") document.getElementById("btn-live-text-send").click(); });

// ---------- Books, Textbook Finder, Important Questions, Visual Lab & Parallel Search ----------
async function runToolPost(url, fd, targetId, btnEl, defaultText) {
  stopAllSpeech();
  const out = document.getElementById(targetId);
  btnEl.disabled = true;
  btnEl.textContent = "Working...";
  out.innerHTML = `<div class="panel-card">⚡ Preparing fast results...</div>`;
  try {
    const res = await fetch(url, { method: "POST", body: fd });
    if (res.status === 401) { showAuthGate(true); throw new Error("Login required"); }
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (data.effective_language) syncEffectiveLanguage(data.effective_language);
    out.innerHTML = "";
    const card = document.createElement("div");
    card.className = "panel-card";
    card.innerHTML = `<div class="msg-meta"><span>🩺 STEM+</span><button class="speak-mini" id="spk_${targetId}">🔊 Listen</button></div><div>${formatSimpleMarkdown(data.reply || "")}</div>`;
    out.appendChild(card);
    card.querySelector(`#spk_${targetId}`).onclick = () => speakText(data.reply || "", data.emotion);
    await renderStemRichBlocks(card, data);
    if (data.reply && window.writeHandwritingOnBoard) window.writeHandwritingOnBoard(data.reply);
    if (state.autoSpeak && data.reply) speakText(data.reply, data.emotion || "teaching");
  } catch (err) {
    out.innerHTML = `<div class="panel-card" style="color:#fda4af;">⚠️ Could not load (${escapeHtml(err.message)}). Please try again!</div>`;
  } finally {
    btnEl.disabled = false;
    btnEl.textContent = defaultText;
  }
}

document.getElementById("btn-book-search").onclick = async () => {
  const q = document.getElementById("book-search-input").value.trim();
  const out = document.getElementById("book-results");
  out.innerHTML = `<div class="panel-card">📖 Searching BDS/BPT/MBBS Textbooks & Open Library...</div>`;
  try {
    const res = await fetch(`/api/book-search?q=${encodeURIComponent(q)}&course=${encodeURIComponent(state.course)}`);
    const data = await res.json();
    out.innerHTML = "";
    const card = document.createElement("div");
    card.className = "panel-card";
    card.innerHTML = `<div class="msg-meta"><span>📚 Medical Books Found</span></div>`;
    await renderStemRichBlocks(card, { books: data, sources: data.web_links || [] });
    out.appendChild(card);
  } catch (err) {
    out.innerHTML = `<div class="panel-card">⚠️ Search error: ${escapeHtml(err.message)}</div>`;
  }
};
document.getElementById("book-search-input").addEventListener("keydown", (e) => {
  if (e.key === "Enter") document.getElementById("btn-book-search").click();
});

document.getElementById("btn-gen-imp").onclick = (e) => {
  const fd = new FormData();
  fd.append("topic", document.getElementById("imp-topic").value || "High-Yield Exam Topics");
  fd.append("course", state.course);
  fd.append("language", state.language);
  for (const f of document.getElementById("book-file").files) fd.append("files", f);
  runToolPost("/api/important-questions", fd, "book-results", e.target, "⭐ Extract Important Questions");
};

document.getElementById("btn-summarize-book").onclick = (e) => {
  const fd = new FormData();
  fd.append("notes", document.getElementById("book-notes").value || document.getElementById("book-search-input").value || "");
  fd.append("course", state.course);
  fd.append("language", state.language);
  for (const f of document.getElementById("book-file").files) fd.append("files", f);
  runToolPost("/api/summarize-book", fd, "book-results", e.target, "📚 Summarize & Flashcards");
};

document.getElementById("btn-gen-visual").onclick = (e) => {
  const fd = new FormData();
  fd.append("topic", document.getElementById("vis-topic").value || "Brachial Plexus");
  fd.append("course", state.course);
  fd.append("language", state.language);
  fd.append("generate_ai_image", String(document.getElementById("vis-gen-img").checked));
  runToolPost("/api/visual-learn", fd, "visual-results", e.target, "🎨 Create Visual Diagram (Fast)");
};

document.getElementById("btn-web-search").onclick = async (e) => {
  const q = document.getElementById("vis-topic").value.trim() || globalSearch.value.trim();
  if (!q) return;
  stopAllSpeech();
  const out = document.getElementById("visual-results");
  e.target.disabled = true;
  out.innerHTML = `<div class="panel-card">⚡ Searching Web + Wikipedia + PubMed in parallel...</div>`;
  try {
    const res = await fetch("/api/web-search", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ query: q, course: state.course, language: state.language }) });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    out.innerHTML = "";
    const card = document.createElement("div");
    card.className = "panel-card";
    card.innerHTML = `<div>${formatSimpleMarkdown(data.reply || "")}</div>`;
    await renderStemRichBlocks(card, data);
    out.appendChild(card);
    if (state.autoSpeak && data.reply) enqueueSpeechText(data.reply);
  } catch (err) {
    out.innerHTML = `<div class="panel-card" style="color:#fda4af;">⚠️ Search failed (${escapeHtml(err.message)}). Please try again!</div>`;
  } finally {
    e.target.disabled = false;
  }
};

// ---------- Handwriting Practice Playground Engine (Exact 1:1 Pointer Alignment + Shapes + Image Insert) ----------
(function initHandwritingPlayground() {
  const board = document.getElementById("pg-board");
  const sheet = document.getElementById("pg-sheet");
  const hwBody = document.getElementById("pg-hw-body");
  const penNib = document.getElementById("pg-pen-nib");
  const canvas = document.getElementById("pg-draw-canvas");
  const ctx = canvas.getContext("2d");
  const autoSyncChk = document.getElementById("pg-autosync");
  const themeSel = document.getElementById("pg-theme");
  const pgTopic = document.getElementById("pg-topic");
  const pgImgInput = document.getElementById("pg-img-input");

  let tool = "pen", color = "#1d4ed8", size = 4, drawing = false, undoStack = [], writeTimer = null;
  let startPt = null, snapshot = null;
  let lastWrittenText = "ஹாய்! நான் உங்க STEM+ 🩺\nஇங்கே நீங்க பேனாவை எடுத்து வரையலாம், இமேஜ் சேர்க்கலாம், நோட்ஸ் எழுதலாம் ✍️✨";

  function resizeCanvas() {
    const r = sheet.getBoundingClientRect();
    const w = Math.max(Math.round(r.width), 300);
    const h = Math.max(Math.round(sheet.scrollHeight), Math.round(r.height), 410);
    if (canvas.width === w && canvas.height === h) return;
    const prev = canvas.width > 0 && canvas.height > 0 ? ctx.getImageData(0, 0, canvas.width, canvas.height) : null;
    canvas.width = w;
    canvas.height = h;
    if (prev) ctx.putImageData(prev, 0, 0);
  }
  window.addEventListener("resize", resizeCanvas);
  document.querySelector('[data-tab="tab-playground"]')?.addEventListener("click", () => setTimeout(resizeCanvas, 40));

  function writeHandwritingOnBoard(text, append = false) {
    if (!text) return;
    if (!autoSyncChk.checked && !document.getElementById("tab-playground").classList.contains("active")) return;
    if (writeTimer) { clearInterval(writeTimer); writeTimer = null; }
    lastWrittenText = append ? lastWrittenText + "\n" + text : text;
    if (!append) hwBody.innerHTML = ""; else hwBody.appendChild(document.createTextNode("\n"));
    const clean = String(text).replace(/```[\s\S]*?```/g, "").replace(/^#+\s*/gm, "• ").replace(/^\s*[-*]\s+/gm, "→ ").replace(/[*`]/g, "");
    let idx = 0;
    penNib.style.display = "inline-block";
    writeTimer = setInterval(() => {
      for (let s = 0; s < 4; s++) {
        if (idx >= clean.length) { clearInterval(writeTimer); writeTimer = null; penNib.style.display = "none"; resizeCanvas(); return; }
        hwBody.appendChild(document.createTextNode(clean[idx++]));
      }
      board.scrollTop = board.scrollHeight;
    }, 16);
  }
  window.writeHandwritingOnBoard = writeHandwritingOnBoard;
  writeHandwritingOnBoard(lastWrittenText);

  themeSel.onchange = () => (board.className = `pg-board theme-${themeSel.value}`);
  document.querySelectorAll(".pg-tool").forEach((b) => (b.onclick = () => { document.querySelectorAll(".pg-tool").forEach((x) => x.classList.remove("active")); b.classList.add("active"); tool = b.dataset.tool; }));
  document.querySelectorAll(".color-dot").forEach((d) => (d.onclick = () => { document.querySelectorAll(".color-dot").forEach((x) => x.classList.remove("active")); d.classList.add("active"); color = d.dataset.color; }));
  document.getElementById("pg-size").oninput = (e) => (size = Number(e.target.value));

  // Exact 1:1 coordinate conversion even when scrolled or scaled!
  const getPos = (e) => {
    const r = canvas.getBoundingClientRect();
    const cx = e.touches ? e.touches[0].clientX : e.clientX;
    const cy = e.touches ? e.touches[0].clientY : e.clientY;
    const scaleX = r.width ? canvas.width / r.width : 1;
    const scaleY = r.height ? canvas.height / r.height : 1;
    return { x: (cx - r.left) * scaleX, y: (cy - r.top) * scaleY };
  };

  function beginPointer(e) {
    resizeCanvas();
    if (canvas.width) undoStack.push(ctx.getImageData(0, 0, canvas.width, canvas.height));
    if (undoStack.length > 25) undoStack.shift();
    drawing = true;
    startPt = getPos(e);
    snapshot = ctx.getImageData(0, 0, canvas.width, canvas.height);
    if (tool === "pen" || tool === "highlighter" || tool === "eraser") {
      ctx.beginPath();
      ctx.moveTo(startPt.x, startPt.y);
    }
  }

  function movePointer(e) {
    if (!drawing) return;
    e.preventDefault();
    const p = getPos(e);
    ctx.lineCap = "round";
    ctx.lineJoin = "round";
    if (tool === "eraser") {
      ctx.globalCompositeOperation = "destination-out";
      ctx.lineWidth = size * 3;
      ctx.globalAlpha = 1;
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
    } else if (tool === "highlighter") {
      ctx.globalCompositeOperation = "source-over";
      ctx.strokeStyle = color;
      ctx.lineWidth = size * 3.5;
      ctx.globalAlpha = 0.25;
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
    } else if (tool === "pen") {
      ctx.globalCompositeOperation = "source-over";
      ctx.strokeStyle = color;
      ctx.lineWidth = size;
      ctx.globalAlpha = 1;
      ctx.lineTo(p.x, p.y);
      ctx.stroke();
    } else {
      // Shape preview: Box, Circle, Arrow
      ctx.putImageData(snapshot, 0, 0);
      ctx.globalCompositeOperation = "source-over";
      ctx.strokeStyle = color;
      ctx.lineWidth = size;
      ctx.globalAlpha = 1;
      ctx.beginPath();
      if (tool === "rect") {
        ctx.strokeRect(startPt.x, startPt.y, p.x - startPt.x, p.y - startPt.y);
      } else if (tool === "circle") {
        const rad = Math.hypot(p.x - startPt.x, p.y - startPt.y);
        ctx.arc(startPt.x, startPt.y, rad, 0, Math.PI * 2);
        ctx.stroke();
      } else if (tool === "arrow") {
        const ang = Math.atan2(p.y - startPt.y, p.x - startPt.x);
        const head = 12 + size;
        ctx.moveTo(startPt.x, startPt.y);
        ctx.lineTo(p.x, p.y);
        ctx.lineTo(p.x - head * Math.cos(ang - Math.PI / 6), p.y - head * Math.sin(ang - Math.PI / 6));
        ctx.moveTo(p.x, p.y);
        ctx.lineTo(p.x - head * Math.cos(ang + Math.PI / 6), p.y - head * Math.sin(ang + Math.PI / 6));
        ctx.stroke();
      }
    }
  }

  function endPointer() {
    drawing = false;
    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
  }

  canvas.addEventListener("mousedown", beginPointer);
  canvas.addEventListener("mousemove", movePointer);
  window.addEventListener("mouseup", endPointer);
  canvas.addEventListener("touchstart", beginPointer, { passive: false });
  canvas.addEventListener("touchmove", movePointer, { passive: false });
  canvas.addEventListener("touchend", endPointer);

  // Add Image onto My Practice Board
  document.getElementById("btn-pg-add-img").onclick = () => pgImgInput.click();
  pgImgInput.onchange = () => {
    const f = pgImgInput.files[0];
    if (!f) return;
    resizeCanvas();
    const reader = new FileReader();
    reader.onload = () => {
      const img = new Image();
      img.onload = () => {
        if (canvas.width) undoStack.push(ctx.getImageData(0, 0, canvas.width, canvas.height));
        const maxW = canvas.width * 0.65;
        const scale = Math.min(1, maxW / img.width);
        ctx.drawImage(img, 40, 50, img.width * scale, img.height * scale);
      };
      img.src = reader.result;
    };
    reader.readAsDataURL(f);
    pgImgInput.value = "";
  };

  document.getElementById("btn-pg-undo").onclick = () => { if (undoStack.length) ctx.putImageData(undoStack.pop(), 0, 0); };
  document.getElementById("btn-pg-clear-ink").onclick = () => { resizeCanvas(); undoStack.push(ctx.getImageData(0, 0, canvas.width, canvas.height)); ctx.clearRect(0, 0, canvas.width, canvas.height); };
  document.getElementById("btn-pg-clear-all").onclick = () => { resizeCanvas(); ctx.clearRect(0, 0, canvas.width, canvas.height); hwBody.innerHTML = ""; };
  document.getElementById("btn-pg-replay").onclick = () => writeHandwritingOnBoard(lastWrittenText);

  document.getElementById("btn-pg-save").onclick = () => {
    const a = document.createElement("a"); a.download = `stem-board-${Date.now()}.png`; a.href = canvas.toDataURL("image/png"); a.click();
  };
  document.getElementById("btn-pg-check").onclick = () => {
    canvas.toBlob((blob) => {
      if (!blob) return;
      state.attachments.push(new File([blob], "playground.png", { type: "image/png" }));
      renderChips();
      switchTab("tab-chat");
      sendChat("Check my Playground drawing/notes and explain any corrections gently.");
    });
  };
  document.getElementById("btn-pg-teach").onclick = async () => {
    const q = pgTopic.value.trim(); if (!q) return; pgTopic.value = "";
    stopAllSpeech();
    hwBody.innerHTML = "✍️ Writing...";
    const fd = new FormData();
    fd.append("message", `Write crisp, concise handwritten notes for '${q}'.`);
    fd.append("course", state.course); fd.append("language", state.language); fd.append("auto_speak", "false");
    const res = await fetch("/api/chat", { method: "POST", body: fd });
    const data = await res.json();
    if (data.reply) {
      writeHandwritingOnBoard(data.reply);
      if (state.autoSpeak) speakText(data.reply, data.emotion || "teaching");
    }
  };
  pgTopic.addEventListener("keydown", (e) => { if (e.key === "Enter") document.getElementById("btn-pg-teach").click(); });
})();

loadAppState();

// ---------- Auto Device Screen Adaptation Indicator (Mobile / Tablet / Laptop / TV) ----------
(function initDeviceLayoutIndicator() {
  const badge = document.getElementById("device-layout-badge");
  function updateDeviceBadge() {
    if (!badge) return;
    const w = window.innerWidth;
    if (w <= 640) badge.textContent = "📱 Mobile View";
    else if (w <= 1024) badge.textContent = "📲 Tablet View";
    else if (w <= 1600) badge.textContent = "💻 Laptop View";
    else badge.textContent = "📺 TV / 4K View";
  }
  updateDeviceBadge();
  window.addEventListener("resize", updateDeviceBadge);
})();

// ---------- Real-Time 60fps Live ECG Heartbeat Monitor + Multi-Color Background Engine ----------
(function initAnimatedBackground() {
  const aurora = document.getElementById("nf-aurora");
  const colorSel = document.getElementById("bg-color-select");
  const themes = {
    crimson: {
      aurora: "radial-gradient(circle at 20% 20%, rgba(229,9,20,0.34), transparent 45%), radial-gradient(circle at 80% 30%, rgba(14,165,233,0.28), transparent 48%), radial-gradient(circle at 50% 80%, rgba(16,185,129,0.22), transparent 50%)",
      ecg: "#fb7185",
      pleth: "#2dd4bf",
    },
    cyan: {
      aurora: "radial-gradient(circle at 25% 25%, rgba(6,182,212,0.42), transparent 48%), radial-gradient(circle at 80% 70%, rgba(99,102,241,0.34), transparent 50%)",
      ecg: "#22d3ee",
      pleth: "#818cf8",
    },
    emerald: {
      aurora: "radial-gradient(circle at 20% 30%, rgba(16,185,129,0.42), transparent 48%), radial-gradient(circle at 80% 20%, rgba(20,184,166,0.34), transparent 48%)",
      ecg: "#34d399",
      pleth: "#2dd4bf",
    },
    violet: {
      aurora: "radial-gradient(circle at 20% 20%, rgba(139,92,246,0.42), transparent 48%), radial-gradient(circle at 80% 70%, rgba(236,72,153,0.34), transparent 50%)",
      ecg: "#f472b6",
      pleth: "#a78bfa",
    },
    gold: {
      aurora: "radial-gradient(circle at 25% 25%, rgba(245,158,11,0.36), transparent 48%), radial-gradient(circle at 75% 70%, rgba(56,189,248,0.35), transparent 50%)",
      ecg: "#fbbf24",
      pleth: "#38bdf8",
    },
    neon_icu: {
      aurora: "radial-gradient(circle at 18% 22%, rgba(34,197,94,0.34), transparent 46%), radial-gradient(circle at 82% 24%, rgba(6,182,212,0.36), transparent 48%), radial-gradient(circle at 50% 82%, rgba(229,9,20,0.3), transparent 50%)",
      ecg: "#4ade80",
      pleth: "#38bdf8",
    },
  };
  let activeTheme = themes.crimson;
  if (colorSel && aurora) {
    colorSel.onchange = () => {
      activeTheme = themes[colorSel.value] || themes.crimson;
      aurora.style.background = activeTheme.aurora;
    };
  }

  const cvs = document.getElementById("nf-particle-canvas");
  if (!cvs) return;
  const ctx = cvs.getContext("2d");
  const nodes = Array.from({ length: 24 }, () => ({
    x: Math.random(), y: Math.random(),
    vx: (Math.random() - 0.5) * 0.0012, vy: (Math.random() - 0.5) * 0.0012,
    r: 1.5 + Math.random() * 2.2,
    c: ["#e50914", "#2dd4bf", "#38bdf8", "#a855f7"][Math.floor(Math.random() * 4)],
  }));

  function resize() { cvs.width = window.innerWidth; cvs.height = window.innerHeight; }
  resize();
  window.addEventListener("resize", resize);

  // Realistic P-Q-R-S-T cardiac cycle normalized shape in [0..1)
  function ecgY(phase) {
    if (phase > 0.12 && phase < 0.22) return -0.14 * Math.sin(((phase - 0.12) / 0.1) * Math.PI); // P wave
    if (phase >= 0.27 && phase < 0.30) return 0.14 * Math.sin(((phase - 0.27) / 0.03) * Math.PI); // Q dip
    if (phase >= 0.30 && phase < 0.35) return -1.0 * Math.sin(((phase - 0.30) / 0.05) * Math.PI); // Sharp R spike up
    if (phase >= 0.35 && phase < 0.39) return 0.26 * Math.sin(((phase - 0.35) / 0.04) * Math.PI); // S dip down
    if (phase >= 0.48 && phase < 0.64) return -0.22 * Math.sin(((phase - 0.48) / 0.16) * Math.PI); // T wave
    return 0;
  }

  function plethY(phase) {
    return -0.45 * Math.exp(-Math.pow((phase - 0.38) / 0.12, 2)) - 0.22 * Math.exp(-Math.pow((phase - 0.58) / 0.14, 2));
  }

  let sweepX = 0;
  const ecgTrail = [];
  function draw() {
    const w = cvs.width, h = cvs.height;
    ctx.clearRect(0, 0, w, h);

    for (const n of nodes) {
      n.x = (n.x + n.vx + 1) % 1;
      n.y = (n.y + n.vy + 1) % 1;
      ctx.beginPath();
      ctx.arc(n.x * w, n.y * h, n.r, 0, Math.PI * 2);
      ctx.fillStyle = n.c;
      ctx.globalAlpha = 0.45;
      ctx.fill();
    }
    ctx.globalAlpha = 1;

    // Continuous 60fps sweeping ECG monitor trace across screen!
    const speed = Math.max(2.6, w * 0.0024);
    sweepX = (sweepX + speed) % w;
    if (sweepX < speed) ecgTrail.length = 0;
    const baseY1 = h * 0.62;
    const amp = Math.min(82, h * 0.11);
    const phase = ((sweepX / Math.max(220, w * 0.22)) % 1);
    const y1 = baseY1 + ecgY(phase) * amp;
    const y2 = h * 0.78 + plethY(phase) * (amp * 0.42);
    ecgTrail.push({ x: sweepX, y1, y2 });
    if (ecgTrail.length > 420) ecgTrail.shift();

    if (ecgTrail.length > 1) {
      ctx.lineCap = "round";
      ctx.lineJoin = "round";
      // Lead 1: Crisp ECG Trace
      ctx.beginPath();
      for (let i = 0; i < ecgTrail.length; i++) {
        const pt = ecgTrail[i];
        if (i === 0) ctx.moveTo(pt.x, pt.y1);
        else ctx.lineTo(pt.x, pt.y1);
      }
      ctx.strokeStyle = activeTheme.ecg;
      ctx.shadowColor = activeTheme.ecg;
      ctx.shadowBlur = 12;
      ctx.lineWidth = 2.6;
      ctx.globalAlpha = 0.72;
      ctx.stroke();

      // Lead 2: Smooth Spo2 Pleth Wave
      ctx.beginPath();
      for (let i = 0; i < ecgTrail.length; i++) {
        const pt = ecgTrail[i];
        if (i === 0) ctx.moveTo(pt.x, pt.y2);
        else ctx.lineTo(pt.x, pt.y2);
      }
      ctx.strokeStyle = activeTheme.pleth;
      ctx.shadowColor = activeTheme.pleth;
      ctx.shadowBlur = 8;
      ctx.lineWidth = 1.8;
      ctx.globalAlpha = 0.45;
      ctx.stroke();

      // Glowing Sweep Phosphor Head
      const head = ecgTrail[ecgTrail.length - 1];
      ctx.globalAlpha = 0.95;
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(head.x, head.y1, 4.2, 0, Math.PI * 2);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.globalAlpha = 1;
    }

    requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
})();

// ---------- Dedicated 2nd Playground: AI Teacher Live Write-and-Speak Board ----------
(function initTeacherBoardPlayground() {
  const topicInput = document.getElementById("tb-topic");
  const btnStart = document.getElementById("btn-tb-start");
  const btnPause = document.getElementById("btn-tb-pause");
  const btnNext = document.getElementById("btn-tb-next");
  const btnRepeat = document.getElementById("btn-tb-repeat");
  const speedSel = document.getElementById("tb-speed");
  const container = document.getElementById("tb-steps-container");
  const titleEl = document.getElementById("tb-lesson-title");
  const badgeEl = document.getElementById("tb-live-badge");

  let steps = [];
  let currentStep = 0;
  let paused = false;
  let lessonEpoch = 0;
  let skipResolve = null;

  async function writeTextAnimated(el, text, myEpoch) {
    el.textContent = "";
    const chars = Array.from(text || "");
    for (let i = 0; i < chars.length; i++) {
      if (myEpoch !== lessonEpoch) return;
      while (paused && myEpoch === lessonEpoch) {
        await new Promise((r) => setTimeout(r, 120));
      }
      el.textContent += chars[i];
      if (i % 2 === 0) await new Promise((r) => setTimeout(r, 22));
    }
  }

  async function runLessonSteps(lesson, startAt = 0) {
    const myEpoch = ++lessonEpoch;
    stopAllSpeech();
    steps = lesson.steps || [];
    titleEl.textContent = `👩‍🏫 ${lesson.title || "Medical Lesson"}`;
    container.innerHTML = "";

    for (let i = 0; i < steps.length; i++) {
      if (myEpoch !== lessonEpoch) return;
      currentStep = i;
      const st = steps[i];
      const card = document.createElement("div");
      card.className = "tb-step-card active";
      card.innerHTML = `<div class="tb-step-heading" style="display:flex;justify-content:space-between;align-items:center;">
          <span>${escapeHtml(st.heading || `Step ${i + 1}`)}</span>
          <button class="speak-mini" data-step="${i}">🔁 Repeat Step</button>
        </div>
        <div class="tb-step-handwriting"></div>
        <div class="tb-step-spoken">🎙️ ${escapeHtml(st.speak_text || "")}</div>`;
      card.querySelector(`[data-step="${i}"]`).onclick = () => {
        speakText(st.speak_text || st.board_text || "", "teaching");
      };
      container.appendChild(card);
      card.scrollIntoView({ behavior: "smooth", block: "end" });

      const hwEl = card.querySelector(".tb-step-handwriting");
      badgeEl.textContent = `✍️ Writing & Teaching Step ${i + 1}/${steps.length}...`;

      if (i < startAt) {
        hwEl.textContent = st.board_text || "";
        card.classList.remove("active");
        continue;
      }

      // Write on blackboard AND speak the exact step simultaneously just like a human teacher!
      const rate = Number(speedSel.value || "1.15");
      setSpeaking(true);
      const writePromise = writeTextAnimated(hwEl, st.board_text || "", myEpoch);
      const speakPromise = new Promise(async (resolve) => {
        skipResolve = resolve;
        try {
          await speakChunkStream(st.speak_text || st.board_text || "", speechEpoch, rate, "teaching");
        } finally {
          resolve();
        }
      });

      await Promise.all([writePromise, speakPromise]);
      setSpeaking(false);
      card.classList.remove("active");
      if (myEpoch !== lessonEpoch) return;
    }
    badgeEl.textContent = "✅ Lesson Complete!";
  }

  async function startTeacherLesson(topic) {
    const t = (topic || topicInput.value || "").trim();
    if (!t) return;
    topicInput.value = t;
    switchTab("tab-teacher-board");
    badgeEl.textContent = "⏳ Preparing Classroom Board...";
    btnStart.disabled = true;
    try {
      const fd = new FormData();
      fd.append("topic", t);
      fd.append("course", state.course);
      fd.append("language", state.language);
      const res = await fetch("/api/teacher-lesson", { method: "POST", body: fd });
      if (res.status === 401) { showAuthGate(true); return; }
      const data = await res.json();
      if (data.effective_language) syncEffectiveLanguage(data.effective_language);
      if (data.lesson) await runLessonSteps(data.lesson, 0);
    } finally {
      btnStart.disabled = false;
    }
  }
  window.startTeacherLesson = startTeacherLesson;

  btnStart.onclick = () => startTeacherLesson();
  topicInput.addEventListener("keydown", (e) => { if (e.key === "Enter") startTeacherLesson(); });
  btnPause.onclick = () => {
    paused = !paused;
    btnPause.textContent = paused ? "▶️ Resume" : "⏸️ Pause";
    if (paused) stopAllSpeech();
  };
  btnNext.onclick = () => { stopAllSpeech(); skipResolve?.(); };
  btnRepeat.onclick = () => {
    if (!steps.length) return;
    runLessonSteps({ title: titleEl.textContent.replace("👩‍🏫 ", ""), steps }, currentStep);
  };
  document.getElementById("btn-tb-repeat-step-bottom").onclick = () => {
    if (!steps.length) return;
    const st = steps[currentStep] || steps[0];
    if (st) speakText(st.speak_text || st.board_text || "", "teaching");
  };
  document.getElementById("btn-tb-repeat-all-bottom").onclick = () => {
    if (!steps.length) return;
    runLessonSteps({ title: titleEl.textContent.replace("👩‍🏫 ", ""), steps }, 0);
  };
  document.getElementById("btn-tb-next-bottom").onclick = () => { stopAllSpeech(); skipResolve?.(); };
})();

// ---------- Clinical Case & Viva Simulator ----------
async function loadClinicalCase() {
  const out = document.getElementById("case-container");
  out.innerHTML = `<div class="panel-card">⏳ Loading ${state.course} clinical case...</div>`;
  const fd = new FormData();
  fd.append("course", state.course);
  fd.append("language", state.language);
  const res = await fetch("/api/clinical-case", { method: "POST", body: fd });
  const data = await res.json();
  const c = data.case || {};
  out.innerHTML = `<div class="panel-card">
    <h3 style="color:#2dd4bf;margin-top:0;">🩺 ${escapeHtml(c.title || "Clinical Case")}</h3>
    <p style="font-size:14.5px;line-height:1.6;">${escapeHtml(c.case_presentation || "")}</p>
    <div style="display:flex;gap:8px;flex-wrap:wrap;margin-top:10px;">
      <button class="nf-btn-play" onclick="document.getElementById('case-ans').style.display='block'">👁️ Reveal Diagnosis & Management</button>
      <button class="send-btn" onclick="speakText('${escapeHtml((c.case_presentation || '').replace(/'/g, ''))}')">🔊 Listen to Case</button>
    </div>
    <div id="case-ans" style="display:none;margin-top:14px;padding:12px;background:rgba(20,184,166,0.12);border:1px solid rgba(45,212,191,0.4);border-radius:10px;">
      <div><strong>Diagnosis:</strong> ${escapeHtml(c.diagnosis || "")}</div>
      <div style="margin-top:6px;"><strong>Management:</strong> ${escapeHtml(c.management || "")}</div>
      <div style="margin-top:6px;color:#fde047;"><strong>💎 Viva Pearl:</strong> ${escapeHtml(c.viva_pearl || "")}</div>
    </div>
  </div>`;
}
document.getElementById("btn-new-case").onclick = loadClinicalCase;
document.querySelector('[data-tab="tab-cases"]')?.addEventListener("click", () => {
  if (!document.getElementById("case-container").innerHTML.trim()) loadClinicalCase();
});

// ---------- Security Vault, Anti-Copy Deterrence, Login Gate (Gmail+PW, Phone+OTP, Google) ----------
(function initSecurityAndAuth() {
  const secModal = document.getElementById("security-modal");
  const secBadge = document.getElementById("sec-score-badge");
  const secModalScore = document.getElementById("sec-modal-score");
  const secFill = document.getElementById("sec-meter-fill");
  const secList = document.getElementById("sec-checks-list");
  const chkBlur = document.getElementById("chk-privacy-blur");
  const chkAntiCopy = document.getElementById("chk-anti-copy");
  const authErr = document.getElementById("auth-error");
  const otpHint = document.getElementById("auth-otp-hint");

  function setAuthErr(msg) {
    if (!authErr) return;
    authErr.style.display = msg ? "block" : "none";
    authErr.textContent = msg || "";
  }

  window.updateSecurityUI = function (sec) {
    if (!sec) return;
    if (secBadge) secBadge.textContent = sec.score;
    if (secModalScore) secModalScore.textContent = `Score: ${sec.score}/${sec.max_score}`;
    if (secFill) secFill.style.width = `${sec.score}%`;
    if (secList) {
      secList.innerHTML = (sec.checks || [])
        .map((c) => `<div class="sec-check-row"><span>${c.ok ? "✅" : "⚠️"} ${escapeHtml(c.name)}</span><strong style="color:${c.ok ? "#34d399" : "#fbbf24"};">+${c.points}</strong></div>`)
        .join("");
    }
    const gInput = document.getElementById("auth-google-cid");
    if (gInput && sec.google_client_id) gInput.value = sec.google_client_id;
  };

  async function refreshSecurity() {
    try {
      const d = await fetch("/api/security/status").then((r) => r.json());
      window.updateSecurityUI(d);
    } catch {}
  }

  document.getElementById("btn-security-panel").onclick = () => {
    refreshSecurity();
    secModal.classList.add("open");
  };

  document.getElementById("btn-quick-lock").onclick = () => {
    stopAllSpeech();
    showAuthGate(true);
  };

  document.getElementById("btn-auth-logout").onclick = async () => {
    stopAllSpeech();
    await fetch("/api/auth/logout", { method: "POST" });
    secModal.classList.remove("open");
    showAuthGate(true);
    refreshSecurity();
  };

  // Anti-Copy & Devtools/Right-Click Deterrence
  function applyAntiCopy(on) {
    document.body.classList.toggle("anti-copy-on", on);
  }
  applyAntiCopy(true);
  if (chkAntiCopy) {
    chkAntiCopy.onchange = () => applyAntiCopy(chkAntiCopy.checked);
  }
  document.addEventListener("contextmenu", (e) => {
    if (chkAntiCopy?.checked && !["INPUT", "TEXTAREA"].includes(e.target.tagName)) {
      e.preventDefault();
    }
  });
  document.addEventListener("keydown", (e) => {
    if (!chkAntiCopy?.checked) return;
    const ctrl = e.ctrlKey || e.metaKey;
    if (
      e.key === "F12" ||
      (ctrl && e.shiftKey && ["I", "J", "C", "i", "j", "c"].includes(e.key)) ||
      (ctrl && ["u", "U", "s", "S"].includes(e.key))
    ) {
      e.preventDefault();
    }
  });

  // Privacy Screen Blur on Tab Switch
  window.addEventListener("blur", () => {
    if (chkBlur?.checked) document.body.classList.add("privacy-blur");
  });
  window.addEventListener("focus", () => {
    document.body.classList.remove("privacy-blur");
  });

  // Auth Gate Tabs
  document.querySelectorAll("[data-auth-tab]").forEach((btn) => {
    btn.onclick = () => {
      setAuthErr("");
      document.querySelectorAll("[data-auth-tab]").forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      const target = btn.dataset.authTab;
      ["email", "phone", "google"].forEach((k) => {
        const p = document.getElementById(`auth-pane-${k}`);
        if (p) p.style.display = k === target ? "block" : "none";
      });
    };
  });

  // Show/Hide Password
  const pwInput = document.getElementById("auth-password");
  document.getElementById("btn-toggle-pw").onclick = () => {
    pwInput.type = pwInput.type === "password" ? "text" : "password";
  };

  async function onAuthSuccess(data) {
    setAuthErr("");
    showAuthGate(false);
    if (data.user?.name) {
      await fetch("/api/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: data.user.name }),
      }).catch(() => {});
    }
    loadAppState();
  }

  document.getElementById("btn-auth-register").onclick = async () => {
    setAuthErr("");
    const res = await fetch("/api/auth/register", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: document.getElementById("auth-name").value.trim() || "Doctor",
        email: document.getElementById("auth-email").value.trim(),
        password: pwInput.value,
      }),
    });
    const data = await res.json();
    if (!data.ok) setAuthErr(data.error || "Registration failed.");
    else onAuthSuccess(data);
  };

  document.getElementById("btn-auth-login").onclick = async () => {
    setAuthErr("");
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        email: document.getElementById("auth-email").value.trim(),
        password: pwInput.value,
      }),
    });
    const data = await res.json();
    if (!data.ok) setAuthErr(data.error || "Invalid email or password.");
    else onAuthSuccess(data);
  };

  let fbConfirmationResult = null;
  let fbReady = false;
  let fbRecaptcha = null;

  window.initFirebaseClient = function (cfg) {
    if (!cfg || !cfg.apiKey || !cfg.authDomain || !cfg.projectId) return;
    if (document.getElementById("auth-fb-apikey")) document.getElementById("auth-fb-apikey").value = cfg.apiKey;
    if (document.getElementById("auth-fb-domain")) document.getElementById("auth-fb-domain").value = cfg.authDomain;
    if (document.getElementById("auth-fb-proj")) document.getElementById("auth-fb-proj").value = cfg.projectId;

    const activate = () => {
      if (!window.firebase) return;
      if (!window.firebase.apps.length) window.firebase.initializeApp(cfg);
      fbReady = true;
      const fbBtn = document.getElementById("btn-firebase-google");
      if (fbBtn) fbBtn.style.display = "block";
    };
    if (window.firebase) { activate(); return; }
    if (!document.getElementById("fb-app-compat")) {
      const s1 = document.createElement("script");
      s1.id = "fb-app-compat";
      s1.src = "https://www.gstatic.com/firebasejs/11.1.0/firebase-app-compat.js";
      s1.onload = () => {
        const s2 = document.createElement("script");
        s2.id = "fb-auth-compat";
        s2.src = "https://www.gstatic.com/firebasejs/11.1.0/firebase-auth-compat.js";
        s2.onload = activate;
        document.head.appendChild(s2);
      };
      document.head.appendChild(s1);
    }
  };

  document.getElementById("btn-firebase-google")?.addEventListener("click", async () => {
    setAuthErr("");
    if (!fbReady || !window.firebase) { setAuthErr("Firebase SDK still loading..."); return; }
    try {
      const provider = new window.firebase.auth.GoogleAuthProvider();
      const result = await window.firebase.auth().signInWithPopup(provider);
      const idToken = await result.user.getIdToken();
      const res = await fetch("/api/auth/firebase", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ credential: idToken }),
      });
      const data = await res.json();
      if (!data.ok) setAuthErr(data.error || "Firebase Google sign-in failed.");
      else onAuthSuccess(data);
    } catch (err) {
      setAuthErr(err.message || "Google Sign-In popup cancelled or unauthorized domain.");
    }
  });

  document.getElementById("btn-save-fb-cfg")?.addEventListener("click", async () => {
    setAuthErr("");
    const apiKey = document.getElementById("auth-fb-apikey").value.trim();
    const authDomain = document.getElementById("auth-fb-domain").value.trim();
    const projectId = document.getElementById("auth-fb-proj").value.trim();
    if (!apiKey || !authDomain || !projectId) {
      setAuthErr("Firebase apiKey, authDomain, projectId மூன்றையும் உள்ளிடவும்.");
      return;
    }
    const res = await fetch("/api/auth/setup-providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ firebase_api_key: apiKey, firebase_auth_domain: authDomain, firebase_project_id: projectId }),
    });
    const d = await res.json();
    if (!d.ok) { setAuthErr(d.error || "Failed to save Firebase config."); return; }
    window.initFirebaseClient({ apiKey, authDomain, projectId });
    refreshSecurity();
  });

  document.getElementById("btn-auth-send-otp").onclick = async () => {
    setAuthErr("");
    otpHint.style.display = "none";
    let rawPhone = document.getElementById("auth-phone").value.trim();
    if (fbReady && window.firebase) {
      try {
        const cleanDigits = rawPhone.replace(/[\s\-()]/g, "");
        const e164 = cleanDigits.startsWith("+") ? cleanDigits : (cleanDigits.length === 10 ? `+91${cleanDigits}` : cleanDigits);
        if (!fbRecaptcha) {
          fbRecaptcha = new window.firebase.auth.RecaptchaVerifier("firebase-recaptcha-box", { size: "normal" });
        }
        fbConfirmationResult = await window.firebase.auth().signInWithPhoneNumber(e164, fbRecaptcha);
        otpHint.style.display = "block";
        otpHint.textContent = `📲 ${e164} எண்ணுக்கு Firebase SMS OTP அனுப்பப்பட்டது!`;
        return;
      } catch (err) {
        setAuthErr(err.message || "Firebase Phone OTP error.");
        return;
      }
    }
    const res = await fetch("/api/auth/phone/send-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ phone: rawPhone }),
    });
    const data = await res.json();
    if (!data.ok) {
      setAuthErr(data.error || "Could not send SMS OTP.");
      return;
    }
    otpHint.style.display = "block";
    otpHint.textContent = `📲 ${data.message}`;
  };

  document.getElementById("btn-save-sms-cfg")?.addEventListener("click", async () => {
    setAuthErr("");
    const res = await fetch("/api/auth/setup-providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        fast2sms_api_key: document.getElementById("auth-fast2sms-key")?.value.trim() || null,
        twilio_sid: document.getElementById("auth-tw-sid")?.value.trim() || null,
        twilio_token: document.getElementById("auth-tw-tok")?.value.trim() || null,
        twilio_from: document.getElementById("auth-tw-from")?.value.trim() || null,
      }),
    });
    const d = await res.json();
    if (!d.ok) setAuthErr(d.error || "Failed to save SMS provider.");
    else {
      otpHint.style.display = "block";
      otpHint.textContent = "✅ SMS Provider saved! Now click Send SMS OTP to receive OTP on your mobile.";
      refreshSecurity();
    }
  });

  document.getElementById("btn-auth-verify-otp").onclick = async () => {
    setAuthErr("");
    const code = document.getElementById("auth-otp").value.trim();
    if (fbConfirmationResult) {
      try {
        const cred = await fbConfirmationResult.confirm(code);
        const idToken = await cred.user.getIdToken();
        const res = await fetch("/api/auth/firebase", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ credential: idToken }),
        });
        const data = await res.json();
        if (!data.ok) setAuthErr(data.error || "Firebase verification failed.");
        else onAuthSuccess(data);
      } catch (err) {
        setAuthErr(err.message || "Invalid OTP code.");
      }
      return;
    }
    const res = await fetch("/api/auth/phone/verify-otp", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        phone: document.getElementById("auth-phone").value.trim(),
        otp: code,
      }),
    });
    const data = await res.json();
    if (!data.ok) setAuthErr(data.error || "Invalid OTP.");
    else onAuthSuccess(data);
  };

  window.setupGoogleSignInButton = function (clientId) {
    const container = document.getElementById("google-signin-container");
    if (!container || !clientId) return;
    if (window.google?.accounts?.id) {
      window.google.accounts.id.initialize({
        client_id: clientId,
        callback: async (resp) => {
          const r = await fetch("/api/auth/google", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ credential: resp.credential }),
          });
          const d = await r.json();
          if (!d.ok) setAuthErr(d.error || "Google Sign-In failed.");
          else onAuthSuccess(d);
        },
      });
      container.innerHTML = "";
      window.google.accounts.id.renderButton(container, { theme: "filled_black", size: "large", width: 290 });
      return;
    }
    if (!document.getElementById("gis-client-script")) {
      const sc = document.createElement("script");
      sc.id = "gis-client-script";
      sc.src = "https://accounts.google.com/gsi/client";
      sc.async = true;
      sc.onload = () => window.setupGoogleSignInButton(clientId);
      document.head.appendChild(sc);
    }
  };

  document.getElementById("btn-save-google-cid").onclick = async () => {
    setAuthErr("");
    const cid = document.getElementById("auth-google-cid").value.trim();
    if (!cid) { setAuthErr("Google Web Client ID-ஐ உள்ளிடவும்."); return; }
    const res = await fetch("/api/auth/setup-providers", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ google_client_id: cid }),
    });
    const d = await res.json();
    if (!d.ok) { setAuthErr(d.error || "Failed to connect Google Client ID."); return; }
    window.setupGoogleSignInButton(cid);
    refreshSecurity();
  };
})();
