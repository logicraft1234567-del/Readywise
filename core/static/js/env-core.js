/* ReadyWise environmental events. Pure logic, no browser APIs, so it is tested in Node (node tests/js/env.test.js).

   Input: one observation per second from env.js (what the camera analysis and the audio analysis measured).
   Output: events. An event is one continuous occurrence (not one per second): it has a start, an end (null while it is still going on), a confidence, a severity
   (info, minor, major), a source (visual, audio, combined) and a plain description. Rules that stop one occurrence becoming many events:
     - a condition must hold for a minimum time before an event opens, and be gone for a minimum time before it closes;
     - if the same condition comes back within a few seconds of closing, the SAME event is reopened (a face flickering in and out is one event);
     - one-off happenings (a door, a person entering) have a cooldown per kind.
   Nothing here identifies anybody. Presence of another person is recorded as a fact with "info" severity; it is never described as misconduct. */
(function (root, factory) { if (typeof module === "object" && module.exports) module.exports = factory(); else root.EnvCore = factory(); })(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const SEV = { info: 0, minor: 1, major: 2 };
  const GESTURES = ["raised_hand", "open_palm", "pointing", "thumbs_up", "thumbs_down", "closed_fist", "middle_finger"];

  /* The catalogue. The server keeps the same list (core/services/environment.py) and refuses any kind that is not in it; tests/test_environment.py checks they match. */
  const KINDS = {
    candidate_absent:      { label: "Candidate out of view", source: "visual", sev: "minor" },
    camera_obstructed:     { label: "Camera blocked or covered", source: "visual", sev: "major" },
    camera_lost:           { label: "Camera disconnected", source: "visual", sev: "major" },
    poor_lighting:         { label: "Poor lighting", source: "visual", sev: "minor" },
    face_position:         { label: "Face partly out of frame or off-centre", source: "visual", sev: "minor" },
    multiple_faces:        { label: "More than one person in view", source: "visual", sev: "info" },
    person_entered:        { label: "Another person came into view", source: "visual", sev: "info", instant: true },
    person_left:           { label: "Another person left the view", source: "visual", sev: "info", instant: true },
    repeated_interruptions: { label: "Repeated interruptions by other people", source: "visual", sev: "minor", instant: true },
    background_movement:   { label: "Movement behind the candidate", source: "visual", sev: "info" },
    looking_away:          { label: "Head turned away from the screen", source: "visual", sev: "minor" },
    excessive_movement:    { label: "A lot of movement", source: "visual", sev: "info" },
    posture_change:        { label: "Significant change of posture or position", source: "visual", sev: "info", instant: true },
    loud_background_noise: { label: "Loud background noise", source: "audio", sev: "minor" },
    background_voices:     { label: "Background voices", source: "audio", sev: "minor" },
    multiple_voices:       { label: "Possibly more than one voice", source: "audio", sev: "minor" },
    music:                 { label: "Music playing", source: "audio", sev: "minor" },
    tv_radio:              { label: "Television or radio", source: "audio", sev: "minor" },
    traffic:               { label: "Traffic noise", source: "audio", sev: "info" },
    construction:          { label: "Construction or machinery noise", source: "audio", sev: "minor" },
    door:                  { label: "Door sound", source: "audio", sev: "info", instant: true },
    typing:                { label: "Keyboard typing", source: "audio", sev: "info" },
    steady_noise:          { label: "Constant fan or air-conditioning type noise", source: "audio", sev: "info" },
    sudden_noise:          { label: "Sudden loud noise", source: "audio", sev: "info", instant: true },
    mic_interference:      { label: "Microphone interference", source: "audio", sev: "major" },
    mic_lost:              { label: "Microphone disconnected", source: "audio", sev: "major" },
    tab_hidden:            { label: "Interview page was not in view", source: "browser", sev: "info" },
    window_blurred:        { label: "Interview window lost focus", source: "browser", sev: "info" },
    screen_shared:         { label: "Screen was shared", source: "browser", sev: "info" },
    phone_visible:         { label: "A phone was visible", source: "visual", sev: "info" },
    other_device_visible:  { label: "Another screen or laptop was visible", source: "visual", sev: "info" },
    gesture_raised_hand:   { label: "Raised hand", source: "visual", sev: "info" },
    gesture_open_palm:     { label: "Open palm", source: "visual", sev: "info" },
    gesture_pointing:      { label: "Pointing", source: "visual", sev: "info" },
    gesture_thumbs_up:     { label: "Thumbs up", source: "visual", sev: "info" },
    gesture_thumbs_down:   { label: "Thumbs down", source: "visual", sev: "info" },
    gesture_closed_fist:   { label: "Closed fist", source: "visual", sev: "info" },
    gesture_middle_finger: { label: "Middle-finger gesture", source: "visual", sev: "info" },
    people_and_voices:     { label: "Another person present and voices heard", source: "combined", sev: "minor" }
  };

  const fmtDur = s => s < 90 ? Math.round(s) + " s" : Math.floor(s / 60) + " min " + String(Math.round(s % 60)).padStart(2, "0") + " s";
  /* plain, non-accusing descriptions; the server writes its own from the same facts and never trusts text sent by the browser */
  function describe(ev) {
    const d = ev.end === null || ev.end === undefined ? null : Math.max(0, ev.end - ev.start), m = ev.meta || {}, dur = d === null ? "" : " for about " + fmtDur(d);
    if (ev.kind.indexOf("gesture_") === 0) { const sus = d !== null && d >= 2.5 ? "sustained" : "brief"; return "A " + KINDS[ev.kind].label.toLowerCase() + " was observed on camera" + dur + " (" + sus + "). It is recorded as an observation only and says nothing about the interview."; }
    switch (ev.kind) {
      case "tab_hidden": return "The interview page was not in view" + dur + ". The browser cannot say which other page or program was open.";
      case "window_blurred": return "The interview window was not the active window" + dur + ". The browser cannot say what was in front of it.";
      case "screen_shared": return "The candidate chose to share their screen" + dur + ".";
      case "phone_visible": return "An object that looks like a mobile phone was visible to the camera" + dur + ". A phone out of the camera view cannot be seen.";
      case "other_device_visible": return "Another screen or laptop appeared to be visible to the camera" + dur + ".";
      case "candidate_absent": return "The candidate was not visible on camera" + dur + ".";
      case "camera_obstructed": return "The camera picture was almost black and uniform, as if the camera was covered or blocked" + dur + ".";
      case "camera_lost": return "The camera stopped sending video" + dur + ".";
      case "poor_lighting": return (m.bright ? "The picture was overexposed" : "The picture was too dark for reliable face detection") + dur + ".";
      case "face_position": return "The face was partly outside the frame, too far or too close" + dur + ".";
      case "multiple_faces": return (m.max || 2) + " faces were visible at the same time" + dur + ". Presence alone says nothing about the interview.";
      case "person_entered": return "A further face appeared in the camera view (now " + (m.count || 2) + " visible).";
      case "person_left": return "A face left the camera view (now " + (m.count || 1) + " visible).";
      case "repeated_interruptions": return "Other people came into view " + (m.n || 3) + " times within ten minutes.";
      case "background_movement": return "There was movement in the background of the picture" + dur + ".";
      case "looking_away": return "The head stayed turned away from the screen" + dur + ". This has many ordinary causes, such as reading a note or thinking.";
      case "excessive_movement": return "The candidate moved around a lot" + dur + ".";
      case "posture_change": return "The candidate's position in the frame changed noticeably and stayed changed.";
      case "loud_background_noise": return "Background sound was loud compared with the candidate's voice" + dur + ", which can make speech harder to hear and transcribe.";
      case "background_voices": return "Speech that does not appear to be the candidate's was audible" + dur + " (a conversation, television or radio).";
      case "multiple_voices": return "The pitch pattern suggests more than one voice" + dur + ". This is an estimate, not proof.";
      case "music": return "Music was audible in the background" + dur + ".";
      case "tv_radio": return "A television or radio was audible in the background" + dur + ".";
      case "traffic": return "Traffic or vehicle noise was audible" + dur + ".";
      case "construction": return "Construction or machinery type noise was audible" + dur + ".";
      case "door": return "A sound like a door opening, closing or being knocked was heard.";
      case "typing": return "Keyboard typing sounds were audible" + dur + ".";
      case "steady_noise": return "A constant hum, fan or air-conditioning type noise was present" + dur + ".";
      case "sudden_noise": return "A sudden loud noise was heard.";
      case "mic_interference": return "The microphone signal was distorted or carried a constant buzz" + dur + ".";
      case "mic_lost": return "The microphone stopped sending audio" + dur + ".";
      case "people_and_voices": return "Another person was visible while other voices were heard" + dur + ".";
    }
    return KINDS[ev.kind] ? KINDS[ev.kind].label : ev.kind;
  }

  /* how severe an event is, which may grow while it continues */
  function severityOf(ev, t) {
    const dur = (ev.end === null ? t : ev.end) - ev.start, m = ev.meta || {};
    switch (ev.kind) {
      case "candidate_absent": return dur >= 20 ? "major" : "minor";
      case "loud_background_noise": return (m.peak || 0) >= 80 || dur >= 12 ? "major" : "minor";
      case "background_voices": return dur >= 25 ? "major" : "minor";
      case "people_and_voices": return dur >= 15 ? "major" : "minor";
      case "multiple_faces": return dur >= 90 ? "minor" : "info";
      case "looking_away": return "minor";   // never "major": looking away is not a violation
      case "tab_hidden": return dur >= 30 ? "minor" : "info";
      case "phone_visible": return dur >= 20 ? "minor" : "info";
    }
    return KINDS[ev.kind].sev;
  }

  class Engine {
    constructor(o) {
      this.o = Object.assign({ onEvent() { } }, o || {}); this.events = []; this.holds = {}; this.cool = {}; this.seq = 0; this.t = 0;
      this.pend = {}; this.win = { away: [], bg: [], mv: [] }; this.faces = { stable: null, cand: null, n: 0, max: 0 }; this.entries = []; this.base = null; this.postureSince = null;
    }
    /* ----- plumbing ----- */
    _new(kind, start, conf, meta, instant) {
      const k = KINDS[kind]; const ev = { cid: kind + "-" + Math.round(start * 10) + "-" + (++this.seq), kind, source: k.source, severity: k.sev, confidence: +clamp(conf, 0, 1).toFixed(2), start: +start.toFixed(1), end: instant ? +start.toFixed(1) : null, meta: Object.assign({}, meta), pub: -1e9, dirty: true };
      ev.severity = severityOf(ev, start); ev.desc = describe(ev); this.events.push(ev); return ev;
    }
    _touch(ev, t, conf, meta) {
      ev.confidence = +Math.max(ev.confidence, clamp(conf, 0, 1)).toFixed(2);
      if (meta) for (const k of Object.keys(meta)) ev.meta[k] = typeof meta[k] === "number" && typeof ev.meta[k] === "number" ? Math.max(ev.meta[k], meta[k]) : meta[k];
      const sev = severityOf(ev, t); const up = SEV[sev] > SEV[ev.severity]; if (up) { ev.severity = sev; this.o.onEvent(ev, "escalate"); }
      if (up || t - ev.pub >= 8) { ev.dirty = true; ev.pub = t; }
    }
    /* a condition that has to hold for minOn seconds to open, and be absent for minOff to close; coming back within mergeGap continues the same event */
    hold(kind, active, conf, t, meta, o) {
      o = Object.assign({ minOn: 3, minOff: 3, mergeGap: 15 }, o || {});
      const h = this.holds[kind] || (this.holds[kind] = { on: null, off: null, ev: null, lastEnd: -1e9 }), ev = h.ev;
      if (active) {
        h.off = null; if (h.on === null) h.on = t;
        if (ev && ev.end === null) { this._touch(ev, t, conf, meta); return ev; }
        if (t - h.on >= o.minOn) {
          if (ev && h.on - h.lastEnd <= o.mergeGap) { ev.end = null; ev.meta.merged = (ev.meta.merged || 0) + 1; ev.dirty = true; this._touch(ev, t, conf, meta); this.o.onEvent(ev, "reopen"); return ev; }
          const n = this._new(kind, Math.max(0, h.on - (o.back || 0)), conf, meta, false); h.ev = n; n.pub = t; this.o.onEvent(n, "open"); return n;
        }
      } else {
        h.on = null;
        if (ev && ev.end === null) { if (h.off === null) h.off = t; if (t - h.off >= o.minOff) { ev.end = +h.off.toFixed(1); ev.severity = severityOf(ev, ev.end); ev.desc = describe(ev); ev.dirty = true; h.lastEnd = h.off; this.o.onEvent(ev, "close"); } }
      }
      return null;
    }
    fire(kind, t, conf, meta, cooldown) {   // a one-off happening
      const last = this.cool[kind]; if (last !== undefined && t - last < (cooldown || 8)) return null; this.cool[kind] = t;
      const ev = this._new(kind, t, conf, meta, true); this.o.onEvent(ev, "instant"); return ev;
    }
    isOpen(kind) { const h = this.holds[kind]; return !!(h && h.ev && h.ev.end === null); }
    open(kind) { const h = this.holds[kind]; return h && h.ev && h.ev.end === null ? h.ev : null; }
    _win(name, t, v, span) { const w = this.win[name]; w.push([t, v]); while (w.length && t - w[0][0] > span) w.shift(); return w; }
    _avg(w) { return w.length ? w.reduce((a, x) => a + x[1], 0) / w.length : 0; }

    /* ----- one second of observations ----- */
    feed(obs) {
      const t = obs.t; this.t = t; const c = obs.cam, a = obs.aud;
      this._camera(t, c); this._audio(t, a);
      // combined: another person in view AND other voices heard at the same time
      const both = this.isOpen("multiple_faces") && (this.isOpen("background_voices") || this.isOpen("multiple_voices"));
      this.hold("people_and_voices", both, .55, t, null, { minOn: 3, minOff: 5, mergeGap: 20 });
    }
    _camera(t, c) {
      const live = !!(c && c.ok), lost = !!(c && c.lost), usable = live && !lost;
      this.hold("camera_lost", lost, .95, t, null, { minOn: 1.5, minOff: 2, mergeGap: 10 });
      const obstructed = usable && c.lum < 40 && c.lumStd < 4;
      this.hold("camera_obstructed", obstructed, .8, t, null, { minOn: 4, minOff: 2 });
      const ok = usable && !obstructed;
      this.hold("candidate_absent", ok && !c.visible, .85, t, null, { minOn: 6, minOff: 2, mergeGap: 15 });
      const dark = ok && c.lum < 55, bright = ok && c.lum > 225;
      this.hold("poor_lighting", dark || bright, dark ? clamp((55 - c.lum) / 30, .5, .95) : .6, t, bright ? { bright: 1 } : null, { minOn: 10, minOff: 4, mergeGap: 30 });
      this.hold("face_position", ok && c.visible && c.offCenter === true, .6, t, null, { minOn: 8, minOff: 4, mergeGap: 20 });
      // how many faces: the count must repeat on two readings before it is believed
      if (ok) {
        const n = c.faces | 0, f = this.faces;
        if (n === f.cand) f.n++; else { f.cand = n; f.n = 1; }
        if (f.n >= (f.stable !== null && n > f.stable ? 3 : 2) && n !== f.stable) {   // a new person needs three readings in a row; someone leaving, two
          const prev = f.stable; f.stable = n; f.max = Math.max(f.max, n);
          if (prev !== null && prev >= 1 && n > prev) { this.fire("person_entered", t, .6, { count: n }, 6); this.entries.push(t); this.entries = this.entries.filter(x => t - x <= 600); if (this.entries.length >= 3) this.fire("repeated_interruptions", t, .6, { n: this.entries.length }, 300); }
          else if (prev !== null && prev >= 2 && n < prev) this.fire("person_left", t, .6, { count: n }, 6);
        }
        this.hold("multiple_faces", f.stable !== null && f.stable >= 2, .6, t, { max: f.stable || 2 }, { minOn: 3, minOff: 3, mergeGap: 15 });
      } else this.hold("multiple_faces", false, 0, t);
      this._objects(t, ok ? c : null);
      // attention and movement: judged over a window, never from a single reading
      if (ok && c.visible) {
        const aw = this._win("away", t, c.away === true ? 1 : c.away === false ? 0 : null, 12).filter(x => x[1] !== null);
        this.hold("looking_away", aw.length >= 8 && this._avg(aw) >= .85, .6, t, null, { minOn: 1, minOff: 3, mergeGap: 10, back: 11 });   // the window needed about 11 s of evidence, so the event starts there
        const bgw = this._win("bg", t, c.bgMotion || 0, 6), mvw = this._win("mv", t, c.motion || 0, 10);
        this.hold("background_movement", c.faces <= 1 && bgw.length >= 5 && this._avg(bgw) > .03, .5, t, null, { minOn: 2, minOff: 4, mergeGap: 15 });
        this.hold("excessive_movement", mvw.length >= 8 && this._avg(mvw) > .05, .5, t, null, { minOn: 2, minOff: 4, mergeGap: 15 });
        if (c.pos) {   // posture: a lasting move of the face in the frame, against how this person sat in the last minute or so
          const p = c.pos; if (!this.base) this.base = { cx: p.cx, cy: p.cy, s: p.s };
          const b = this.base, dev = Math.hypot(p.cx - b.cx, p.cy - b.cy) + Math.abs(p.s - b.s) / (b.s || 1) * .5;
          if (dev > .15) { if (this.postureSince === null) this.postureSince = t; if (t - this.postureSince >= 4) { this.fire("posture_change", this.postureSince, .5, null, 60); this.base = { cx: p.cx, cy: p.cy, s: p.s }; this.postureSince = null; } }
          else { this.postureSince = null; const k = .02; b.cx += (p.cx - b.cx) * k; b.cy += (p.cy - b.cy) * k; b.s += (p.s - b.s) * k; }
        }
      } else { this.hold("looking_away", false, 0, t); this.hold("background_movement", false, 0, t); this.hold("excessive_movement", false, 0, t); this.postureSince = null; }
    }
    /* hands and objects: each reading is {g, conf} per hand, phone and device confidences. A gesture or object must persist before it becomes an event. */
    _objects(t, c) {
      const hands = c && Array.isArray(c.hands) ? c.hands : [];
      for (const g of GESTURES) {
        const best = hands.reduce((m, h) => h && h.g === g ? Math.max(m, +h.conf || 0) : m, 0), need = g === "middle_finger" ? .7 : .6;
        this.hold("gesture_" + g, best >= need, best, t, null, { minOn: g === "raised_hand" ? 1.5 : 1, minOff: 1.5, mergeGap: 6 });
      }
      const ph = c && +c.phone || 0, dv = c && +c.device || 0;
      this.hold("phone_visible", ph >= .5, ph, t, null, { minOn: 2, minOff: 3, mergeGap: 20 });
      this.hold("other_device_visible", dv >= .55, dv, t, null, { minOn: 4, minOff: 4, mergeGap: 30 });
    }
    /* browser attention: timestamps come straight from the page's own events, so a hidden tab (whose timers the browser slows right down) is still measured exactly.
       An occurrence is created when it ends, if it lasted at least minDur seconds. */
    attentionStart(kind, t) { if (this.pend[kind] === undefined) this.pend[kind] = t; }
    attentionEnd(kind, t, minDur) {
      const t0 = this.pend[kind]; if (t0 === undefined) return null; delete this.pend[kind];
      if (t - t0 < (minDur === undefined ? 1.5 : minDur)) return null;
      const ev = this._new(kind, t0, 1, null, false); this.o.onEvent(ev, "open"); ev.end = +t.toFixed(1); ev.severity = severityOf(ev, ev.end); ev.desc = describe(ev); ev.dirty = true; this.o.onEvent(ev, "close"); return ev;
    }
    attentionOpen(kind) { return this.pend[kind] !== undefined; }
    _audio(t, a) {
      const live = !!(a && a.ok), lost = !!(a && a.lost);
      this.hold("mic_lost", lost, .95, t, null, { minOn: 1.5, minOff: 2, mergeGap: 10 });
      const L = live && !lost ? a : null, lab = L ? L.labels || {} : {};
      this.hold("loud_background_noise", !!L && L.noiseLevel >= 65, L ? (L.noiseRef === "snr" ? .8 : .5) : 0, t, { peak: L ? L.noiseLevel : 0 }, { minOn: 4, minOff: 5, mergeGap: 20 });
      this.hold("background_voices", !!L && L.bgVoice && L.bgVoice.active, L && L.bgVoice ? L.bgVoice.conf : 0, t, null, { minOn: 4, minOff: 5, mergeGap: 30 });
      this.hold("multiple_voices", !!L && L.multi && L.multi.active, L && L.multi ? L.multi.conf : 0, t, null, { minOn: 3, minOff: 6, mergeGap: 30 });
      const lh = (kind, thr, o) => this.hold(kind, !!L && (lab[kind] || 0) >= thr, lab[kind] || 0, t, null, o);
      lh("music", .5, { minOn: 8, minOff: 6, mergeGap: 30 }); lh("tv_radio", .4, { minOn: 6, minOff: 6, mergeGap: 30 }); lh("traffic", .5, { minOn: 8, minOff: 6, mergeGap: 30 });
      lh("construction", .5, { minOn: 6, minOff: 6, mergeGap: 30 }); lh("typing", .55, { minOn: 3, minOff: 6, mergeGap: 20 }); lh("steady_noise", .4, { minOn: 25, minOff: 10, mergeGap: 60 });
      lh("mic_interference", .5, { minOn: 3, minOff: 6, mergeGap: 20 });   // distortion or constant buzz: the transcript may be unreliable
      if (L) for (const tr of L.transients || []) { if (tr.kind === "door") this.fire("door", t, tr.conf, null, 5); else if (tr.kind === "sudden_noise") this.fire("sudden_noise", t, tr.conf, null, 10); }
    }
    /* ----- ending ----- */
    closeAll(t) { for (const k of Object.keys(this.pend)) this.attentionEnd(k, t, k === "screen_shared" ? 0 : 1.5); for (const ev of this.events) if (ev.end === null) { ev.end = +Math.max(ev.start, t).toFixed(1); ev.severity = severityOf(ev, ev.end); ev.desc = describe(ev); ev.dirty = true; this.o.onEvent(ev, "close"); } }
    drain(force) { const out = []; for (const ev of this.events) if (ev.dirty) { ev.desc = describe(ev); out.push({ cid: ev.cid, kind: ev.kind, source: ev.source, severity: ev.severity, confidence: ev.confidence, start: ev.start, end: ev.end, meta: ev.meta }); ev.dirty = false; } return out; }
    openEvents() { return this.events.filter(e => e.end === null); }
  }

  /* ---------- telling the interviewer ----------
     Notes are short and neutral. Most things are NOT passed on: a person walking past, a glance away or a door closing change nothing about how a professional interviewer behaves.
     A note goes out only for something that really affects the conversation, once, with a cooldown, and never as an accusation. */
  const HEAD = "ROOM CONDITIONS NOTE (private, from the candidate's own device; never mention sensors, cameras, microphones or detection to the candidate; never accuse; keep acting as the interviewer; do not acknowledge this note aloud unless it tells you to say something, and otherwise carry on exactly where you were, staying silent if you are waiting for the candidate): ";
  const NOTE = {
    multiple_faces: ev => "Another person has been visible in the camera view for about " + Math.max(10, Math.round(ev._dur || 0)) + " seconds. This is not a violation and you must not suggest it is. At a natural pause you may ask once, neutrally and in your own words, whether the candidate is comfortable continuing in these circumstances. Do not ask who the person is and do not comment on them.",
    phone_visible: () => "An object that looks like a mobile phone is visible in the camera view. This is only an observation: the candidate may be using it for an ordinary reason, and a phone out of view cannot be seen. At a natural pause you may ask once, neutrally, something like: I noticed a mobile device in view, is there something related to the interview you need to look at? Never accuse and never assume.",
    other_device_visible: () => "Another screen or laptop appears to be visible in the camera view. It is only an observation and may be ordinary. Carry on; mention it only if the candidate seems to be reading from it, and then only neutrally.",
    gesture_raised_hand: () => "The candidate has raised a hand. They may want to speak or ask something: pause briefly and invite them to go ahead.",
    gesture_middle_finger: () => "The candidate was seen making a gesture that is commonly considered rude. It is only an observation: it may be accidental, or not meant for anyone on the panel. Do not react emotionally and do not accuse. Carry on professionally; if it is repeated or clearly meant for the panel you may say once, calmly, that you would like to keep the conversation professional.",
    candidate_absent: ev => "The candidate has been out of the camera view for about " + Math.max(10, Math.round(ev._dur || 0)) + " seconds. Do not comment on why. If they are also silent, say once, calmly: I can't see you on camera at the moment, could you check your camera? Otherwise carry on normally.",
    camera_obstructed: () => "The camera picture is blocked or covered. Say once, calmly, that you cannot see the candidate and ask them to check their camera, then carry on with the interview.",
    camera_lost: () => "The candidate's camera has stopped sending video. Say once, calmly, that you cannot see them and ask them to check their camera, then continue by voice.",
    mic_lost: () => "The candidate's microphone has stopped. If you hear nothing, say once that you cannot hear them and ask them to check their microphone.",
    mic_interference: () => "The microphone signal is distorted or carries a constant buzz, so what you hear and what is transcribed may be wrong. If something is unclear, ask them politely to repeat it; do not guess words.",
    loud_background_noise: ev => ev.severity === "major"
      ? "Loud background noise is interfering with the call. Say once, politely and in your own words: I am having some difficulty hearing you clearly. Could you please move somewhere quieter or reduce the background noise? Then continue. Treat anything you could not hear clearly as unclear, not as a weak answer."
      : "There is noticeable background noise, which may affect how clearly you hear the candidate. Ask them to repeat only if something is genuinely unclear. Do not mention the noise unless it gets worse.",
    background_voices: ev => "People talking in the background (or a television or radio) can be heard. Do not assume the speech is the candidate's: answer only to what the candidate says to you. " + (ev.severity === "major" ? "It has gone on for a while: you may politely say that you can hear other voices and ask whether they can find a quieter place." : "Carry on normally unless it continues."),
    multiple_voices: () => "The audio pattern suggests more than one voice, which is only an estimate. Do not accuse or ask who is there. Pay attention to who is answering you, and carry on normally.",
    people_and_voices: ev => "Another person appears to be present and other voices are audible. This is not a violation and you must not suggest it is. " + (ev.severity === "major" ? "It has lasted a while: you may politely say that there seems to be some interruption and ask whether they would like a moment to find a quieter place." : "Carry on normally."),
    repeated_interruptions: () => "Other people have come into the candidate's view several times. Carry on normally. If it keeps disrupting the conversation you may offer, once, to pause while they sort it out.",
    music: () => "Music can be heard in the background and may affect audio clarity. Carry on; mention it only if it prevents you hearing the candidate.",
    tv_radio: () => "A television or radio can be heard in the background and may affect audio clarity. Carry on; mention it only if it prevents you hearing the candidate.",
    construction: () => "Construction or machinery type noise can be heard and may affect audio clarity. Carry on; ask the candidate to repeat only what you could not hear."
  };
  const RESOLVED = { candidate_absent: "The candidate is back in view. Carry on normally and do not comment on the absence.", camera_obstructed: "The camera is working again. Carry on normally.", camera_lost: "The camera is working again. Carry on normally.", mic_lost: "The microphone is working again. Carry on normally.", loud_background_noise: "The background noise has eased. Carry on normally." };
  /* persistent conditions are told only after they have lasted this long (seconds) */
  const AFTER = { multiple_faces: 12, phone_visible: 4, other_device_visible: 20, gesture_raised_hand: 0, gesture_middle_finger: 0, background_voices: 8, multiple_voices: 12, people_and_voices: 8, music: 15, tv_radio: 12, construction: 12, loud_background_noise: 0, candidate_absent: 0, mic_interference: 0 };

  /* told when an occurrence ENDS, because that is when the interviewer can act on it */
  const ON_CLOSE = {
    tab_hidden: ev => (ev.end - ev.start) >= 10 ? "The candidate's interview page was inactive for about " + Math.round(ev.end - ev.start) + " seconds and they have just come back. Do not accuse and do not assume why. If it happened in the middle of an answer, calmly invite them to continue where they left off. If the page has now been inactive several times, you may ask once, neutrally, whether they needed to look something up." : null,
    window_blurred: ev => (ev.end - ev.start) >= 20 ? "The candidate's interview window was not the active window for about " + Math.round(ev.end - ev.start) + " seconds. Do not accuse and do not assume why. Carry on, and invite them to continue if they were mid-answer." : null,
  };
  class NoteGate {   // decides what to tell the interviewer, and when; every call returns a list of strings (usually empty)
    constructor(o) { this.o = Object.assign({ cooldown: 90 }, o || {}); this.sent = {}; this.said = {}; }
    _mk(kind, ev) { const f = NOTE[kind]; if (!f) return null; ev._dur = (this.t || 0) - ev.start; return HEAD + f(ev); }
    onEvent(ev, phase, t) {
      this.t = t; const out = [];
      if (phase === "instant") { if (NOTE[ev.kind] && (AFTER[ev.kind] === undefined || AFTER[ev.kind] === 0)) this._try(ev, t, out, false); return out; }
      if (phase === "open" && AFTER[ev.kind] === 0 && (ev.kind !== "candidate_absent" || ev.severity === "major")) this._try(ev, t, out, false);
      if (phase === "escalate" && NOTE[ev.kind] && ev.severity === "major") this._try(ev, t, out, true);
      if (phase === "close" && ON_CLOSE[ev.kind]) { const m = ON_CLOSE[ev.kind](ev); if (m) { this.lastAny = t; out.push(HEAD + m); } return out; }
      if (phase === "close" && RESOLVED[ev.kind] && this.said[ev.cid] && ev.severity !== "info") { out.push(HEAD + RESOLVED[ev.kind]); }
      return out;
    }
    tick(engine, t) {   // persistent events become worth mentioning once they have lasted long enough
      this.t = t; const out = [];
      for (const ev of engine.openEvents()) { const need = AFTER[ev.kind]; if (need > 0 && !this.said[ev.cid] && t - ev.start >= need && NOTE[ev.kind]) this._try(ev, t, out, false); }
      return out;
    }
    _try(ev, t, out, bypass) {
      const last = this.sent[ev.kind]; if (!bypass && last !== undefined && t - last < this.o.cooldown) return;
      if (!bypass && ev.severity !== "major" && this.lastAny !== undefined && t - this.lastAny < 15) return;   // one thing at a time: a lower-priority note waits behind the last one
      this.lastAny = t;
      const s = this._mk(ev.kind, ev); if (!s) return; this.sent[ev.kind] = t; this.said[ev.cid] = true; out.push(s);
    }
  }

  return { KINDS, SEV, GESTURES, Engine, NoteGate, describe, severityOf, fmtDur, HEAD };
});
