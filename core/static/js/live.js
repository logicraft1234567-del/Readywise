/* ReadyWise live voice, with a real panel. Every interviewer has their OWN Gemini Live session (own key where there are enough keys, own voice, own part of the plan).
   The microphone goes straight to Google over a WebSocket using one-session tokens minted by the server (the real keys never reach the browser).
   A small coordinator in this file decides who has the floor, so only ONE interviewer speaks at a time: the candidate's audio and camera pictures go only to the
   interviewer who holds the floor; the others are silent until they are handed the floor with the conversation so far. Interviewers hand over to each other with the
   pass_to tool after saying a short hand-over line, and the coordinator makes sure everybody speaks. The written transcript is saved by the server for the report only.
   Relies on globals from room.js: $, post, toast, SID, PANEL, buildStage, layoutSquares, setSpeaker, bars, caption, logMsg, setState, camOff, stream, finish, t0. */
const Live = (() => {
  const URL_BASE = "wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1alpha.GenerativeService.BidiGenerateContentConstrained?access_token=";
  const IN_RATE = 16000, OUT_RATE = 24000, CHUNK = 640;   // 40 ms of 16 kHz audio per message
  let inCtx = null, outCtx = null, node = null, mic = null, outGain = null, outAn = null, inAn = null;
  let meta = null, voices = [], active = null, closing = false, stopping = false, nextT = 0, raf = 0, frameT = null, timers = [];
  let acc = [], pos = 0, out = [], cur = null, pending = [], posting = false, srcs = new Set(), speaking = false, history = [];
  let queue = [], awaiting = false, awaitT = 0, lastVoice = 0, ivCount = 0, factUntil = 0, askingTask = false, taskDone = false, taskTries = 0;
  let pendingHand = null, floorAt = 0, floorExch = 0, forced = false, lastOutAt = 0, handGuard = 0, floorWatch = 0, forceGuard = 0, handing = false;
  let boostUntil = 0;
  let prev = null, prevUntil = 0, activeOutAt = 0, agendaOn = false, agendaState = null, facts = "", seenSeq = -1;   /* prev: the interviewer who has just handed over, whose last words are still arriving; agenda*: the server's one-by-one coverage plan; facts: what is already settled (name, introductions) */
  const LEAK = /\b(i am|i'm) (silent|staying silent)\b|\byield(ing)? the floor\b|\bthe (user|system) (requested|asked|told) (that )?(me|i)\b|\bsystem prompt\b|\b(end_interview|pass_to)\b|\bno further action\b/i;   // the model narrating its own instructions is never part of the record
  const api = { active: false };
  /* hooks for the environmental awareness feature (env.js): it can ask who is speaking, hand the interviewer a short private note, and ask for pictures more often for a while */
  api.speakingNow = () => speaking || Date.now() - lastOutAt < 700;
  api.candidateTalking = () => Date.now() - lastVoice < 1200;
  api.boostFrames = ms => { boostUntil = Math.max(boostUntil, Date.now() + ms); };
  api.note = text => { if (!api.active || stopping || closing) return; queue = queue.filter(q => q.kind !== "env").slice(0, 3); enqueue(text, "env"); };   // at most one waiting note; sent only when everyone is quiet
  const sendV = (v, o) => { if (v && v.ws && v.ws.readyState === 1) v.ws.send(JSON.stringify(o)); };
  const send = o => sendV(active, o);   // the candidate and the system talk only to whoever holds the floor
  const b64 = u8 => { let s = ""; for (let i = 0; i < u8.length; i += 0x8000) s += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000)); return btoa(s); };
  const sleep = ms => new Promise(r => setTimeout(r, ms));

  /* ---------- microphone: any sample rate in, 16 kHz 16-bit PCM out, sent to the interviewer who holds the floor ---------- */
  function onMic(f32) {
    for (let i = 0; i < f32.length; i++) acc.push(f32[i]);
    const ratio = inCtx.sampleRate / IN_RATE;
    while (pos + ratio <= acc.length) {
      const a = Math.floor(pos), b = Math.max(a + 1, Math.floor(pos + ratio)); let s = 0; for (let i = a; i < b; i++) s += acc[i];
      out.push(s / (b - a)); pos += ratio;
    }
    const k = Math.floor(pos); if (k > 0) { acc = acc.slice(k); pos -= k; }
    while (out.length >= CHUNK) {
      const pcm = new Int16Array(CHUNK); for (let i = 0; i < CHUNK; i++) { const v = Math.max(-1, Math.min(1, out[i])); pcm[i] = v < 0 ? v * 0x8000 : v * 0x7fff; }
      out = out.slice(CHUNK);
      send({ realtimeInput: { audio: { data: b64(new Uint8Array(pcm.buffer)), mimeType: "audio/pcm;rate=16000" } } });
    }
  }
  async function startMic() {
    inCtx = new (window.AudioContext || window.webkitAudioContext)(); if (inCtx.state === "suspended") await inCtx.resume();
    const code = `class C extends AudioWorkletProcessor{process(i){const c=i[0]&&i[0][0];if(c)this.port.postMessage(c.slice(0));return true}}registerProcessor("rw-cap",C)`;
    await inCtx.audioWorklet.addModule(URL.createObjectURL(new Blob([code], { type: "text/javascript" })));
    mic = inCtx.createMediaStreamSource(new MediaStream(stream.getAudioTracks()));   // the same tracks as the Mute button controls
    node = new AudioWorkletNode(inCtx, "rw-cap"); node.port.onmessage = e => onMic(e.data);
    inAn = inCtx.createAnalyser(); inAn.fftSize = 512; const mute = inCtx.createGain(); mute.gain.value = 0;
    mic.connect(node); mic.connect(inAn); node.connect(mute); mute.connect(inCtx.destination);
  }

  /* ---------- the interviewers' voices: 24 kHz PCM chunks queued back to back (only the interviewer with the floor is ever played) ---------- */
  function startOut() {
    outCtx = new (window.AudioContext || window.webkitAudioContext)({ sampleRate: OUT_RATE }); outGain = outCtx.createGain(); outAn = outCtx.createAnalyser(); outAn.fftSize = 512;
    outGain.connect(outAn); outAn.connect(outCtx.destination); nextT = 0;
    if (outCtx.state === "suspended") outCtx.resume().catch(() => { });   // some browsers start the speaker context suspended; the interviewer must be audible
  }
  function play(b64data, v) {
    const bin = atob(b64data), u8 = new Uint8Array(bin.length); for (let i = 0; i < bin.length; i++) u8[i] = bin.charCodeAt(i);
    const i16 = new Int16Array(u8.buffer, 0, Math.floor(u8.length / 2)), buf = outCtx.createBuffer(1, i16.length, OUT_RATE), ch = buf.getChannelData(0);
    for (let i = 0; i < i16.length; i++) ch[i] = i16[i] / 0x8000;
    const s = outCtx.createBufferSource(); s.buffer = buf; s.connect(outGain); nextT = Math.max(nextT, outCtx.currentTime + 0.03); s.start(nextT); nextT += buf.duration;
    s.own = v.id; srcs.add(s); s.onended = () => { srcs.delete(s); const nx = srcs.values().next().value; if (nx) setSpeaker(nx.own); else idle(); }; lastOutAt = Date.now(); if (v === active) activeOutAt = lastOutAt;
    if (!speaking) { speaking = true; setSpeaker(v.id); setState(v.name + " is speaking"); }
  }
  function idle() { if (!speaking) return; speaking = false; setSpeaker(null); if (!stopping) setState("Listening…"); }
  function cutVoice() { srcs.forEach(s => { s.onended = null; try { s.stop(); } catch (e) { } }); srcs.clear(); nextT = 0; idle(); }   // the candidate spoke over the interviewer
  async function waitQuiet(max) { const end = Date.now() + max; while ((srcs.size || speaking) && Date.now() < end) await sleep(150); }

  /* ---------- the two indicators: speaking and listening ---------- */
  function level(an) { const d = new Uint8Array(an.fftSize); an.getByteTimeDomainData(d); let s = 0; for (const v of d) { const x = (v - 128) / 128; s += x * x; } return Math.sqrt(s / d.length); }
  function loop() {
    if (outAn && active) bars(active.id, speaking ? Math.min(1, level(outAn) * 4) : 0);
    if (inAn) { const lv = typeof muted !== "undefined" && muted ? 0 : level(inAn), on = lv > .04; $("pip").classList.toggle("talking", on); if (on) lastVoice = Date.now(); $("mestate").textContent = on ? "Speaking" : "Listening"; if (typeof levelLive === "function") levelLive(lv); }
    raf = requestAnimationFrame(loop);
  }

  /* ---------- transcript: kept for the report and shown in the side panel; every interviewer turn is saved under the interviewer who spoke it ---------- */
  function frag(role, text, v) {
    v = v || active; if (!text) return; if (cur && (cur.role !== role || (role === "interviewer" && cur.speaker !== v.id))) endTurn();
    if (!cur) cur = { role, speaker: role === "interviewer" ? v.id : null, who: role === "candidate" ? "Candidate" : v.name, text: "", node: logMsg(role === "candidate" ? "You" : v.name + ", " + v.position, "", role === "candidate" ? "c" : "i") };
    cur.text += text; const t = cur.text.replace(/\s+/g, " ").trim(); cur.node.lastChild.textContent = t; caption(t, role === "candidate"); $("msgs").scrollTop = 1e9;
  }
  function endTurn() {
    if (!cur) return; const role = cur.role, t = cur.text.replace(/\s+/g, " ").trim(), who = cur.who, sp = cur.speaker;
    if (t && role === "interviewer" && LEAK.test(t)) { try { cur.node.remove(); } catch (e) { } cur = null; return; }   // not words spoken to the candidate: keep it out of the transcript
    if (t) { pending.push(role === "interviewer" ? { role, text: t, speaker: sp } : { role, text: t }); history.push({ who, text: t.slice(0, 700) }); if (history.length > 150) history.shift(); } cur = null; const saving = flush(); if (role === "candidate" && t) saving.then(() => pollAgenda()).catch(() => { });   // right after an answer is saved the agenda is refreshed: who owns the next area, and what is now settled
    if (t && role === "candidate") { lastCand = t; floorExch++; factUntil = Date.now() + 45000; if (buildAsked && askSent && !buildAnswered && ivCount > askIv) { buildAnswered = true; askingTask = false; maybeTask(t); } }   // a verified correction may arrive in the next few seconds
    if (t && role === "interviewer") { ivCount++; const v = voices.find(x => x.id === sp); if (v) v.spoke = (v.spoke || 0) + 1; maybeTask(); }
  }
  async function flush() {
    if (posting || !pending.length) return; posting = true; const batch = pending.splice(0, 20);
    try { await post(`/room/${SID}/live/turns/`, { turns: batch }); } catch (e) { pending.unshift(...batch); }
    posting = false; if (pending.length && !stopping) setTimeout(flush, 1500);
  }

  /* ---------- the floor: who speaks next ---------- */
  const others = () => voices.filter(v => v !== active);
  const nextVoice = () => others().find(v => !v.spoke) || voices[(voices.indexOf(active) + 1) % voices.length];
  function handoverText(to, first) {
    const ctx = history.map(h => h.who + ": " + h.text).join("\n").slice(-9000);   // everything said on the call, not a sample of it
    return "YOUR TURN. You now have the floor. Everyone stays in the meeting; nobody is welcomed or introduced again. The whole conversation so far (private context, never read it out):\n" + (ctx || "(nothing yet)") + "\n"
      + (facts ? facts + "\n" : "") + (agendaState && agendaState.focus ? agendaState.focus + "\n" : "")
      + (first ? "This is the first time you speak: say in ONE short sentence who you are and your role. " : "") + "Then react in a few words to the candidate's last answer if it is relevant and ask ONE question for the FOCUS area. Keep it to one to three short sentences, then stop and listen. You keep the floor until you hand over.";
  }
  async function doHandover(to, textOverride, early) {   // move the microphone and the camera to the next interviewer and give them the floor with the conversation so far. early: do not wait for the previous speaker's hand-over line to finish playing; the colleague's first words are queued behind it, so there is no silence between them
    if (handing || stopping || !to || to === active) return; handing = true; const from = active; pendingHand = null; clearTimeout(handGuard); clearTimeout(forceGuard);
    try {
      if (!early) await waitQuiet(8000); if (stopping) return;
      try { await ensureOpen(to); } catch (e) { toast(to.name + " could not join the call. " + from.name + " will carry on.", true); sendV(from, { realtimeInput: { text: "Your colleague could not join. Carry on with the interview yourself." } }); return; }
      active = to; prev = from; prevUntil = Date.now() + 10000; if (agendaState) seenSeq = agendaState.seq; floorAt = Date.now(); floorExch = 0; forced = false; awaiting = true; clearTimeout(awaitT); awaitT = setTimeout(() => { awaiting = false; }, 20000);
      if (!speaking) setSpeaker(null); setState(to.name + " is up next…");
      sendV(to, { realtimeInput: { text: textOverride || handoverText(to, !to.spoke) } });
      clearTimeout(floorWatch); floorWatch = setTimeout(async () => {   // the colleague never answered: take the floor back so the interview does not go silent
        if (stopping || active !== to || activeOutAt > floorAt || closing) return; toast(to.name + " did not respond. " + from.name + " will carry on.", true);
        active = from; floorAt = Date.now(); floorExch = 0; sendV(from, { realtimeInput: { text: "Your colleague could not take the floor. Carry on with the interview yourself, with your next question." } });
      }, 18000);
    } finally { handing = false; }
  }
  function askHandover(why, target) {   // the coordinator tells the speaker to hand over; if the model does not do it, the coordinator does it
    if (forced || closing || pendingHand || voices.length < 2) return; forced = true; const to = target || nextVoice();
    send({ realtimeInput: { text: `SYSTEM: ${why} Say ONE very short natural line (under ten words) handing over to ${to.name}, then call the pass_to tool with colleague "${to.name}". Do not ask the candidate anything first.` } }); awaiting = true; clearTimeout(awaitT); awaitT = setTimeout(() => { awaiting = false; }, 20000);
    clearTimeout(forceGuard); forceGuard = setTimeout(() => { if (!stopping && !closing && active && !handing && forced) doHandover(to); }, 22000);
  }
  function floorPolicy() {   // every interviewer gets to speak: hand over after a few exchanges, or when somebody still has not spoken
    if (agendaOn) return;   // the server's agenda decides who speaks next; this time-based rule is only the fallback when it is not available
    if (stopping || closing || voices.length < 2 || speaking || awaiting || handing || pendingHand || (typeof BENCH !== "undefined" && BENCH) || Date.now() - lastVoice < 2500) return;
    const held = (Date.now() - floorAt) / 1000, el = (Date.now() - t0) / 1000, unspoken = others().some(v => !v.spoke);
    if (floorExch >= 3 || (held > 170 && floorExch >= 1) || (unspoken && el > meta.limit_s * .25 && floorExch >= 1)) askHandover("Your time with the candidate is up.");
  }

  /* ---------- messages from Gemini ---------- */
  let lastCand = "", endReason = "", endGuard = 0;
  function asksToEnd(t) {   // only a clear request to stop, in a short sentence of their own; "I finished the migration" inside a real answer never counts
    t = String(t || "").replace(/\s+/g, " ").trim(); if (!t || t.split(" ").length > 14) return false;
    return /^\W*(ok(ay)?|alright|so|well|yes|yeah|please)?\W*(i'?m|i am|we'?re|we are)\s+(done|finished)(\s+now|\s+here|\s+for\s+today|\s+with\s+(this|the)\s+(interview|meeting|call))?\W*$/i.test(t) || /\b(end|stop|finish|wrap\s+up)\s+(the|this)\s+(interview|meeting|call|session)\b/i.test(t) || /^\W*(ok(ay)?|alright|so|well|please)?\W*(let'?s|can\s+we|could\s+we|may\s+we|i\s+want\s+to|i\s+would\s+like\s+to|i'?d\s+like\s+to|i\s+need\s+to)\s+(stop|end|finish|wrap\s+up)(\s+now|\s+here|\s+this|\s+for\s+today)?\W*$/i.test(t);
  }
  function onTool(v, calls) {
    for (const fc of calls) {
      const reply = (result, note) => sendV(v, { toolResponse: { functionResponses: [{ id: fc.id, name: fc.name, response: note ? { result, note } : { result } }] } });
      const a = fc.args || {};
      if (fc.name === "pass_to") {   // a colleague is given the floor, but only after the speaker has finished the hand-over line
        const to = voices.find(x => x.name === a.colleague && x !== v);
        if (v !== active || closing || !to) { reply("refused", closing ? "The interview is closing. Do not hand over." : "That colleague is not available. Carry on yourself."); continue; }
        if (floorExch < 1) { reply("refused", "You have not heard the candidate answer yet. Ask your question and listen first."); continue; }
        reply("ok"); pendingHand = to; clearTimeout(handGuard); doHandover(to, undefined, true); handGuard = setTimeout(() => { if (pendingHand) doHandover(pendingHand); }, 9000); continue;   // the hand-over line has already been spoken (its audio is queued), so the colleague gets the floor now; the guard only covers a failed start
      }
      if (fc.name !== "end_interview") { reply("unknown tool"); continue; }
      const el = (Date.now() - t0) / 1000, wants = asksToEnd(lastCand);
      const ok = a.reason === "finished" ? (wants || el >= meta.limit_s * .8) : a.reason === "unprofessional" ? (a.severe === true || a.warned_before === true) : false;   // the same rules the standard interview uses
      if (!ok || v !== active) { reply("refused", a.reason === "unprofessional" ? "Give the candidate one calm professional warning first, then continue the interview." : "The interview is not finished. Continue with your next question."); continue; }
      reply("ok"); endReason = a.reason; closing = true; pendingHand = null; clearTimeout(endGuard); endGuard = setTimeout(() => finish(false, endReason), 15000);   // normally the end follows the spoken goodbye; this only covers a missing turnComplete
    }
  }
  function onMsg(v, m) {
    if (m.sessionResumptionUpdate && m.sessionResumptionUpdate.newHandle) v.handle = m.sessionResumptionUpdate.newHandle;
    if (m.goAway) { v.stale = true; if (v === active) reconnect(v); return; }
    if (m.toolCall && m.toolCall.functionCalls) onTool(v, m.toolCall.functionCalls);
    const tail = v === prev && Date.now() < prevUntil;   // the interviewer who just handed over: the end of their last line is still arriving and must be heard and saved under their name
    if (v !== active && !tail) return;   // otherwise only the interviewer with the floor is heard, shown and saved
    const c = m.serverContent; if (!c) return;
    if (c.interrupted && v === active) { cutVoice(); endTurn(); }
    if (c.modelTurn && c.modelTurn.parts) c.modelTurn.parts.forEach(p => { if (p.inlineData && p.inlineData.data && !stopping) play(p.inlineData.data, v); });
    if (c.inputTranscription && c.inputTranscription.text && v === active) frag("candidate", c.inputTranscription.text, v);
    if (c.outputTranscription && c.outputTranscription.text) frag("interviewer", c.outputTranscription.text, v);
    if (c.turnComplete) {
      if (v !== active) { if (cur && cur.speaker === v.id) endTurn(); return; }
      awaiting = false; endTurn();
      if (closing) setTimeout(() => { const wait = () => srcs.size ? setTimeout(wait, 300) : finish(false, endReason); wait(); }, 800);
      else if (pendingHand) { const to = pendingHand; setTimeout(() => doHandover(to), 400); }
    }
  }
  function connect(v, resume) {
    return new Promise((res, rej) => {
      const sock = new WebSocket(URL_BASE + encodeURIComponent(v.token)); let ready = false;
      const t = setTimeout(() => { if (!ready) { try { sock.close(); } catch (e) { } rej(new Error("The live voice did not answer in time.")); } }, 10000);
      sock.onopen = () => sock.send(JSON.stringify({ setup: Object.assign({ model: "models/" + meta.model }, resume && v.handle ? { sessionResumption: { handle: v.handle } } : {}) }));
      sock.onmessage = async ev => {
        let m; try { m = JSON.parse(typeof ev.data === "string" ? ev.data : await ev.data.text()); } catch (e) { return; }
        if (m.setupComplete && !ready) { ready = true; clearTimeout(t); v.ws = sock; v.stale = false; res(); return; }
        if (ready) onMsg(v, m);
      };
      sock.onerror = () => { if (!ready) { clearTimeout(t); rej(new Error("The live voice could not connect.")); } };
      sock.onclose = () => { if (!ready) { clearTimeout(t); rej(new Error("The live voice closed the connection.")); } else if (sock === v.ws) { v.ws = null; if (v === active && !stopping) reconnect(v); } };   // an idle interviewer reconnects only when they are given the floor
    });
  }
  async function ensureOpen(v) { if (v.ws && v.ws.readyState === 1 && !v.stale) return; await reopen(v); }
  async function reopen(v) {   // a fresh one-session token for this interviewer only, then resume their session
    const old = v.ws; v.ws = null; if (old) { old.onclose = null; try { old.close(); } catch (e) { } }
    const r = await post(`/room/${SID}/live/token/`, { iv: v.id }); const fresh = (r.voices || []).find(x => x.id === v.id); if (!fresh) throw new Error("No token."); v.token = fresh.token; await connect(v, true);
  }
  let reconnecting = false;
  async function reconnect(v) {
    if (reconnecting || stopping) return; reconnecting = true; setState("Reconnecting…");
    try { await reopen(v); setState("Listening…"); }
    catch (e) { toast("The live voice connection was lost. Press End interview to finish; what was said is saved.", true); setState("Connection lost."); }
    reconnecting = false;
  }

  /* ---------- written messages to the model, sent only when it is quiet and the candidate is not speaking, so nobody is cut off ---------- */
  function enqueue(text, kind, front, run) { const it = { text, kind, run }; if (front) queue.unshift(it); else queue.push(it); }
  function pump() {
    if (!queue.length || awaiting || speaking || stopping || handing || pendingHand || reconnecting || !active || !active.ws || active.ws.readyState !== 1 || Date.now() - lastVoice < 1500) return;
    const it = queue.shift(); if (it.run) { try { it.run(); } catch (e) { } }
    send({ realtimeInput: { text: it.text } }); awaiting = true; clearTimeout(awaitT); awaitT = setTimeout(() => { awaiting = false; }, 20000);
  }
  let stageBusy = false;
  async function pollStage() {   // assessment stages: the server says when a new part of the interview begins, and sets the hands-on task of a task stage
    if (STAGES.length < 2 || stageBusy || closing || stopping) return; stageBusy = true;
    try {
      const r = await post(`/room/${SID}/live/stage/`, {}); if (!r || !r.staged) return;
      const q = $("qlabel"); if (q && !(typeof BENCH !== "undefined" && BENCH)) q.textContent = `${r.stage.label} · ${r.stage.i} of ${r.stage.n}`;
      if (r.text && !closing && !stopping) enqueue(r.text, "stage");
      const ch = r.challenge; if (ch && !closing && !stopping) {
        enqueue(`HANDS-ON TASK. You are now giving the candidate a hands-on task. It has just appeared on their screen (title: "${ch.title}"). Say this to them in your own natural words, at most 50 words, and do not read the task out: ${ch.spoken}\nThen stop talking and stay quiet while they work. Ask no question until they submit.`, "task", true, () => openBench(ch));
      }
    } catch (e) { }
    stageBusy = false;
  }
  async function pollAgenda() {   // every dimension of the rubric is tested, one area at a time, in order. The owner of the current area has the floor; the server also tells us what is already settled
    if (stopping || closing || reconnecting) return;
    let r; try { r = await post(`/room/${SID}/live/agenda/`, { floor: active ? active.id : null }); } catch (e) { return; }
    if (!r || !r.ok) return; agendaOn = true; agendaState = r; if (r.facts) facts = r.facts;
    if (!r.focus || r.seq === seenSeq || handing || pendingHand || awaiting || speaking || Date.now() - lastVoice < 2500) return;   // applied when everyone is quiet; tried again on the next poll
    const to = voices.find(v => v.id === r.owner);
    if (to && to !== active && voices.length > 1) { if (floorExch < 1 || forced) return; askHandover(`The next area, area ${r.index} of ${r.n}, belongs to ${to.name}.`, to); return; }
    if (!to && !r.all_done && voices.length > 1) return;
    seenSeq = r.seq; enqueue(r.focus, "focus", true);
  }
  function keepWarm() {   // every interviewer stays connected for the whole interview, so a hand-over never has to wait for a reconnect
    if (stopping || closing || handing) return;
    voices.forEach(v => { if (v === active || v.warming) return; if (!v.ws || v.ws.readyState !== 1 || v.stale) { v.warming = true; reopen(v).catch(() => { }).finally(() => { v.warming = false; }); } });
  }
  async function pollFacts() {   // the fact-check runs on the server; a wrong or implausible claim is passed to the interviewer who holds the floor, once
    if (stopping || Date.now() > factUntil || queue.some(q => q.kind === "fact")) return;
    try { const r = await post(`/room/${SID}/live/facts/`, {}); if (r && r.text) enqueue(r.text, "fact"); } catch (e) { }
  }

  /* ---------- hands-on task ---------- */
  let buildAsked = false, askSent = false, askIv = 0, buildAnswered = false;
  async function maybeTask(ans) {   // ans: the candidate's reply to "would you like a short coding exercise?" (only when research could not tell and the interviewer asked)
    if (STAGES.length > 1 || taskDone || askingTask || closing || stopping || (ans === undefined && (ivCount < 4 || buildAsked)) || taskTries >= 6 || (typeof BENCH !== "undefined" && BENCH)) return;
    askingTask = true; taskTries++;
    try {
      const r = await post(`/room/${SID}/live/challenge/`, ans === undefined ? {} : { answer: ans }); if (r.final) taskDone = true;
      if (r.ask && !closing && !stopping) { buildAsked = true; enqueue("OPTIONAL CODING EXERCISE. In your own natural words and in one short sentence, ask the candidate whether they would like a short coding exercise of about five minutes. Say it is optional. Then stop and wait for their answer. If they say no, say a brief friendly okay and carry on with your normal questions.", "task", true, () => { askSent = true; askIv = ivCount; }); }
      const ch = r.challenge; if (ch && !closing && !stopping) {
        enqueue(`HANDS-ON TASK. You are now giving the candidate a hands-on task. It has just appeared on their screen (title: "${ch.title}"). Say this to them in your own natural words, at most 50 words, and do not read the task out: ${ch.spoken}\nThen stop talking and stay quiet while they work. Ask no question until they submit.`,
          "task", true, () => openBench(ch));
      }
    } catch (e) { }
    askingTask = false;
  }
  api.submit = async function (text) {   // the candidate pressed Submit solution
    try { await post(`/room/${SID}/live/turns/`, { turns: [{ role: "candidate", text, build: true }] }); } catch (e) { toast("Your solution could not be saved. Press Submit again.", true); return; }
    enqueue("THE CANDIDATE SUBMITTED THEIR SOLUTION to the hands-on task. Their work, exactly as submitted, including the result of any automatic checks:\n" + text.slice(0, 3500)
      + "\nReview it like a real interviewer: react to something concrete in it and ask ONE question about a trade-off, an edge case or how they would improve it. Do not praise it and do not rewrite it for them.", "submit", true);
  };

  /* ---------- camera: one small picture per second, only while the camera is on, sent to whoever holds the floor ---------- */
  function startFrames() {   // pictures go to the interviewer who holds the floor: every second normally, or every 2.5 s when environmental awareness is on and nothing is happening (it asks for more pictures when something changes)
    const cv = document.createElement("canvas"), g = cv.getContext("2d");
    const step = () => {
      frameT = setTimeout(() => {
        if (stopping) return;
        if (!((typeof camOff !== "undefined" && camOff) || document.hidden || !active || !active.ws || active.ws.readyState !== 1)) {
          const v = $("me"); if (v.videoWidth) { cv.width = 480; cv.height = Math.round(480 * v.videoHeight / v.videoWidth); g.drawImage(v, 0, 0, cv.width, cv.height); send({ realtimeInput: { video: { data: cv.toDataURL("image/jpeg", .6).split(",")[1], mimeType: "image/jpeg" } } }); }
        }
        step();
      }, (typeof Env !== "undefined" && Env.active && Date.now() > boostUntil) ? 2500 : 1000);
    };
    step();
  }

  /* ---------- the closing: the lead closes the meeting for everyone ---------- */
  async function startClosing() {
    if (closing || stopping) return; closing = true; pendingHand = null; clearTimeout(forceGuard);
    const text = "Time check: about 90 seconds remain. You are closing the interview for the whole panel: wrap up now with a brief closing remark, thank the candidate, say what happens next, and say goodbye. Ask no new question, not even 'do you have any questions'.";
    if (active !== voices[0]) await doHandover(voices[0], "YOUR TURN. " + text); else send({ realtimeInput: { text } });
  }

  /* ---------- public ---------- */
  /* The panel is connected BEFORE the candidate presses Enter: prepare() runs in the lobby (step 4), so when the room opens every interviewer is already
     there, listening, and the first one speaks as soon as the countdown ends. Nothing is sent to the models and the microphone is not streamed until then. */
  let prepared = null, fullPanel = null;
  const dropVoices = () => { voices.forEach(v => { if (v.ws) { v.ws.onclose = null; try { v.ws.close(); } catch (e) { } v.ws = null; } }); voices = []; active = null; };
  const keepPanel = () => { const keep = voices.map(v => PANEL.find(p => p.id === v.id) || Object.assign({ gender: "m" }, v)); PANEL.length = 0; keep.forEach(p => PANEL.push(p)); };
  api.prepare = function (onVoice) {
    if (prepared) return prepared.promise;
    const rec = { failed: false, at: Date.now() }; fullPanel = PANEL.slice();
    rec.promise = (async () => {
      const box = $("liveconsent"); if (!box || !box.checked) throw new Error("The live voice is off.");
      if (!stream || !stream.getAudioTracks().length) throw new Error("The live voice needs your microphone.");
      meta = await post(`/room/${SID}/live/token/`, {}); const list = meta.voices && meta.voices.length ? meta.voices : [Object.assign({}, meta.lead, { token: meta.token })];
      voices = list.map(x => Object.assign({ spoke: 0, ws: null, handle: null, stale: false }, x));
      const res = await Promise.allSettled(voices.map(v => connect(v, false).then(() => { if (onVoice) onVoice(v.id, true); }, e => { if (onVoice) onVoice(v.id, false); throw e; })));
      if (res[0].status === "rejected") throw res[0].reason;   // the lead must be there; a colleague who cannot join is simply left out
      voices = voices.filter((v, i) => res[i].status === "fulfilled"); keepPanel(); return true;
    })();
    rec.promise.catch(() => { rec.failed = true; dropVoices(); });
    prepared = rec; return rec.promise;
  };
  api.discard = function () {   // the candidate went back from the last lobby step: hang up quietly and restore the panel
    if (api.active) return; dropVoices(); prepared = null;
    if (fullPanel) { PANEL.length = 0; fullPanel.forEach(p => PANEL.push(p)); fullPanel = null; }
  };
  api.failed = () => !!(prepared && prepared.failed);
  api.isReady = () => !!(prepared && !prepared.failed && voices.length);
  api.warm = async function () {   // called from the Enter click, where the browser allows audio: opens the microphone and speaker so nothing is left to start later
    try { if (!prepared || prepared.failed) return; if (!outCtx) startOut(); if (!inCtx) await startMic(); } catch (e) { }
  };
  api.tryStart = async function () {
    const box = $("liveconsent"); if (!box || !box.checked) { api.discard(); return false; }
    if (!stream || !stream.getAudioTracks().length) { api.discard(); toast("The live voice needs your microphone. Using the standard interview."); return false; }
    try {
      if (prepared && prepared.failed) throw new Error("The live voice is unavailable.");
      const late = !prepared; await api.prepare();   // connects now only if the lobby did not already do it
      if (!outCtx) startOut(); if (!inCtx) await startMic();
      const n0 = voices.length; await Promise.all(voices.map(v => ensureOpen(v).catch(() => { v.dead = true; })));   // a socket that went quiet while waiting is reopened here
      if (!voices.length || voices[0].dead) throw new Error("The live voice connection dropped.");
      voices = voices.filter(v => !v.dead); active = voices[0];
      if (late || voices.length !== n0) { keepPanel(); buildStage(); layoutSquares(); }
    } catch (e) { dropVoices(); cleanup(); prepared = null; toast((e && e.message ? e.message : "The live voice is unavailable") + " Using the standard interview."); return false; }
    api.active = true; document.body.classList.add("live-on"); setState("Listening…"); floorAt = Date.now(); floorExch = 0; active.spoke = 0;
    send({ realtimeInput: { text: meta.opening } }); pollAgenda(); startFrames(); raf = requestAnimationFrame(loop); timers.push(setInterval(pump, 600), setInterval(pollFacts, 4000), setInterval(pollStage, 6000), setInterval(floorPolicy, 4000), setInterval(pollAgenda, 4000), setInterval(keepWarm, 12000));
    const lim = meta.limit_s; timers.push(setTimeout(startClosing, Math.max(30, lim - 90) * 1000));
    timers.push(setTimeout(() => finish(), (lim + 75) * 1000));   // safety net if the closing never completes
    return true;
  };
  function cleanup() {
    cancelAnimationFrame(raf); clearInterval(frameT); clearTimeout(frameT); timers.forEach(t => { clearTimeout(t); clearInterval(t); }); timers = []; queue = []; [awaitT, handGuard, floorWatch, forceGuard, endGuard].forEach(clearTimeout);
    voices.forEach(v => { if (v.ws) { v.ws.onclose = null; try { v.ws.close(); } catch (e) { } v.ws = null; } });
    try { if (node) node.disconnect(); if (mic) mic.disconnect(); } catch (e) { }
    [inCtx, outCtx].forEach(c => { try { c && c.close(); } catch (e) { } }); inCtx = outCtx = node = mic = null; srcs.clear(); api.active = false; document.body.classList.remove("live-on");
  }
  api.stop = async function () {
    stopping = true; endTurn(); cleanup();
    for (let i = 0; i < 20 && (posting || pending.length); i++) { if (!posting) flush(); await sleep(250); }   // the last words are saved before the evaluation starts
  };
  return api;
})();
