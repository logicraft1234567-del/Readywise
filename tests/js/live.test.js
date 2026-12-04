/* The live panel: mock Gemini sockets drive core/static/js/live.js in a sandbox.
   Checks: a hand-over gives the colleague the floor at once (no waiting for the previous speaker), the colleague receives the WHOLE conversation and what is settled,
   the previous speaker's last words are still saved under THEIR name, and leaked model narration never reaches the record. Run: node --test tests/js/live.test.js */
const test = require("node:test"), assert = require("node:assert"), fs = require("fs"), path = require("path"), vm = require("vm");
const src = fs.readFileSync(path.join(__dirname, "../../core/static/js/live.js"), "utf8");

function sandbox(agenda) {
  const socks = [], posts = [], logs = [], el = () => ({ classList: { toggle() { }, add() { }, remove() { } }, style: {}, textContent: "", checked: true, lastChild: { textContent: "" }, remove() { }, querySelector: () => null, scrollTop: 0 });
  class WS { constructor(u) { this.url = u; this.readyState = 0; this.sent = []; socks.push(this); setTimeout(() => { this.readyState = 1; this.onopen && this.onopen(); }, 0); }
    send(s) { const m = JSON.parse(s); this.sent.push(m); if (m.setup) setTimeout(() => this.onmessage({ data: JSON.stringify({ setupComplete: {} }) }), 0); } close() { this.readyState = 3; } 
    emit(o) { return this.onmessage({ data: JSON.stringify(o) }); } }
  const ctx = () => ({ state: "running", currentTime: 0, sampleRate: 16000, destination: {}, resume: async () => { }, close() { }, createGain: () => ({ connect() { }, gain: {} }), createAnalyser: () => ({ connect() { }, fftSize: 0, getByteTimeDomainData() { } }),
    createBuffer: (c, n) => ({ duration: n / 24000, getChannelData: () => new Float32Array(n) }), createBufferSource: () => ({ connect() { }, start() { }, stop() { } }), createMediaStreamSource: () => ({ connect() { }, disconnect() { } }), audioWorklet: { addModule: async () => { } } });
  const g = { console, setTimeout, clearTimeout, setInterval, clearInterval, Date, JSON, Math, Promise, Uint8Array, Int16Array, Float32Array, atob, btoa, encodeURIComponent, WebSocket: WS, requestAnimationFrame: () => 1, cancelAnimationFrame() { },
    $: id => el(), SID: 7, PANEL: [{ id: 1, name: "Victoria", position: "Venture Partner", gender: "f" }, { id: 2, name: "Peter", position: "Finance Director", gender: "m" }], STAGES: [], BENCH: false,
    toast() { }, buildStage() { }, layoutSquares() { }, setSpeaker() { }, bars() { }, caption() { }, logMsg: () => el(), setState() { }, camOff: false, stream: { getAudioTracks: () => [{}] }, finish() { }, t0: Date.now(), openBench() { },
    AudioContext: function () { return ctx(); }, AudioWorkletNode: function () { return { port: {}, connect() { }, disconnect() { } }; }, MediaStream: function () { }, Blob: function () { }, URL: { createObjectURL: () => "blob:x" },
    document: { createElement: () => ({ getContext: () => ({}) }), hidden: false, body: { classList: { add() { }, remove() { } } }, getElementById: () => el() },
    post: async (url, body) => { posts.push({ url, body }); if (url.endsWith("/live/token/")) return { model: "m", limit_s: 1800, voices: [{ id: 1, name: "Victoria", position: "Venture Partner", voice: "Kore", token: "t1" }, { id: 2, name: "Peter", position: "Finance Director", voice: "Puck", token: "t2" }], opening: "Begin." };
      if (url.endsWith("/live/agenda/")) return Object.assign({ ok: true, seq: 0, focus: "FOCUS, area 1 of 3: Traction.", owner: 1, n: 3, index: 1, mode: "normal", facts: "ALREADY SETTLED ON THIS CALL: the candidate asked to be called Mike." }, agenda || {}); return {}; } };
  g.window = g; vm.createContext(g); vm.runInContext(src + "\nthis.Live = Live;", g); return { g, socks, posts };
}
const wait = ms => new Promise(r => setTimeout(r, ms));
const say = (s, role, text) => s.emit({ serverContent: { [role === "me" ? "inputTranscription" : "outputTranscription"]: { text } } });

test("hand-over is immediate, complete and attributed correctly", async () => {
  const { g, socks, posts } = sandbox(); const L = g.Live; await L.prepare(); assert.ok(L.isReady()); assert.equal(socks.length, 2);
  assert.ok(await L.tryStart()); const [A, B] = socks; assert.ok(A.sent.some(m => m.realtimeInput && m.realtimeInput.text === "Begin."), "the lead opens");
  say(A, "iv", "Hello Mike, I'm Victoria. What problem do you solve?"); say(A, "me", "We make slides into 3D videos so students remember what they learn in class"); A.emit({ serverContent: { turnComplete: true } });
  say(A, "iv", "Thanks. Peter, over to you."); await wait(20);
  const before = B.sent.length; const t0 = Date.now();
  A.emit({ toolCall: { functionCalls: [{ id: "1", name: "pass_to", args: { colleague: "Peter" } }] } }); await wait(60);
  const yt = B.sent.slice(before).map(m => m.realtimeInput && m.realtimeInput.text).find(t => t && t.startsWith("YOUR TURN"));
  assert.ok(yt, "Peter was given the floor"); assert.ok(Date.now() - t0 < 500, "without waiting for Victoria's audio to finish");
  assert.match(yt, /We make slides into 3D videos/, "he gets the whole conversation"); assert.match(yt, /Hello Mike, I'm Victoria/); assert.match(yt, /called Mike/, "and what is settled"); assert.match(yt, /FOCUS, area 1 of 3/);
  assert.match(yt, /Nobody is welcomed or introduced again|nobody is welcomed or introduced again/i);
  // Victoria's last words arrive after the switch: still hers, and never Peter's
  say(A, "iv", " Good luck."); A.emit({ serverContent: { turnComplete: true } }); say(B, "iv", "Hi, Peter here. How did you size the survey?"); B.emit({ serverContent: { turnComplete: true } }); await wait(1700);
  const saved = posts.filter(p => p.url.endsWith("/live/turns/")).flatMap(p => p.body.turns).filter(t => t.role === "interviewer");
  assert.ok(saved.some(t => t.speaker === 1 && /Good luck/.test(t.text)), "Victoria's tail is saved under Victoria"); assert.ok(saved.some(t => t.speaker === 2 && /How did you size/.test(t.text)));
  assert.ok(!saved.some(t => t.speaker === 2 && /Good luck/.test(t.text)));
  L.stop && await L.stop();
});

test("the model narrating its own instructions never reaches the transcript", async () => {
  const { g, socks, posts } = sandbox(); const L = g.Live; await L.prepare(); await L.tryStart(); const [A] = socks;
  say(A, "iv", "I am silent and yield the floor."); A.emit({ serverContent: { turnComplete: true } });
  say(A, "iv", "Walk me through your numbers."); A.emit({ serverContent: { turnComplete: true } }); await wait(1700);
  const saved = posts.filter(p => p.url.endsWith("/live/turns/")).flatMap(p => p.body.turns);
  assert.ok(!saved.some(t => /yield the floor/.test(t.text))); assert.ok(saved.some(t => /Walk me through/.test(t.text))); L.stop && await L.stop();
});

test("when the agenda says the next area belongs to a colleague, the speaker is told to hand over; nothing is asked twice", async () => {
  const { g, socks } = sandbox({ seq: 1, owner: 2, index: 2, focus: "FOCUS, area 2 of 3: Risk." }); const L = g.Live; await L.prepare(); await L.tryStart(); const [A] = socks;
  say(A, "iv", "What problem do you solve?"); say(A, "me", "We make slides into 3D videos so students remember what they learn in class"); A.emit({ serverContent: { turnComplete: true } }); await wait(80);
  const told = A.sent.map(m => m.realtimeInput && m.realtimeInput.text).filter(t => t && t.startsWith("SYSTEM:"));
  assert.equal(told.length, 1, "told once"); assert.match(told[0], /handing over to Peter/); assert.match(told[0], /area 2 of 3/);
  await wait(200); assert.equal(A.sent.map(m => m.realtimeInput && m.realtimeInput.text).filter(t => t && t.startsWith("SYSTEM:")).length, 1, "not repeated while the hand-over is under way"); L.stop && await L.stop();
});
