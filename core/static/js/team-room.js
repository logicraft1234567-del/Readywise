/* A team interview on several devices.
   The coordinator's room (room.js) runs the panel. Everybody else joins from their own device: it plays the panel, shows the transcript and records that person's answer.
   One person has the FLOOR at a time. The panel gives it to whoever it addresses by name, and the coordinator can hand it to anyone with the buttons above the status line.
   A teammate's answer goes to the server; the coordinator's room picks it up and the panel carries on. Needs room.js (WR, phase, cap, playVoice, startAnswer, logMsg ...). */

let MATE = false, FLOOR = null, remoteTimer = null;
let mateTimer = null, mateLast = 0, mateQ = [], mateSpeaking = false, mateCatch = true, mateAwaiting = false, mateAnswered = false, mateFloor = null;
const fmtClock = sec => String(Math.floor(sec / 60)).padStart(2, "0") + ":" + String(sec % 60).padStart(2, "0");

/* ---------- the coordinator's room ---------- */
function onFloor(f) { FLOOR = f; drawFloor(); }
function drawFloor() {
  const box = $("floor"); if (!box || !WR.team || !WR.coord) return;
  if (!FLOOR) { const c = (WR.people || []).find(p => p.role === "Coordinator"); if (c) FLOOR = { id: c.id, name: c.name, me: true }; }
  const here = (WR.people || []).filter(p => !p.skipped); if (here.length < 2) { box.hidden = true; return; }
  box.innerHTML = "<span>Answering now:</span>" + here.map(p => `<button type="button" class="rm-chip${FLOOR && FLOOR.id === p.id ? " on" : ""}" data-floor="${p.id}" aria-pressed="${!!(FLOOR && FLOOR.id === p.id)}">${esc(p.name)}${p.me ? " (you)" : ""}</button>`).join("");
  box.hidden = false;
}
document.addEventListener("click", e => { const b = e.target.closest && e.target.closest("[data-floor]"); if (b) chooseFloor(+b.dataset.floor); });
async function chooseFloor(uid) {
  if (FLOOR && FLOOR.id === uid && phase !== "remote") return;
  try { const d = await post(`/room/${SID}/team/floor/`, { user: uid }); onFloor(d.floor); } catch (e) { toast(e.message, true); return; }
  if (phase === "answering" || phase === "remote") { endRemote(); startAnswer(); }   // the new floor holder answers the question that is open now
}
/* people who join late show up in the coordinator's room without a refresh */
let hostPoll = null, knownIn = null;
function startHostRefresh() {
  clearInterval(hostPoll); knownIn = new Set((WR.people || []).filter(p => !p.skipped).map(p => p.id));
  hostPoll = setInterval(async () => {
    if (ending) { clearInterval(hostPoll); return; }
    try {
      const r = await fetch(`/room/${SID}/lobby/`, { headers: { Accept: "application/json" } }); if (!r.ok) return; const st = await r.json();
      (st.people || []).filter(p => !p.skipped && !knownIn.has(p.id)).forEach(p => { knownIn.add(p.id); toast(`${p.name} joined the interview.`); });
      WR = st; drawFloor();
    } catch (e) { }
  }, 6000);
}
function endRemote() { clearInterval(remoteTimer); const l = $("send") && $("send").querySelector("span"); if (l) l.textContent = "Done"; }
function takeFloorBack() { const c = (WR.people || []).find(p => p.role === "Coordinator"); if (c) chooseFloor(c.id); }
function hostRemote() {
  if (!WR.team || !WR.coord || !FLOOR || FLOOR.me) return false;
  clearInterval(answerTimer); $("limitbox").textContent = ""; phase = "remote";   // set before the microphone closes, so what it recorded is not treated as an answer
  if (cap) cap.close(); setSpeaker(null); answerStart = Date.now(); $("send").disabled = false; const l = $("send").querySelector("span"); if (l) l.textContent = "Take over";
  setState(`${FLOOR.name} is answering from their own device. Press Take over to answer yourself.`);
  clearInterval(remoteTimer); remoteTimer = setInterval(takeRemote, 1000); return true;
}
async function takeRemote() {
  if (phase !== "remote" || ending) { clearInterval(remoteTimer); return; }
  try {
    const d = await post(`/room/${SID}/team/take/`, {}); if (!d.text || phase !== "remote") return;
    endRemote(); phase = "thinking"; logMsg(d.name, d.text, "c"); caption(d.text, true); miss = 0; next(d.text, d.tag || undefined, d.id);
  } catch (e) { }
}

/* ---------- a teammate's device ---------- */
function mateBegin() {
  if (MATE) return; MATE = true; stopLobby(); document.body.classList.add("in-room");
  ALLOW_INT = false; AUTO = $("autosend") ? $("autosend").checked : AUTO; $("setup").classList.add("hidden"); $("live").classList.remove("hidden"); buildStage(); layoutSquares();
  if (stream && stream.getVideoTracks().length) $("me").srcObject = stream; else $("pip").classList.add("nocam");
  document.querySelectorAll("#live .rm-btn.end, #stopbtn").forEach(b => b.hidden = true);   // only the coordinator ends the interview or interrupts the panel
  if (cap) cap.close(); setState("Joining the interview…"); icons();
  matePoll(); mateTimer = setInterval(matePoll, 1200);
}
async function matePoll() {
  try {
    const r = await fetch(`/room/${SID}/team/feed/?after=${mateLast}`, { headers: { Accept: "application/json" } }); if (!r.ok) return; const d = await r.json();
    mateFloor = d.floor; if (d.elapsed != null && $("clock")) $("clock").textContent = fmtClock(d.elapsed);
    for (const t of d.turns) {
      mateLast = Math.max(mateLast, t.id);
      if (t.role === "interviewer") { logMsg(t.speaker.name + ", " + t.speaker.position, t.text, "i"); caption(t.text); mateAwaiting = true; mateAnswered = false; if (!mateCatch) mateQ.push(t); }
      else { mateAwaiting = false; if (t.by !== d.me) { logMsg(t.name, t.text, "c"); caption(t.text, true); } }
    }
    mateCatch = false;
    if (d.ended) return mateEnded();
    mateReact();
  } catch (e) { }
}
function mateReact() {
  if (mateSpeaking) return;
  if (mateQ.length) {   // the panel's next words, in order, with the same voices as the coordinator hears
    const t = mateQ.shift(), p = PANEL.find(x => x.id === t.speaker.id) || t.speaker; mateSpeaking = true; setState(p.name + " is speaking"); setSpeaker(p.id); caption(t.text);
    playVoice(p, { turn_id: t.id }, t.text, () => { setSpeaker(null); mateSpeaking = false; mateReact(); }); return;
  }
  const mine = mateFloor && mateFloor.me, busy = ["answering", "transcribing", "thinking"].includes(phase);
  if (phase === "answering" && !mine) { phase = "waiting"; clearInterval(answerTimer); $("limitbox").textContent = ""; if (cap) cap.close(); $("typebox").classList.remove("show"); }   // the coordinator gave the floor to someone else
  if (mateAwaiting && !mateAnswered && mine && !busy) { startAnswer(); return; }
  if (!busy) setState(mateAwaiting && mateFloor ? (mine ? "Your turn." : `${mateFloor.name} is answering. Listen in.`) : "Listening to the panel…");
}
async function mateNext(answer, tag) {
  phase = "waiting"; mateAnswered = true; setState("Sent to the panel. Waiting for the next question…"); $("send").disabled = true; $("pip").classList.remove("talking"); $("mestate").textContent = "Ready";
  try { await post(`/room/${SID}/team/answer/`, { text: (answer || "").trim() || "(no answer given)", tag }); }
  catch (e) { toast(e.message, true); phase = "idle"; mateAnswered = false; mateReact(); }
}
function mateEnded() {
  clearInterval(mateTimer); stopSpeech(); setState("The interview has ended."); caption("The interview has ended. Taking you back to the workspace…");
  setTimeout(() => { location.href = `/w/${WSID}/#interview`; }, 3500);
}
