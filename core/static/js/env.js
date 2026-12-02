/* ReadyWise environmental awareness: wires the analysis modules to the interview room.
   env-audio.js measures sound, env-core.js turns measurements into events, this file connects them to the camera (face-api results from room.js: Vis), the microphone,
   the panel on screen, the server (event metadata only) and the live interviewer (short text notes).

   Nothing here records or uploads audio or video. It must never stop the interview: every entry point is wrapped, and if anything fails the feature switches itself off
   and the interview carries on as before.
   Relies on globals from room.js and live.js: $, post, stream, camOff, muted, phase, Vis, Live, SID, toast. */
const Env = (() => {
  "use strict";
  const A = window.EnvAudio, C = window.EnvCore, BLOCK = 2048;
  const MODEL = "https://storage.googleapis.com/mediapipe-models/audio_classifier/yamnet/float32/1/yamnet.tflite";
  const api = { active: false, on: false };
  let eng = null, gate = null, an = null, ctx = null, node = null, sink = null, src = null, ownStream = null, timers = [], base = 0, ml = null, mlState = "off", mlRing = [], mlAt = 0, mlLast = null, mlBusy = false;
  let rows = [], sentRows = 0, posting = false, flushT = 0, paused = false, lost = { cam: false, mic: false }, listeners = [], startedVis = false, ready = false, prevBox = null, mo = null, lastNoteAt = 0, readings = { aud: null, cam: null };
  const now = () => (Date.now() - base) / 1000;
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const safe = fn => (...a) => { try { return fn(...a); } catch (e) { console.warn("[env]", e); } };
  const on = (el, ev, fn) => { if (!el) return; el.addEventListener(ev, fn); listeners.push([el, ev, fn]); };

  /* ---------- is somebody talking: the room knows, this module only asks ---------- */
  const liveOn = () => typeof Live !== "undefined" && Live.active;
  const ivSpeaking = () => liveOn() ? (Live.speakingNow ? Live.speakingNow() : false) : (typeof phase !== "undefined" && phase === "speaking");
  const candTurn = () => liveOn() ? (Live.candidateTalking ? Live.candidateTalking() : false) : (typeof phase !== "undefined" && phase === "answering");

  /* ---------- microphone ---------- */
  const desktopBrowser = () => { const u = navigator.userAgentData; if (u && typeof u.mobile === "boolean") return !u.mobile; return !/Mobi|Android|iPhone|iPad|iPod/i.test(navigator.userAgent) && !/^((?!chrome|android).)*safari/i.test(navigator.userAgent); };
  async function micSource() {
    // The interview microphone has noise suppression and automatic gain on, which hide exactly what this feature measures. On desktop browsers a second, analysis-only
    // stream without them is requested from the same microphone; anywhere that could disturb the main microphone (phones, Safari) the main stream is used as it is.
    const main = stream && stream.getAudioTracks()[0]; if (!main) return null;
    if (desktopBrowser()) {
      try {
        const id = main.getSettings && main.getSettings().deviceId, c = { echoCancellation: true, noiseSuppression: false, autoGainControl: false, channelCount: 1 }; if (id) c.deviceId = { exact: id };
        const s = await navigator.mediaDevices.getUserMedia({ audio: c });
        if (stream.getAudioTracks().every(t => t.readyState === "live" && !t.muted) && s.getAudioTracks().length) { ownStream = s; return s; }
        s.getTracks().forEach(t => t.stop());   // the main microphone was disturbed: undo
      } catch (e) { }
    }
    return new MediaStream(stream.getAudioTracks());
  }
  async function startAudio() {
    if (!A || !(window.AudioContext || window.webkitAudioContext)) return false;
    const s = await micSource(); if (!s) return false;
    ctx = new (window.AudioContext || window.webkitAudioContext)(); if (ctx.state === "suspended") await ctx.resume();
    if (!ctx.audioWorklet) { ctx.close(); ctx = null; return false; }
    const code = `class B extends AudioWorkletProcessor{constructor(){super();this.b=new Float32Array(${BLOCK});this.i=0}process(inp){const c=inp[0]&&inp[0][0];if(c){for(let k=0;k<c.length;k++){this.b[this.i++]=c[k];if(this.i===${BLOCK}){this.port.postMessage(this.b.slice(0));this.i=0}}}return true}}registerProcessor("rw-env",B)`;
    await ctx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], { type: "text/javascript" })));
    an = new A.Analyzer(ctx.sampleRate); src = ctx.createMediaStreamSource(s); node = new AudioWorkletNode(ctx, "rw-env"); sink = ctx.createGain(); sink.gain.value = 0;
    node.port.onmessage = safe(e => {
      if (paused || (typeof muted !== "undefined" && muted)) return;
      const b = e.data, iv = ivSpeaking(); an.push(b, { ivSpeaking: iv, candTurn: candTurn() });
      if (mlState === "ready" && !iv) { mlRing.push(A.resample(b, ctx.sampleRate, 16000)); let n = 0; for (const r of mlRing) n += r.length; while (mlRing.length > 1 && n - mlRing[0].length >= 15600) n -= mlRing.shift().length; } else if (iv) mlRing = [];
    });
    src.connect(node); node.connect(sink); sink.connect(ctx.destination);
    s.getAudioTracks().forEach(t => { on(t, "ended", () => { lost.mic = true; }); on(t, "mute", () => { lost.mic = true; }); on(t, "unmute", () => { lost.mic = false; }); });
    return true;
  }
  async function loadMl() {   // the trained sound classifier is optional: if it cannot be downloaded the rule-based analysis carries on alone
    mlState = "loading";
    for (const v of ["0.10.14", "0.10.0"]) {
      try {
        const root = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-audio@" + v, mod = await Promise.race([import(root + "/audio_bundle.mjs"), sleep(20000).then(() => { throw new Error("timeout"); })]);
        const files = await mod.FilesetResolver.forAudioTasks(root + "/wasm");
        ml = await mod.AudioClassifier.createFromOptions(files, { baseOptions: { modelAssetPath: MODEL }, maxResults: 10, scoreThreshold: .08 }); mlState = "ready"; return;
      } catch (e) { }
    }
    mlState = "unavailable";
  }
  function runMl() {
    if (!ml || mlState !== "ready" || mlBusy || ivSpeaking()) return; let n = 0; for (const r of mlRing) n += r.length; if (n < 15600) return;
    mlBusy = true;
    try {
      const all = new Float32Array(n); let o = 0; for (const r of mlRing) { all.set(r, o); o += r.length; }
      const res = ml.classify(all.subarray(all.length - 15600), 16000), cats = []; for (const r of res || []) for (const c of r.classifications || []) for (const k of c.categories || []) cats.push(k);
      mlLast = { t: now(), m: A.mapMl(cats), top: cats.slice().sort((a, b) => b.score - a.score)[0] };
    } catch (e) { mlState = "unavailable"; }
    mlBusy = false;
  }
  function audioReading() {
    if (lost.mic) return { ok: true, lost: true }; if (!an || paused || (typeof muted !== "undefined" && muted)) return { ok: false };
    const s = an.summary(); if (!s.ok) return { ok: false };
    const m = mlLast && now() - mlLast.t < 4 ? mlLast.m : null, d = s.labels;
    const labels = { music: d.music || 0, tv_radio: 0, traffic: d.traffic || 0, construction: d.construction || 0, typing: d.typing || 0, steady_noise: d.steady || 0, mic_interference: d.interference || 0 };
    const a = { ok: true, noiseLevel: s.noiseLevel, noiseRef: s.noiseRef, snr: s.snr, labels, bgVoice: s.bgVoice, multi: s.multi, candidateSpeaking: s.candidateSpeaking, db: s.db, transients: [] };
    if (m) {   // the trained classifier, when it has loaded, adds to the rule-based reading; it never removes from it
      const map = { music: "music", tv_radio: "tv_radio", traffic: "traffic", construction: "construction", typing: "typing", steady: "steady_noise", interference: "mic_interference" };
      for (const k of Object.keys(map)) labels[map[k]] = Math.max(labels[map[k]], m[k] || 0);
      if ((m.speech || 0) >= .5 && !s.candidateSpeaking && !s.ivSpeaking && !s.bgVoice.active) a.bgVoice = { active: true, conf: Math.min(.85, m.speech) };
      if ((m.multi || 0) >= .4 && !s.candidateSpeaking) a.multi = { active: true, conf: Math.min(.6, m.multi * .8) };
      a.mlTop = mlLast.top && mlLast.top.categoryName;
    }
    for (const tr of an.takeTransients()) if (!s.speechWin) { const c = an.classifyTransient(tr); if (c.kind !== "typing_click") a.transients.push(c); }
    return a;
  }

  /* ---------- camera ---------- */
  const camOffNow = () => typeof camOff !== "undefined" && camOff;
  function motionDiff(video, box) {   // how much of the picture changed since last time, outside the face (a tiny 64x48 copy, nothing is kept)
    const W = 64, H = 48; if (!mo) { mo = { c: document.createElement("canvas"), prev: null }; mo.c.width = W; mo.c.height = H; mo.g = mo.c.getContext("2d", { willReadFrequently: true }); }
    mo.g.drawImage(video, 0, 0, W, H); const d = mo.g.getImageData(0, 0, W, H).data, cur = new Float32Array(W * H); for (let i = 0; i < W * H; i++) cur[i] = d[i * 4] * .3 + d[i * 4 + 1] * .59 + d[i * 4 + 2] * .11;
    let sum = 0, n = 0; if (mo.prev) {
      const bx0 = box ? Math.max(0, box.x - box.w * .2) / box.W * W : 1e9, bx1 = box ? (box.x + box.w * 1.2) / box.W * W : -1, by0 = box ? Math.max(0, box.y - box.h * .2) / box.H * H : 1e9, by1 = box ? (box.y + box.h * 1.3) / box.H * H : -1;
      for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) { if (x >= bx0 && x <= bx1 && y >= by0 && y <= by1) continue; sum += Math.abs(cur[y * W + x] - mo.prev[y * W + x]); n++; }
    } mo.prev = cur; return n ? sum / n / 255 : 0;
  }
  function cameraReading() {
    const vt = stream && stream.getVideoTracks()[0]; if (!vt) return null;
    if (vt.readyState === "ended" || lost.cam) return { ok: true, lost: true };
    if (camOffNow() || document.hidden || paused || typeof Vis === "undefined" || !Vis.run || !Vis.last || Date.now() - Vis.lastAt > 4000) return null;
    const v = $("me"); if (!v || !v.videoWidth) return null; const L = Vis.last, b = L.box, W = L.W || 320, H = L.H || 240;
    const o = { ok: true, visible: !!Vis.cur.present, faces: L.present ? (L.faces || 1) : 0, lum: Vis.lum, lumStd: Vis.lumStd == null ? 30 : Vis.lumStd, away: Vis.cur.look === false ? true : Vis.cur.look === true ? false : null, offCenter: null, motion: 0, bgMotion: 0, yaw: L.yaw, pitch: L.pitch };
    if (L.present && b) {
      const cx = (b.x + b.w / 2) / W, cy = (b.y + b.h / 2) / H, s = b.h / H; o.pos = { cx, cy, s };
      o.offCenter = b.x < W * .02 || b.x + b.w > W * .98 || cx < .2 || cx > .8 || s < .15 || s > .8;
      if (prevBox && Date.now() - prevBox.t < 2500) o.motion = Math.hypot(cx - prevBox.cx, cy - prevBox.cy) + Math.abs(s - prevBox.s) * .5; prevBox = { cx, cy, s, t: Date.now() };
    } else prevBox = null;
    try { o.bgMotion = motionDiff(v, L.present && b ? { x: b.x, y: b.y, w: b.w, h: b.h, W, H } : null); } catch (e) { }
    const X = typeof VisionExtra !== "undefined" ? VisionExtra.read() : null; if (X) { o.hands = X.hands; o.phone = X.phone; o.device = X.device; }   // hands and objects, when that model is running
    return o;
  }

  /* ---------- the one-second beat ---------- */
  function tick() {
    if (!ready) return; const t = now();
    if (!paused) {
      if (t - mlAt >= 1) { mlAt = t; runMl(); }
      const a = audioReading(), c = cameraReading(); readings = { aud: a, cam: c };
      eng.feed({ t, cam: c, aud: a });
      for (const n of gate.tick(eng, t)) note(n);
      if (Math.round(t) % 5 === 0 && (!rows.length || t - rows[rows.length - 1][0] >= 4.5)) rows.push([+t.toFixed(1), a && a.ok && !a.lost ? a.noiseLevel : null, c && c.ok && !c.lost ? c.faces : null, c && c.ok && !c.lost ? (c.visible ? 1 : 0) : null, c && c.ok && !c.lost ? Math.round(c.lum) : null, c && c.ok && !c.lost && c.away !== null ? (c.away ? 1 : 0) : null]);
    }
    draw(); if (t >= flushT) { flushT = t + 8; flush(); }
  }
  function onEvent(ev, phase) {
    try {
      for (const n of gate.onEvent(ev, phase, now())) note(n);
      if (phase === "open" || phase === "instant" || phase === "escalate") { if (liveOn() && Live.boostFrames && ev.source !== "audio") Live.boostFrames(15000); if (ev.severity === "major" || phase === "instant") flushT = Math.min(flushT, now() + 1); }
      draw();
    } catch (e) { }
  }
  function note(text) { if (liveOn() && Live.note) Live.note(text); lastNoteAt = Date.now(); }   // in the standard interview the server adds the same facts to the next turn

  /* ---------- server ---------- */
  async function flush(maxMs, status) {
    if (posting || (!eng)) return; const evs = eng.drain(), newRows = rows.slice(sentRows), upto = rows.length; if (!evs.length && !newRows.length && !status) return;
    posting = true;
    const body = { status: status || (paused ? "off" : "recording"), t: +now().toFixed(1), events: evs, rows: newRows, consent: { on: true, ml: mlState, separate_mic: !!ownStream, vision: !!(stream && stream.getVideoTracks().length), live: liveOn() } };
    const go = post(`/room/${SID}/env/`, body).then(() => { sentRows = upto; return true; }).catch(() => { evs.forEach(x => { const e = eng.events.find(y => y.cid === x.cid); if (e) e.dirty = true; }); return false; });
    try { await Promise.race([go, sleep(maxMs || 6000)]); } finally { posting = false; }
  }

  /* ---------- the panel ---------- */
  const LABELS = { music: "Music", tv_radio: "Television or radio", traffic: "Traffic", construction: "Machinery", typing: "Typing", steady_noise: "Constant hum" };
  const E = id => document.getElementById(id);
  function setRow(key, state, text, extra) { const r = E("er-" + key); if (!r) return; r.className = "env-row " + state; r.querySelector("b").textContent = text; const m = r.querySelector("i.m"); if (m) m.style.width = (extra == null ? 0 : extra) + "%"; }
  const GLAB = { raised_hand: "Raised hand", open_palm: "Open palm", pointing: "Pointing", thumbs_up: "Thumbs up", thumbs_down: "Thumbs down", closed_fist: "Closed fist", middle_finger: "Hand gesture" };
  function drawExtra(isPaused, c, has) {   // the rows for hands, phones and other screens, this page, and screen sharing
    const vx = typeof VisionExtra !== "undefined" ? VisionExtra : null, st = vx ? vx.state : "off";
    if (isPaused) { ["hands", "dev", "page", "share"].forEach(k => setRow(k, "na", "Off")); }
    else {
      if (!c || c.lost) { setRow("hands", "na", "Not available"); setRow("dev", "na", "Not available"); }
      else if (st === "loading") { setRow("hands", "na", "Loading model…"); setRow("dev", "na", "Loading model…"); }
      else if (st !== "ready") { setRow("hands", "na", "Not available here"); setRow("dev", "na", "Not available here"); }
      else {
        const r = vx.read(), g = r && r.hands && r.hands[0]; setRow("hands", "ok", g ? GLAB[g.g] || "Visible" : r && r.hands && r.hands.length ? "In view" : "None in view");
        const ph = has("phone_visible"), dv = has("other_device_visible"); setRow("dev", ph || dv ? "warn" : "ok", ph ? "Phone seen" : dv ? "Screen or laptop seen" : "None seen");
      }
      setRow("page", document.hidden ? "warn" : document.hasFocus() ? "ok" : "warn", document.hidden ? "Not in view" : document.hasFocus() ? "In view" : "Not the active window");
      setRow("share", sharing ? "ok" : "na", sharing ? "Sharing" : "Off");
    }
    const b = E("env-share"); if (b) { b.textContent = sharing ? "Stop sharing" : "Share my screen"; b.hidden = isPaused; }
  }
  function draw() {
    if (!api.on || !E("envpanel")) return; const a = readings.aud, c = readings.cam, open = eng ? eng.openEvents() : [], has = k => open.some(e => e.kind === k), worst = open.reduce((w, e) => Math.max(w, C.SEV[e.severity]), 0);
    if (paused) { setRow("vis", "na", "Monitoring is off"); ["ppl", "noise", "voice", "sound", "cam", "head"].forEach(k => setRow(k, "na", "Off")); }
    else {
      if (!c) { setRow("vis", "na", camOffNow() ? "Camera is off" : "Not available"); setRow("ppl", "na", "Not available"); setRow("cam", "na", camOffNow() ? "Camera off" : "Not available"); setRow("head", "na", "Not available"); }
      else if (c.lost) { setRow("vis", "bad", "Camera disconnected"); setRow("ppl", "na", "Unknown"); setRow("cam", "bad", "Disconnected"); setRow("head", "na", "Unknown"); }
      else {
        setRow("vis", has("camera_obstructed") ? "bad" : c.visible ? "ok" : has("candidate_absent") ? "bad" : "warn", has("camera_obstructed") ? "Camera blocked" : c.visible ? "In view" : "Not in view");
        const n = eng.faces.stable == null ? c.faces : eng.faces.stable; setRow("ppl", n >= 2 ? (has("people_and_voices") && worst === 2 ? "bad" : "warn") : "ok", n === 1 ? "1 person" : n === 0 ? "None seen" : n + " people");
        setRow("cam", has("camera_obstructed") ? "bad" : has("poor_lighting") || has("face_position") ? "warn" : "ok", has("camera_obstructed") ? "Blocked" : has("poor_lighting") ? (c.lum > 150 ? "Too bright" : "Too dark") : has("face_position") ? "Reposition" : "Good");
        setRow("head", has("looking_away") ? "warn" : c.away === null ? "na" : "ok", c.away === null ? "Not measured" : c.away ? "Turned away" : "Facing screen");
      }
      if (!a || !a.ok) { setRow("noise", "na", lost.mic ? "Microphone lost" : (typeof muted !== "undefined" && muted) ? "Microphone muted" : "Measuring…", 0); setRow("voice", "na", "Not available"); setRow("sound", "na", "Not available"); if (lost.mic) { setRow("noise", "bad", "Microphone lost", 0); } }
      else if (a.lost) { setRow("noise", "bad", "Microphone lost", 0); setRow("voice", "na", "Unknown"); setRow("sound", "na", "Unknown"); }
      else {
        const nl = a.noiseLevel; setRow("noise", nl >= 65 ? "bad" : nl >= 40 ? "warn" : "ok", nl >= 65 ? "Loud" : nl >= 40 ? "Moderate" : "Low", nl);
        setRow("voice", has("multiple_voices") && worst === 2 || has("background_voices") && open.find(e => e.kind === "background_voices").severity === "major" ? "bad" : has("background_voices") || has("multiple_voices") ? "warn" : "ok", has("multiple_voices") ? "Possibly several" : has("background_voices") ? "Background voices" : "None detected");
        let best = null; for (const k of Object.keys(LABELS)) if ((a.labels[k] || 0) >= .45 && (!best || a.labels[k] > a.labels[best])) best = k;
        setRow("sound", has("mic_interference") ? "bad" : best ? "warn" : "ok", has("mic_interference") ? "Interference" : best ? LABELS[best] : a.candidateSpeaking ? "Your voice" : "Quiet");
      }
    }
    drawExtra(paused, c, has);
    const dot = E("envbtn"); dot.className = "env-pill " + (paused ? "na" : worst === 2 ? "bad" : worst === 1 ? "warn" : "ok");
    E("env-sum").textContent = paused ? "Room: monitoring off" : worst === 2 ? "Room: needs attention" : worst === 1 ? "Room: check" : "Room: normal";
    const ul = E("env-events"); if (ul) {
      const list = (eng ? eng.events : []).filter(e => e.severity !== "info" || e.end === null).slice(-4).reverse(); ul.textContent = "";
      if (!list.length) { const li = document.createElement("li"); li.className = "none"; li.textContent = "No events"; ul.appendChild(li); }
      list.forEach(e => { const li = document.createElement("li"); li.className = (e.end === null ? "live " : "") + e.severity; const s = document.createElement("span"); s.textContent = C.KINDS[e.kind].label; const m = document.createElement("small"); const tt = Math.round(e.start); m.textContent = (e.end === null ? "now · " : "") + String(Math.floor(tt / 60)).padStart(2, "0") + ":" + String(tt % 60).padStart(2, "0"); li.append(s, m); ul.appendChild(li); });
    }
    const st = E("env-status"); if (st) st.textContent = paused ? "Paused: nothing is being analysed." : "Analysed on this device." + (mlState === "ready" ? " Sound model loaded." : mlState === "loading" ? " Sound model loading…" : mlState === "unavailable" ? " Basic sound analysis only." : "");
    const tg = E("env-toggle"); if (tg) tg.textContent = paused ? "Turn monitoring on" : "Turn monitoring off";
  }
  function bindUi() {
    const b = E("envbtn"), p = E("envpanel"); if (!b || !p) return;
    on(b, "click", () => { const o = p.hidden; p.hidden = !o; b.setAttribute("aria-expanded", String(o)); });
    on(E("env-close"), "click", () => { p.hidden = true; b.setAttribute("aria-expanded", "false"); });
    on(E("env-toggle"), "click", () => api.setPaused(!paused));
    on(E("env-share"), "click", async () => {
      if (sharing) { api.stopShare(); return; }
      const r = await api.shareScreen(), msg = { cancelled: "Screen sharing was cancelled. Nothing was shared.", unsupported: "This browser cannot share a screen.", failed: "Screen sharing could not start.", "not-ready": "Room awareness is not running." }[r.why];
      if (!r.ok && msg && typeof toast === "function") toast(msg); draw();
    });
    on(document, "keydown", e => { if (e.key === "Escape" && !p.hidden) { p.hidden = true; b.setAttribute("aria-expanded", "false"); } });
  }

  /* ---------- public ---------- */
  api.armed = () => { const c = $("envconsent"); return !!(c && c.checked); };
  api.start = async function () {   // called when the interview clock starts
    if (api.active || !api.armed() || !C || !A) return false;
    try {
      api.on = true; base = Date.now(); eng = new C.Engine({ onEvent: safe(onEvent) }); gate = new C.NoteGate();
      const bar = E("envbtn"); if (bar) bar.hidden = false; bindUi();
      if (stream && stream.getVideoTracks().length) {
        const vt = stream.getVideoTracks()[0]; on(vt, "ended", () => { lost.cam = true; }); on(vt, "mute", () => { lost.cam = true; }); on(vt, "unmute", () => { lost.cam = false; });
        if (typeof Vis !== "undefined" && !Vis.run) { Vis.envOnly = true; startedVis = true; Vis.start($("me")); }   // face tracking was off: it runs for this feature only and its eye-contact numbers are not kept
      }
      bindAttention();
      let audio = false; try { audio = await startAudio(); } catch (e) { audio = false; }
      if (!audio) { try { if (ctx) ctx.close(); } catch (e) { } ctx = null; an = null; }
      ready = true; api.active = true; timers.push(setInterval(safe(tick), 1000)); setTimeout(() => { if (api.active && audio) loadMl().catch(() => { mlState = "unavailable"; }); }, 3000);
      setTimeout(() => { if (api.active && typeof VisionExtra !== "undefined" && stream && stream.getVideoTracks().length) VisionExtra.start($("me")); }, 5000);
      draw(); return true;
    } catch (e) { console.warn("[env] could not start", e); api.stop(); return false; }
  };
  /* ---------- browser attention: the page being hidden, the window losing focus, optional screen sharing ----------
     The browser only says THAT the page was hidden or unfocused, and for how long. It cannot say which tab or program was opened, and this code does not pretend to. */
  let sharing = null, hiddenInBlur = false;
  function bindAttention() {
    const t = () => now();
    const vis = () => { if (!eng) return; if (document.hidden) { hiddenInBlur = true; eng.attentionStart("tab_hidden", t()); } else { eng.attentionEnd("tab_hidden", t(), 1.5); } };
    const blur = () => { if (eng && !document.hidden) { hiddenInBlur = false; eng.attentionStart("window_blurred", t()); } };
    const focus = () => { if (!eng) return; if (eng.attentionOpen("window_blurred")) { if (hiddenInBlur) eng.attentionEnd("window_blurred", t(), 1e9); else eng.attentionEnd("window_blurred", t(), 3); } };
    on(document, "visibilitychange", safe(vis)); on(window, "blur", safe(blur)); on(window, "focus", safe(focus));
    if (document.hidden) eng.attentionStart("tab_hidden", t());
  }
  api.sharing = () => !!sharing;
  api.shareScreen = async function () {   // only ever called from the candidate pressing a button; the browser then asks them to choose what to share
    if (sharing || !api.active) return { ok: false, why: "not-ready" };
    if (!navigator.mediaDevices || !navigator.mediaDevices.getDisplayMedia) return { ok: false, why: "unsupported" };
    let s; try { s = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false }); } catch (e) { return { ok: false, why: e && e.name === "NotAllowedError" ? "cancelled" : "failed" }; }
    sharing = s; eng.attentionStart("screen_shared", now()); const tr = s.getVideoTracks()[0];
    // the shared picture is NOT analysed, recorded or uploaded: ReadyWise only notes that sharing was on, and for how long
    if (tr) tr.addEventListener("ended", () => api.stopShare(true));
    draw(); return { ok: true };
  };
  api.stopShare = function (ended) {
    if (!sharing) return; try { sharing.getTracks().forEach(x => x.stop()); } catch (e) { } sharing = null;
    if (eng) eng.attentionEnd("screen_shared", now(), 0); draw(); if (ended && typeof toast === "function") toast("Screen sharing ended");
  };
  api.setPaused = function (p) {
    if (!api.active) return; paused = !!p; const t = now();
    if (paused) { eng.closeAll(t); if (ownStream) ownStream.getAudioTracks().forEach(x => x.enabled = false); if (ctx) ctx.suspend().catch(() => { }); flush(3000, "off"); }
    else { if (ownStream) ownStream.getAudioTracks().forEach(x => x.enabled = true); if (ctx) ctx.resume().catch(() => { }); if (an) an.out = []; }
    draw();
  };
  api.flush = (ms) => flush(ms);
  api.finish = async function () {   // the interview is over: close what is still open, send the last events, release everything
    if (!api.active) return; const t = now(); try { ready = false; eng.closeAll(t); await flush(2500, "final"); } catch (e) { } api.stop();
  };
  api.stop = function () {
    ready = false; api.active = false; timers.forEach(clearInterval); timers = [];
    try { if (sharing) { sharing.getTracks().forEach(x => x.stop()); sharing = null; } } catch (e) { } try { if (typeof VisionExtra !== "undefined") VisionExtra.stop(); } catch (e) { }
    try { if (node) { node.port.onmessage = null; node.disconnect(); } if (src) src.disconnect(); if (sink) sink.disconnect(); if (ctx) ctx.close(); } catch (e) { }
    node = src = sink = ctx = an = null; if (ownStream) { ownStream.getTracks().forEach(t => t.stop()); ownStream = null; }
    try { if (ml && ml.close) ml.close(); } catch (e) { } ml = null; mlRing = [];
    listeners.forEach(([el, ev, fn]) => el.removeEventListener(ev, fn)); listeners = []; if (startedVis && typeof Vis !== "undefined") { Vis.stop(); startedVis = false; }
    const b = E("envbtn"); if (b) b.hidden = true; const p = E("envpanel"); if (p) p.hidden = true; api.on = false;
  };
  api.state = () => ({ events: eng ? eng.events : [], rows, ml: mlState });
  return api;
})();
