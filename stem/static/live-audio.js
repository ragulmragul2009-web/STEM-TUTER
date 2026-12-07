/**
 * STEM+ Ultra-Fast Real-Time Voice Engine
 * Captures clean 16kHz PCM WAV directly from Web Audio API (100% compatible with /api/transcribe & Gemini)
 * so Live Voice ALWAYS types what you say, sends input reliably, and replies in STEM's Woman Voice.
 */
class StemLiveClient {
  constructor(handlers = {}) {
    this.handlers = handlers;
    this.ws = null;
    this.active = false;
    this.fallbackMode = false;
    this.audioCtx = null;
    this.micStream = null;
    this.processor = null;
    this.sourceNode = null;
    this.nextPlayTime = 0;
    this.activeSources = [];
    this.sessionOpts = {};
    this.speechEpoch = 0;
    this.currentAudio = null;
    this.forceSendFn = null;
  }

  async start(opts = {}) {
    if (this.active) return;
    this.sessionOpts = opts;
    this.fallbackMode = false;

    const { course = "ALL", language = "Tanglish", emotionalStyle = "balanced", voice = "Aoede" } = opts;
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const qs = new URLSearchParams({ course, language, emotional_style: emotionalStyle, voice: voice || "Aoede" });
    const url = `${proto}://${location.host}/ws/live?${qs.toString()}`;

    this.audioCtx = new (window.AudioContext || window.webkitAudioContext)();
    if (this.audioCtx.state === "suspended") await this.audioCtx.resume();
    this.nextPlayTime = this.audioCtx.currentTime;

    this.micStream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    });

    this.ws = new WebSocket(url);
    this.active = true;

    this.ws.onopen = () => {
      this._startMicStreaming();
      this.handlers.onStatus?.("connecting");
    };

    this.ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === "ready") {
          this.handlers.onStatus?.("live", msg);
        } else if (msg.type === "audio" && msg.data) {
          this._enqueuePcm24k(msg.data);
          this.handlers.onSpeaking?.(true);
        } else if (msg.type === "interrupted") {
          this._clearPlayback();
          this.handlers.onSpeaking?.(false);
        } else if (msg.type === "turn_complete") {
          this.handlers.onTurnComplete?.();
        } else if (msg.type === "input_transcript") {
          this.handlers.onInputTranscript?.(msg.text);
        } else if (msg.type === "output_transcript") {
          this.handlers.onOutputTranscript?.(msg.text);
        } else if (msg.type === "tool_artifacts") {
          this.handlers.onToolArtifacts?.(msg.artifacts || {});
        } else if (msg.type === "fallback_voice_mode" || msg.type === "error") {
          this._switchToHandsFreeFallback(msg.message);
        }
      } catch {}
    };

    this.ws.onclose = () => {
      if (this.active && !this.fallbackMode) {
        this._switchToHandsFreeFallback("⚡ Live Voice Ready! பேசுங்க 🎙️");
      }
    };
  }

  _switchToHandsFreeFallback(noticeMsg) {
    if (!this.active || this.fallbackMode) return;
    this.fallbackMode = true;
    try {
      this.processor?.disconnect();
      this.sourceNode?.disconnect();
      this.processor = null;
      this.sourceNode = null;
    } catch {}
    try { this.ws?.close(); } catch {}
    this.ws = null;
    this.handlers.onStatus?.("live", { fallback: true });
    if (noticeMsg) this.handlers.onOutputTranscript?.(noticeMsg);
    this._runHandsFreeWavVadLoop();
  }

  _stopFallbackSpeech() {
    this.speechEpoch++;
    try {
      if (this.currentAudio) {
        this.currentAudio.pause();
        this.currentAudio.src = "";
        this.currentAudio = null;
      }
    } catch {}
    try { window.speechSynthesis?.cancel(); } catch {}
    this.handlers.onSpeaking?.(false);
  }

  async _speakWomanVoice(text, epoch) {
    const clean = String(text || "")
      .replace(/\p{Extended_Pictographic}/gu, " ")
      .replace(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g, "")
      .replace(/[#*`•→📌🩺💎]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
    if (!clean || !this.active || epoch !== this.speechEpoch) return;
    const chosenVoice = this.sessionOpts.voice || "en-IN-NeerjaExpressiveNeural";

    try {
      const res = await fetch("/api/tts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: clean,
          emotion: "friendly",
          voice: chosenVoice,
        }),
      });
      if (res.ok) {
        const data = await res.json();
        if (!this.active || epoch !== this.speechEpoch) return;
        if (data.audio_url) {
          const audio = new Audio(data.audio_url + "?t=" + Date.now());
          audio.playbackRate = 1.0;
          this.currentAudio = audio;
          const played = await new Promise((resolve) => {
            audio.onended = () => resolve(true);
            audio.onerror = () => resolve(false);
            audio.play().catch(() => resolve(false));
          });
          if (played) return;
        }
      }
    } catch {}

    try {
      if (!this.active || epoch !== this.speechEpoch) return;
      const streamUrl = `/api/tts-stream?text=${encodeURIComponent(clean.slice(0, 800))}&emotion=friendly&voice=${encodeURIComponent(chosenVoice)}`;
      const audio = new Audio(streamUrl);
      this.currentAudio = audio;
      const played = await new Promise((resolve) => {
        audio.onended = () => resolve(true);
        audio.onerror = () => resolve(false);
        audio.play().catch(() => resolve(false));
      });
      if (played) return;
    } catch {}

    if (!this.active || epoch !== this.speechEpoch || !window.speechSynthesis) return;

    await new Promise((resolve) => {
      setTimeout(() => {
        if (!this.active || epoch !== this.speechEpoch) return resolve();
        const utt = new SpeechSynthesisUtterance(clean);
        const voices = window.speechSynthesis.getVoices();
        const isMale = (v) => /\b(david|mark|george|ravi|hemant|valluvar|male)\b/i.test(v.name);
        const females = voices.filter((v) => !isMale(v));
        const hasTamil = /[\u0B80-\u0BFF]/.test(clean);
        const chosen =
          females.find((v) => (hasTamil ? v.lang.startsWith("ta") : /female|zira|heera|neerja|pallavi|aria|jenny/i.test(v.name))) ||
          females.find((v) => v.lang.startsWith("en-IN")) ||
          females[0] ||
          voices[0];
        if (chosen) utt.voice = chosen;
        utt.pitch = 1.12;
        utt.rate = 0.99;
        utt.onend = () => resolve();
        utt.onerror = () => resolve();
        window.speechSynthesis.speak(utt);
      }, 30);
    });
  }

  _encodeWav16k(floatChunks, inputRate) {
    let totalLen = 0;
    for (const c of floatChunks) totalLen += c.length;
    const merged = new Float32Array(totalLen);
    let offset = 0;
    for (const c of floatChunks) {
      merged.set(c, offset);
      offset += c.length;
    }
    const resampled = this._downsample(merged, inputRate, 16000);
    const pcm16 = new Int16Array(resampled.length);
    for (let i = 0; i < resampled.length; i++) {
      const s = Math.max(-1, Math.min(1, resampled[i]));
      pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
    }
    const wavBuf = new ArrayBuffer(44 + pcm16.byteLength);
    const view = new DataView(wavBuf);
    const writeStr = (off, str) => { for (let i = 0; i < str.length; i++) view.setUint8(off + i, str.charCodeAt(i)); };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + pcm16.byteLength, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, 16000, true);
    view.setUint32(28, 32000, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, pcm16.byteLength, true);
    new Int16Array(wavBuf, 44).set(pcm16);
    return new Blob([wavBuf], { type: "audio/wav" });
  }

  _runHandsFreeWavVadLoop() {
    if (!this.active || !this.micStream || !this.audioCtx) return;
    let isSpeakingUser = false;
    let isBotSpeaking = false;
    let botSpeakStartedAt = 0;
    let isRequesting = false;
    let pcmChunks = [];
    let utterStart = 0;
    let silenceStart = 0;
    let bargeHits = 0;
    let latestTranscript = "";
    let ambientRms = 0.012;
    let calibrationFrames = 0;

    const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
    let speechRec = null;
    if (SpeechRec) {
      try {
        speechRec = new SpeechRec();
        speechRec.lang = this.sessionOpts.language === "English" ? "en-IN" : "ta-IN";
        speechRec.continuous = true;
        speechRec.interimResults = true;
        speechRec.onresult = (e) => {
          let txt = "";
          for (let i = e.resultIndex; i < e.results.length; i++) txt += e.results[i][0].transcript;
          if (txt.trim()) {
            latestTranscript = txt.trim();
            this.handlers.onLiveStateText?.(`🎙️ Heard: "${latestTranscript}"`);
          }
        };
        speechRec.onend = () => {
          if (this.active && this.fallbackMode) {
            try { speechRec.start(); } catch {}
          }
        };
        speechRec.start();
      } catch {}
    }

    const inputRate = this.audioCtx.sampleRate;
    const srcNode = this.audioCtx.createMediaStreamSource(this.micStream);
    const procNode = this.audioCtx.createScriptProcessor(2048, 1, 1);
    const zeroGain = this.audioCtx.createGain();
    zeroGain.gain.value = 0; // Mute mic monitor so zero echo/feedback!
    srcNode.connect(procNode);
    procNode.connect(zeroGain);
    zeroGain.connect(this.audioCtx.destination);

    const processTurn = async (wavBlob, capturedText) => {
      if (!this.active) return;
      let userWords = (capturedText || "").trim();

      if (!userWords && wavBlob && wavBlob.size > 4000) {
        this.handlers.onLiveStateText?.("✍️ Transcribing your voice...");
        try {
          const tfd = new FormData();
          tfd.append("audio", new File([wavBlob], "live_turn.wav", { type: "audio/wav" }));
          tfd.append("language", this.sessionOpts.language || "Tanglish");
          const tr = await fetch("/api/transcribe", { method: "POST", body: tfd }).then((r) => r.json());
          if (tr.ok && tr.text) userWords = tr.text.trim();
        } catch {}
      }

      if (!userWords && (!wavBlob || wavBlob.size <= 4000)) {
        this.handlers.onLiveStateText?.("🟢 Ready — பேசுங்க...");
        return;
      }

      isRequesting = true;
      isBotSpeaking = true;
      botSpeakStartedAt = performance.now();
      const myEpoch = ++this.speechEpoch;
      this.handlers.onLiveStateText?.("⚡ STEM thinking...");
      this.handlers.onInputTranscript?.(userWords || "🎙️ (Voice question)");

      try {
        const fd = new FormData();
        fd.append("message", userWords || "Listen to my spoken medical question and answer warmly in 2-3 clear sentences.");
        fd.append("course", this.sessionOpts.course || "ALL");
        fd.append("language", this.sessionOpts.language || "Tanglish");
        fd.append("emotional_style", this.sessionOpts.emotionalStyle || "balanced");
        fd.append("session_id", "live_voice_fast");
        fd.append("auto_speak", "false");
        if (!userWords && wavBlob) {
          fd.append("files", new File([wavBlob], "live_turn.wav", { type: "audio/wav" }));
        }

        const res = await fetch("/api/chat-stream", { method: "POST", body: fd });
        if (!res.ok) throw new Error(`Server ${res.status}`);
        const reader = res.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";
        let streamedText = "";
        let finalReply = "";

        while (this.active) {
          const { value, done } = await reader.read();
          if (done) break;
          buffer += decoder.decode(value, { stream: true });
          const blocks = buffer.split("\n\n");
          buffer = blocks.pop() || "";

          for (const block of blocks) {
            if (!block.startsWith("data: ")) continue;
            const evt = JSON.parse(block.slice(6));
            if (evt.type === "delta" && evt.text) {
              streamedText += evt.text;
            } else if (evt.type === "done" && evt.result) {
              const r = evt.result;
              finalReply = r.reply || streamedText;
              if (r.diagrams?.length || r.quizzes?.length || r.images?.length || r.flashcards?.length) {
                this.handlers.onToolArtifacts?.(r);
              }
            }
          }
        }

        finalReply = finalReply || streamedText;
        if (finalReply) {
          this.handlers.onOutputTranscript?.(finalReply);
          this.handlers.onSpeaking?.(true);
          this.handlers.onLiveStateText?.("🔊 STEM speaking...");
          await this._speakWomanVoice(finalReply, myEpoch);
        } else {
          this.handlers.onOutputTranscript?.("மன்னிச்சிடுங்க, சத்தமா பேசுங்க அல்லது டைப் பண்ணுங்க!");
        }
      } catch (err) {
        this.handlers.onOutputTranscript?.(`⚠️ Live error: ${err.message}`);
      } finally {
        isRequesting = false;
        isBotSpeaking = false;
        this.handlers.onSpeaking?.(false);
        this.handlers.onLiveStateText?.("🟢 Ready — அடுத்த கேள்வி பேசுங்க!");
      }
    };

    const finishUserTurn = () => {
      if (!isSpeakingUser) return;
      isSpeakingUser = false;
      silenceStart = 0;
      const capturedChunks = pcmChunks;
      const capText = latestTranscript;
      pcmChunks = [];
      latestTranscript = "";
      const wavBlob = capturedChunks.length ? this._encodeWav16k(capturedChunks, inputRate) : null;
      processTurn(wavBlob, capText);
    };

    this.forceSendFn = () => {
      if (isSpeakingUser) finishUserTurn();
      else if (latestTranscript) {
        const cap = latestTranscript;
        latestTranscript = "";
        processTurn(null, cap);
      }
    };

    procNode.onaudioprocess = (e) => {
      if (!this.active || !this.fallbackMode) {
        try { procNode.disconnect(); srcNode.disconnect(); zeroGain.disconnect(); } catch {}
        try { speechRec?.stop(); } catch {}
        return;
      }
      const input = e.inputBuffer.getChannelData(0);
      let sum = 0;
      for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
      const rms = Math.min(1, Math.sqrt(sum / input.length) * 4);
      this.handlers.onMicLevel?.(rms);

      if (calibrationFrames < 15 && !isSpeakingUser && !isBotSpeaking) {
        ambientRms = ambientRms * 0.85 + rms * 0.15;
        calibrationFrames++;
      }
      const startThresh = Math.min(0.08, Math.max(0.018, ambientRms * 1.8));
      const now = performance.now();

      if (isBotSpeaking && now - botSpeakStartedAt > 450) {
        if (rms > Math.max(0.16, startThresh * 2.5)) {
          bargeHits++;
          if (bargeHits >= 4) {
            bargeHits = 0;
            this._stopFallbackSpeech();
            isBotSpeaking = false;
          }
        } else {
          bargeHits = 0;
        }
      }

      if (!isRequesting && !isBotSpeaking) {
        if (rms > startThresh) {
          silenceStart = 0;
          if (!isSpeakingUser) {
            isSpeakingUser = true;
            utterStart = now;
            pcmChunks = [];
            latestTranscript = "";
            this.handlers.onLiveStateText?.("🎙️ Listening... (pause or click Send Now)");
          }
          pcmChunks.push(new Float32Array(input));
          if (now - utterStart > 4800) finishUserTurn();
        } else if (isSpeakingUser) {
          pcmChunks.push(new Float32Array(input));
          if (!silenceStart) silenceStart = now;
          if (now - silenceStart > 650 || now - utterStart > 4800) finishUserTurn();
        }
      }
    };
  }

  forceSendCurrentTurn() {
    this.forceSendFn?.();
  }

  _startMicStreaming() {
    if (!this.audioCtx || !this.micStream) return;
    const inputRate = this.audioCtx.sampleRate;
    const targetRate = 16000;
    this.sourceNode = this.audioCtx.createMediaStreamSource(this.micStream);
    this.processor = this.audioCtx.createScriptProcessor(2048, 1, 1);

    this.processor.onaudioprocess = (e) => {
      if (!this.active || this.fallbackMode || !this.ws || this.ws.readyState !== WebSocket.OPEN) return;
      const input = e.inputBuffer.getChannelData(0);
      let sum = 0;
      for (let i = 0; i < input.length; i++) sum += input[i] * input[i];
      const rms = Math.min(1, Math.sqrt(sum / input.length) * 5);
      this.handlers.onMicLevel?.(rms);

      const resampled = this._downsample(input, inputRate, targetRate);
      const pcm16 = new Int16Array(resampled.length);
      for (let i = 0; i < resampled.length; i++) {
        const s = Math.max(-1, Math.min(1, resampled[i]));
        pcm16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
      }
      const b64 = this._arrayBufferToBase64(pcm16.buffer);
      this.ws.send(JSON.stringify({ type: "audio", data: b64 }));
    };

    const mute = this.audioCtx.createGain();
    mute.gain.value = 0;
    this.sourceNode.connect(this.processor);
    this.processor.connect(mute);
    mute.connect(this.audioCtx.destination);
  }

  _downsample(buffer, fromRate, toRate) {
    if (fromRate === toRate) return buffer;
    const ratio = fromRate / toRate;
    const newLen = Math.round(buffer.length / ratio);
    const out = new Float32Array(newLen);
    let offsetResult = 0, offsetBuffer = 0;
    while (offsetResult < out.length) {
      const nextOffsetBuffer = Math.round((offsetResult + 1) * ratio);
      let accum = 0, count = 0;
      for (let i = offsetBuffer; i < nextOffsetBuffer && i < buffer.length; i++) { accum += buffer[i]; count++; }
      out[offsetResult++] = count ? accum / count : 0;
      offsetBuffer = nextOffsetBuffer;
    }
    return out;
  }

  _enqueuePcm24k(b64) {
    if (!this.audioCtx) return;
    const bytes = this._base64ToUint8Array(b64);
    const int16 = new Int16Array(bytes.buffer, bytes.byteOffset, Math.floor(bytes.byteLength / 2));
    if (!int16.length) return;
    const float32 = new Float32Array(int16.length);
    for (let i = 0; i < int16.length; i++) float32[i] = int16[i] / 32768.0;

    const audioBuf = this.audioCtx.createBuffer(1, float32.length, 24000);
    audioBuf.copyToChannel(float32, 0);
    const src = this.audioCtx.createBufferSource();
    src.buffer = audioBuf;
    src.connect(this.audioCtx.destination);

    const now = this.audioCtx.currentTime;
    if (this.nextPlayTime < now + 0.02) this.nextPlayTime = now + 0.03;
    src.start(this.nextPlayTime);
    this.nextPlayTime += audioBuf.duration;
    this.activeSources.push(src);

    src.onended = () => {
      this.activeSources = this.activeSources.filter((s) => s !== src);
      if (!this.activeSources.length) this.handlers.onSpeaking?.(false);
    };
  }

  _clearPlayback() {
    for (const s of this.activeSources) { try { s.stop(); } catch {} }
    this.activeSources = [];
    if (this.audioCtx) this.nextPlayTime = this.audioCtx.currentTime;
  }

  sendText(text) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN && text) {
      this.ws.send(JSON.stringify({ type: "text", text }));
    }
  }

  stop() {
    this.active = false;
    this.fallbackMode = false;
    this._stopFallbackSpeech();
    this._clearPlayback();
    try { this.processor?.disconnect(); this.sourceNode?.disconnect(); } catch {}
    try { this.micStream?.getTracks().forEach((t) => t.stop()); } catch {}
    try {
      if (this.ws && this.ws.readyState === WebSocket.OPEN) {
        this.ws.send(JSON.stringify({ type: "audio_end" }));
        this.ws.close();
      }
    } catch {}
    try { this.audioCtx?.close(); } catch {}
    this.ws = null; this.micStream = null; this.audioCtx = null;
    this.handlers.onStatus?.("stopped");
  }

  _arrayBufferToBase64(buf) {
    const bytes = new Uint8Array(buf);
    let bin = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    return btoa(bin);
  }

  _base64ToUint8Array(b64) {
    const bin = atob(b64);
    const bytes = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return bytes;
  }
}

window.StemLiveClient = StemLiveClient;
