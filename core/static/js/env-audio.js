/* ReadyWise environmental audio analysis. Runs entirely in the browser on contiguous blocks of microphone samples; nothing here uploads audio.

   What this file really is: a set of measured signal features (level, spectrum shape, pitch, rhythm of the loudness envelope, clipping, hum) and rules that turn them
   into sound classes. It is NOT a trained neural network. The rules were checked against synthetic signals (node tests/js/env.test.js) and need tuning on real rooms.
   env.js can add a trained classifier (YAMNet through MediaPipe) when the browser can download it; both feed the same output, so this file alone is a complete fallback.

   Limits that no rule-based code can remove: a television, a radio and people talking in the next room all look like "speech that is not the candidate"; separating them
   needs the trained classifier. Two voices at once are estimated from pitch clusters, which is a hint (confidence is capped), never proof of a second speaker.

   Analyzer.push(block, ctx) takes one block (Float32Array, any length that is a power of two between 512 and 4096, normally 2048) and
   ctx = { ivSpeaking: the interviewer's voice is playing, candTurn: the candidate is expected to be speaking }.
   Analyzer.summary() is called about once a second and returns the current picture. */
(function (root, factory) { if (typeof module === "object" && module.exports) module.exports = factory(); else root.EnvAudio = factory(); })(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
  const db = x => 20 * Math.log10(x + 1e-9);
  const pct = (arr, p) => { if (!arr.length) return NaN; const s = arr.slice().sort((a, b) => a - b); return s[Math.min(s.length - 1, Math.floor(p * s.length))]; };
  const median = arr => pct(arr, .5);

  /* ---------- FFT (radix 2, forward, in place) ---------- */
  const _fft = {};
  function fftFor(n) {
    if (_fft[n]) return _fft[n];
    const levels = Math.round(Math.log2(n)), rev = new Uint16Array(n), cos = new Float64Array(n / 2), sin = new Float64Array(n / 2);
    for (let i = 0; i < n; i++) { let x = i, r = 0; for (let j = 0; j < levels; j++) { r = (r << 1) | (x & 1); x >>= 1; } rev[i] = r; }
    for (let i = 0; i < n / 2; i++) { cos[i] = Math.cos(2 * Math.PI * i / n); sin[i] = Math.sin(2 * Math.PI * i / n); }
    const hann = new Float64Array(n); for (let i = 0; i < n; i++) hann[i] = .5 - .5 * Math.cos(2 * Math.PI * i / (n - 1));
    const run = (re, im) => {
      for (let i = 0; i < n; i++) { const j = rev[i]; if (j > i) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
      for (let size = 2; size <= n; size <<= 1) {
        const half = size >> 1, step = n / size;
        for (let i = 0; i < n; i += size) for (let j = i, k = 0; j < i + half; j++, k += step) {
          const l = j + half, tre = re[l] * cos[k] + im[l] * sin[k], tim = -re[l] * sin[k] + im[l] * cos[k];
          re[l] = re[j] - tre; im[l] = im[j] - tim; re[j] += tre; im[j] += tim;
        }
      }
    };
    return (_fft[n] = { run, hann, re: new Float64Array(n), im: new Float64Array(n) });
  }

  /* ---------- one block -> features ---------- */
  function pitch(x, sr) {   // normalised autocorrelation on a decimated copy; returns { f0, harm } (f0 = 0 when there is no clear pitch)
    const d = Math.max(1, Math.round(sr / 12000)), n = Math.floor(x.length / d), y = new Float64Array(n), fs = sr / d;
    for (let i = 0; i < n; i++) { let s = 0; for (let j = 0; j < d; j++) s += x[i * d + j]; y[i] = s / d; }
    let m = 0; for (let i = 0; i < n; i++) m += y[i]; m /= n; for (let i = 0; i < n; i++) y[i] -= m;
    const lo = Math.floor(fs / 400), hi = Math.min(n - 2, Math.floor(fs / 70)); let r0 = 0; for (let i = 0; i < n; i++) r0 += y[i] * y[i]; if (r0 < 1e-12) return { f0: 0, harm: 0 };
    let best = 0, bl = 0; const r = new Float64Array(hi + 2);
    for (let l = lo - 1; l <= hi + 1; l++) { let s = 0; for (let i = 0; i + l < n; i++) s += y[i] * y[i + l]; r[l] = s / r0 * (n / (n - l)); }   // the factor undoes the shrinking overlap
    for (let l = lo; l <= hi; l++) if (r[l] > best && r[l] >= r[l - 1] && r[l] >= r[l + 1]) { best = r[l]; bl = l; }
    if (!bl) return { f0: 0, harm: 0 };
    const a = r[bl - 1], b = r[bl], c = r[bl + 1], den = a - 2 * b + c, off = den ? .5 * (a - c) / den : 0;
    return { f0: fs / (bl + off), harm: clamp(best, 0, 1) };
  }

  function features(x, sr) {
    const n = x.length, F = fftFor(n); let sum = 0, peak = 0, clip = 0, zc = 0, prev = 0;
    for (let i = 0; i < n; i++) { const v = x[i]; sum += v * v; const a = Math.abs(v); if (a > peak) peak = a; if (a >= .98) clip++; if (i && (v >= 0) !== (prev >= 0)) zc++; prev = v; F.re[i] = v * F.hann[i]; F.im[i] = 0; }
    const rms = Math.sqrt(sum / n); F.run(F.re, F.im);
    const bins = n / 2, bw = sr / n, P = new Float64Array(bins); let tot = 0, low = 0, mid = 0, high = 0, cen = 0, cenW = 0, lg = 0, am = 0, lgN = 0;
    for (let k = 1; k < bins; k++) {
      const f = k * bw, p = F.re[k] * F.re[k] + F.im[k] * F.im[k]; P[k] = p; if (f < 40) continue; tot += p;
      if (f < 300) low += p; else if (f < 3400) mid += p; else high += p;
      if (f >= 100 && f <= 8000) { cen += f * p; cenW += p; lg += Math.log(p + 1e-12); am += p; lgN++; }
    }
    const flat = lgN ? Math.exp(lg / lgN) / (am / lgN + 1e-12) : 1;
    let hum = 0; if (tot > 0) { let kb = 1, pb = 0; for (let k = 1; k < bins && k * bw < 400; k++) if (P[k] > pb) { pb = P[k]; kb = k; } const fb = kb * bw, share = (P[kb - 1] + P[kb] + P[kb + 1]) / tot; if (share > .5 && ((fb >= 40 && fb <= 70) || (fb >= 90 && fb <= 130))) hum = share; }   // mains hum: nearly all the energy sits in one low bin at 50/60 Hz or its double
    const p = rms > 1e-4 ? pitch(x, sr) : { f0: 0, harm: 0 };
    return { rms, db: db(rms), peak, clip: clip / n, zcr: zc / n, low: tot ? low / tot : 0, mid: tot ? mid / tot : 0, high: tot ? high / tot : 0, centroid: cenW ? cen / cenW : 0, flat, hum, f0: p.f0, harm: p.harm };
  }

  /* ---------- the analyser ---------- */
  class Analyzer {
    constructor(sampleRate, o) {
      this.sr = sampleRate; this.o = Object.assign({ keep: 700 }, o || {}); this.dt = 0; this.t = 0; this.n = 0;
      this.fr = [];          // recent frames: { t, db, mid, ..., iv (interviewer speaking), sp (speech-like) }
      this.cand = [];        // levels (dB) of loud speech-like frames while the candidate was expected to speak
      this.trans = []; this.pending = []; this.out = []; this.clicks = [];
      this.lastLoudCand = -1e9; this.lastIv = -1e9;
    }
    isSpeechLike(f, floorDb) { return f.mid >= .45 && f.db >= floorDb + 6 && ((f.harm >= .35 && f.f0 >= 75 && f.f0 <= 420) || (f.zcr >= .03 && f.zcr <= .25 && f.flat < .35)); }
    /* the room's quiet level: it drops at once when the sound drops (every pause between words) and climbs back only very slowly, so music or a fan that starts later still stands out */
    floorDb() { return this.n < 10 ? -70 : this._fl; }
    push(block, ctx) {
      ctx = ctx || {}; const f = features(block, this.sr); this.dt = block.length / this.sr; this.n++; this.t += this.dt; f.t = this.t;
      f.iv = !!ctx.ivSpeaking; if (f.iv) this.lastIv = this.t;
      if (this._fl === undefined) this._fl = f.db; else if (!f.iv) this._fl += (f.db - this._fl) * (f.db < this._fl ? .2 : this.dt / 600);
      if (this.t - this.lastIv < .6) f.iv = true;   // the tail of the interviewer's voice (echo) is not the candidate's room
      const fl = this.floorDb(); f.sp = !f.iv && this.isSpeechLike(f, fl); f.cand = !!ctx.candTurn;
      if (f.sp && f.cand && f.db >= fl + 15) { this.cand.push(f.db); if (this.cand.length > 240) this.cand.shift(); }
      const ref = this.candRef(); if (f.sp && (ctx.candTurn || (ref !== null && f.db >= ref - 6))) this.lastLoudCand = this.t;   // speech counts as the candidate's only when they are expected to speak, or it is as loud as their own voice has been
      this.fr.push(f); if (this.fr.length > this.o.keep) this.fr.shift();
      // a transient: a sudden jump in level that dies away within about two blocks, with no steady pitch (a plosive in speech keeps its pitch and is skipped)
      const p4 = this.fr.slice(-5, -1).map(x => x.db);
      if (!f.iv && p4.length >= 3 && f.db - (p4.reduce((a, b) => a + b, 0) / p4.length) >= 14 && f.peak >= .04) this.pending.push({ at: this.n, f, base: p4[p4.length - 1] });
      for (const pd of this.pending.slice()) if (this.n - pd.at >= 2) {
        this.pending.splice(this.pending.indexOf(pd), 1);
        const drop = pd.f.db - f.db, speechy = pd.f.mid >= .45 && pd.f.harm >= .5;
        const click = drop >= 6 && f.db <= pd.base + 8, thump = pd.f.low >= .4 && pd.f.centroid < 1000 && drop >= 10;   // a click is over within two blocks; a thump is low and dies away a little slower; a syllable of speech is neither
        const wordStart = pd.f.mid >= .6 && pd.f.high < .25 && pd.f.low < .3 && !(pd.f.harm < .3 && pd.f.peak >= .45);   // the start of a word is mid-band: not a click, a thump or a bang
        const inSpeech = this.fr.slice(-26, -3).filter(x => x.sp).length >= 3;   // clicks and knocks are not counted while somebody is mid-sentence: syllables look like them
        const lastTr = this.trans[this.trans.length - 1];   // one bang rings across several blocks: count it once
        if (!speechy && !wordStart && !inSpeech && (click || thump) && !(lastTr && pd.f.t - lastTr.t < .25)) { const tr = { t: pd.f.t, peak: pd.f.peak, centroid: pd.f.centroid, low: pd.f.low, high: pd.f.high, jump: pd.f.db - pd.base }; this.trans.push(tr); this.out.push(tr); if (this.trans.length > 60) this.trans.shift(); }
      }
      return f;
    }
    candRef() { return this.cand.length >= 40 ? median(this.cand) : null; }
    takeTransients() { const o = this.out; this.out = []; return o; }

    /* envelope rhythm: how strongly the loudness rises and falls at 2 to 8 Hz (the rhythm of syllables), 0..1. Steady sounds, hum and plain noise score about 0 because their level barely moves. */
    modShare(frames) {
      const N = Math.min(frames.length, 64); if (N < 24) return 0; const v = frames.slice(-N).map(f => f.db), m = v.reduce((a, b) => a + b, 0) / N, depth = Math.sqrt(v.reduce((a, b) => a + (b - m) * (b - m), 0) / N), fr = 1 / this.dt;
      if (depth < 2) return 0; let all = 0, peak = 0, cnt = 0;
      for (let k = 1; k <= N / 2; k++) { let re = 0, im = 0; for (let i = 0; i < N; i++) { const a = 2 * Math.PI * k * i / N, x = v[i] - m; re += x * Math.cos(a); im += x * Math.sin(a); } const p = re * re + im * im, hz = k * fr / N; all += p; cnt++; if (hz >= 2 && hz <= 8 && p > peak) peak = p; }
      const ratio = peak / (all / cnt + 1e-9); return clamp((ratio - 2.5) / 5, 0, 1) * clamp((depth - 2) / 6, 0, 1);
    }
    pitchClusters(frames) {   // voiced, not-interviewer frames of the last ~20 s, grouped by semitone
      const v = frames.filter(f => f.sp && f.harm >= .5 && f.f0 > 0); if (v.length < 60) return null;
      const h = {}; v.forEach(f => { const s = Math.round(12 * Math.log2(f.f0 / 100)); h[s] = (h[s] || 0) + 1; });
      const keys = Object.keys(h).map(Number), main = keys.reduce((a, b) => h[b] > h[a] ? b : a, keys[0]);
      const mass = c => { let m = 0; keys.forEach(k => { if (Math.abs(k - c) <= 2) m += h[k]; }); return m; }, m1 = mass(main);
      let second = null, m2 = 0; keys.forEach(k => { const dist = Math.abs(k - main); if (dist >= 5 && !(dist >= 11 && dist <= 13) && !(dist >= 23 && dist <= 25)) {   // an octave apart is usually a pitch-tracking slip, not a second person
        { const m = mass(k); if (m > m2) { m2 = m; second = k; } } } });
      return { n: v.length, main, m1, second, m2, share: second === null ? 0 : m2 / v.length };
    }

    summary() {
      const F = this.fr; if (F.length < 8) return { ok: false };
      const fl = this.floorDb(), nowT = this.t, last = F.slice(-Math.max(8, Math.round(3 / this.dt))), act = F.filter(f => !f.iv), recent = act.slice(-Math.round(4 / this.dt));
      const bgDb = recent.length >= 10 ? pct(recent.map(f => f.db), .2) : fl, ref = this.candRef(), cur = F[F.length - 1];
      let level, noiseRef, snr = null;
      if (ref !== null) { snr = ref - bgDb; level = clamp(100 * (40 - snr) / 35, 0, 100); noiseRef = "snr"; }
      else { level = clamp(100 * (bgDb + 65) / 35, 0, 100); noiseRef = "absolute"; }
      const w3 = last.filter(f => !f.iv), spFrac = w3.length ? w3.filter(f => f.sp).length / w3.length : 0, mod = this.modShare(act.slice(-Math.round(2.5 / this.dt)));
      const candLoud = nowT - this.lastLoudCand < 1.5, ivRecently = nowT - this.lastIv < 1.5;
      /* a voice that is speech-like, clearly above the room, and not the candidate (who is louder and close) while the interviewer is silent */
      let bg = { active: false, conf: 0 };
      const quiet = w3.filter(f => f.sp && f.db >= fl + 8 && (ref === null || f.db < ref - 8 || !candLoud));
      if (!candLoud && !ivRecently && spFrac >= .22 && mod >= .15 && quiet.length >= Math.max(5, .15 * w3.length)) bg = { active: true, conf: clamp(.35 + .5 * spFrac + .3 * Math.min(1, mod), 0, .85), level: median(quiet.map(f => f.db)) };
      const pc = this.pitchClusters(act.slice(-Math.round(20 / this.dt)));
      const multi = pc && pc.share >= .35 && pc.m1 >= 30 && pc.m2 >= 30 ? { active: true, conf: clamp(.3 + pc.share * .4, 0, .5) } : { active: false, conf: 0 };
      // sound classes (scores 0..1) from the last few seconds of frames that are not the interviewer
      const L = act.slice(-Math.round(6 / this.dt)), nL = L.length || 1, avg = k => L.reduce((a, f) => a + f[k], 0) / nL, lv = L.map(f => f.db);
      const sd = lv.length > 8 ? Math.sqrt(lv.reduce((a, b) => a + (b - lv.reduce((x, y) => x + y, 0) / lv.length) ** 2, 0) / lv.length) : 99;
      const aboveFloor = avg("db") - fl, spokenNow = L.filter(f => f.sp).length / nL, modL = this.modShare(L), notSpeech = !(spokenNow >= .15 && modL >= .15);   // speech needs a voice-like spectrum AND the rise and fall of syllables: a steady chord has the first but not the second
      const tonalFrac = L.filter(f => f.flat < .08 && f.mid >= .3).length / nL;
      const hum = avg("hum") > .5 && avg("rms") > .0008, clipFrac = L.filter(f => f.clip > .004).length / nL;
      const labels = {};
      labels.interference = clamp(Math.max(clipFrac >= .3 ? .4 + clipFrac * .5 : 0, hum ? .7 : 0), 0, 1);
      labels.music = notSpeech && !hum && aboveFloor >= 6 && L.length > 40 ? clamp(.6 * tonalFrac + .4 * (1 - Math.min(1, modL / .25)) - .3, 0, 1) : 0;
      labels.traffic = notSpeech && !hum && avg("low") >= .55 && avg("centroid") < 800 && modL < .25 && sd >= 1.5 && aboveFloor >= 4 ? clamp(.45 + avg("low") * .3 + Math.min(1, sd / 6) * .2, 0, .8) : 0;
      labels.steady = notSpeech && !hum && sd < 1.5 && avg("low") >= .35 && avg("db") > -58 && L.length > 100 ? clamp(.35 + (1.5 - sd) * .2, 0, .6) : 0;
      const clicks = this.trans.filter(x => nowT - x.t <= 3 && x.centroid > 1800 && x.peak < .4), hits = this.trans.filter(x => nowT - x.t <= 4 && x.peak >= .12 && x.low >= .3);
      labels.typing = notSpeech && clicks.length >= 4 ? clamp(.4 + clicks.length * .08, 0, .8) : 0;
      const broad = notSpeech && !hum && aboveFloor >= 25 && avg("flat") >= .15 && avg("high") >= .3;
      labels.construction = Math.max(notSpeech && hits.length >= 4 ? clamp(.4 + hits.length * .07, 0, .75) : 0, broad ? .45 : 0);
      return { ok: true, t: nowT, db: cur.db, floorDb: fl, bgDb, noiseLevel: Math.round(level), noiseRef, snr, candRefDb: ref, speechFrac: spFrac, modShare: mod, candidateSpeaking: candLoud, bgVoice: bg, multi, labels, ivSpeaking: ivRecently, speechWin: !notSpeech, dbg: { aboveFloor, tonalFrac, modL, spokenNow, nQuiet: quiet.length, nW3: w3.length } };
    }
    classifyTransient(tr) {   // one sudden sound, described as what it most resembles
      if (tr.centroid > 1800 && tr.peak < .4) return { kind: "typing_click", conf: .3 };
      if (tr.low >= .45 && tr.centroid < 1000 && tr.peak < .6) return { kind: "door", conf: .45 };   // a low, dull bang that is not extremely loud: a door or a knock
      if (tr.peak >= .45 || tr.jump >= 28) return { kind: "sudden_noise", conf: clamp(.5 + tr.peak * .4, 0, .9) };
      return { kind: "sudden_noise", conf: clamp(.35 + tr.jump / 80, 0, .7) };
    }
  }

  /* map trained-classifier category names (AudioSet / YAMNet) onto our classes; matching is by lower-case name so a missing category is simply ignored */
  const ML_MAP = [
    ["speech", /^(speech|conversation|narration|male speech|female speech|child speech|babbling|whispering|chatter|crowd|hubbub)/],
    ["multi", /^(conversation|crowd|hubbub|babble|chatter)/],
    ["music", /^(music|musical instrument|singing|song|pop music|guitar|piano|drum)/],
    ["tv_radio", /^(television|radio|tv)/],
    ["traffic", /(traffic|vehicle|^car$|^truck|^bus$|motorcycle|siren|engine|road)/],
    ["construction", /(jackhammer|hammer|drill|power tool|sawing|construction|sanding|machine)/],
    ["door", /^(door|slam|knock|thump|thud|cupboard|drawer)/],
    ["typing", /(typing|keyboard|typewriter|mouse click|click)/],
    ["steady", /(fan|air conditioning|hum|white noise|mechanical)/],
    ["interference", /^(static|buzz|crackle|distortion|noise)/]
  ];
  function mapMl(categories) {   // categories: [{ categoryName, score }] -> { label: best score }
    const o = {}; for (const c of categories || []) { const name = String(c.categoryName || c.displayName || "").toLowerCase(); for (const [k, re] of ML_MAP) if (re.test(name)) o[k] = Math.max(o[k] || 0, +c.score || 0); } return o;
  }
  function resample(src, from, to) {   // average-and-pick down-sampling for the classifier's 16 kHz input
    if (from === to) return Float32Array.from(src); const r = from / to, n = Math.floor(src.length / r), out = new Float32Array(n);
    for (let i = 0; i < n; i++) { const a = Math.floor(i * r), b = Math.max(a + 1, Math.floor((i + 1) * r)); let s = 0; for (let j = a; j < b; j++) s += src[j]; out[i] = s / (b - a); } return out;
  }
  return { Analyzer, features, pitch, mapMl, resample, fftFor, db, median, pct };
});
