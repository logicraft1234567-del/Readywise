/* Research FX: one canvas, many scenes. Each research step gets the animation that matches the work being done on it
   (crawling official sites, listening to candidates, scrubbing videos, scanning news, reading documents, charting numbers...).
   Pure canvas 2D, no libraries. API: RWFX.mount(canvas, hud) -> { scene(type, caption, domains, label), data(obj), stop() }.
   The same engine also draws the interview ending screen (scenes save, transcript, quotes, score) from the real phases of the evaluation. */
(function () {
  const TAU = Math.PI * 2, R = (a, b) => a + Math.random() * (b - a), pick = a => a[(Math.random() * a.length) | 0];
  const GLYPHS = "?!#$%&*+=<>/\\|01ABCDEFGHJKLMNPQRSTUVWXYZ";
  const NAMES = { crawl: "Crawling official pages", globe: "Scanning the world for the facts", voices: "Listening to people who were there", video: "Scrubbing interview videos", news: "Reading the latest news", docs: "Reading official documents", market: "Charting the numbers", people: "Mapping the people", questions: "Decoding real questions", radar: "Sweeping for rivals", helix: "Mapping what they assess", write: "Writing your briefing", panel: "Choosing your interviewers", save: "Saving your interview", transcript: "Reading your answers", quotes: "Checking every quote is yours", score: "Calculating your scores" };
  const WORDS = ["why this role", "tell me about", "walk me through", "biggest failure", "how would you", "what if", "five year plan", "funding gap", "proof of funds", "stage two", "case study", "pitch in 3 min", "your impact", "team fit", "pressure test", "follow up", "red flag", "criteria", "deadline", "rubric"];

  function rgb(hex) { const m = /^#?([\da-f]{2})([\da-f]{2})([\da-f]{2})$/i.exec((hex || "").trim()); return m ? [parseInt(m[1], 16), parseInt(m[2], 16), parseInt(m[3], 16)] : [142, 157, 255]; }
  function hue(c) { let [r, g, b] = c.map(x => x / 255), mx = Math.max(r, g, b), mn = Math.min(r, g, b), d = mx - mn, h = 0; if (d) { h = mx === r ? ((g - b) / d) % 6 : mx === g ? (b - r) / d + 2 : (r - g) / d + 4; h *= 60; if (h < 0) h += 360; } return h; }

  function mount(cv, hud) {
    const c = cv.getContext("2d"); let W = 0, H = 0, dpr = 1, t = 0, last = performance.now(), raf = 0, cur = null, prev = null, trans = 1, flash = 0, doms = [], D = {}, acc = [142, 157, 255], h0 = 230, running = true, shake = 0;
    const A = (a, k = 1) => `rgba(${acc[0]},${acc[1]},${acc[2]},${a * k})`;
    const B = (a, o = 60) => `hsla(${(h0 + o) % 360},95%,68%,${a})`;
    function size() { const r = cv.getBoundingClientRect(); dpr = Math.min(2, window.devicePixelRatio || 1); W = Math.max(200, r.width); H = Math.max(160, r.height); cv.width = W * dpr; cv.height = H * dpr; c.setTransform(dpr, 0, 0, dpr, 0, 0); if (cur) cur.init(); }
    function readAcc() { const v = getComputedStyle(cv).getPropertyValue("--acc") || getComputedStyle(cv.parentElement).getPropertyValue("--acc"); acc = rgb(v); h0 = hue(acc); }
    function glow(on) { c.globalCompositeOperation = on ? "lighter" : "source-over"; }
    function txt(s, x, y, size, col, al = "left") { c.font = `600 ${size}px ui-monospace,SFMono-Regular,Menlo,Consolas,monospace`; c.textAlign = al; c.fillStyle = col; c.fillText(s, x, y); }
    function domain() { return doms.length ? pick(doms) : pick(["gov.uk", "linkedin.com", "glassdoor.com", "reddit.com", "youtube.com", "medium.com", "crunchbase.com", "wikipedia.org"]); }

    /* ---------- scenes ---------- */
    const S = {};
    S.crawl = () => { // a rotating 3D web of sites with data packets running down the links
      let N = [], E = [], P = [], rot = 0;
      return {
        init() { N = Array.from({ length: 46 }, () => { const u = R(0, TAU), v = Math.acos(R(-1, 1)), r = R(.55, 1); return { x: r * Math.sin(v) * Math.cos(u), y: r * Math.sin(v) * Math.sin(u), z: r * Math.cos(v), f: 0, d: domain() }; }); E = []; N.forEach((a, i) => N.forEach((b, j) => { if (j > i && Math.hypot(a.x - b.x, a.y - b.y, a.z - b.z) < .62) E.push([i, j]); })); P = []; },
        draw(dt) {
          rot += dt * .45; const cx = W / 2, cy = H / 2, s = Math.min(W, H) * .42, cs = Math.cos(rot), sn = Math.sin(rot), ct = Math.cos(.5), st = Math.sin(.5);
          const pr = n => { const x = n.x * cs - n.z * sn, z0 = n.x * sn + n.z * cs, y = n.y * ct - z0 * st, z = n.y * st + z0 * ct, k = 1 / (1.9 - z * .55); return { x: cx + x * s * k * 1.7, y: cy + y * s * k * 1.7, k, z }; };
          const Q = N.map(pr); glow(true); c.lineWidth = 1;
          E.forEach(([i, j]) => { c.strokeStyle = A(.1 + .12 * (Q[i].k + Q[j].k)); c.beginPath(); c.moveTo(Q[i].x, Q[i].y); c.lineTo(Q[j].x, Q[j].y); c.stroke(); });
          if (Math.random() < dt * 14 && E.length) { const [i, j] = pick(E); P.push({ i, j, p: 0, sp: R(.7, 1.6) }); N[j].f = 1; N[j].d = domain(); }
          P = P.filter(p => (p.p += dt * p.sp) < 1); P.forEach(p => { const a = Q[p.i], b = Q[p.j], x = a.x + (b.x - a.x) * p.p, y = a.y + (b.y - a.y) * p.p; c.fillStyle = B(.95); c.beginPath(); c.arc(x, y, 3, 0, TAU); c.fill(); c.fillStyle = B(.25); c.beginPath(); c.arc(x, y, 9, 0, TAU); c.fill(); });
          N.forEach((n, i) => { n.f = Math.max(0, n.f - dt * .9); const q = Q[i], r = 2 + q.k * 3 + n.f * 5; c.fillStyle = n.f > .02 ? B(.9) : A(.45 + .4 * q.k); c.beginPath(); c.arc(q.x, q.y, r, 0, TAU); c.fill(); if (n.f > .45) { glow(false); txt(n.d, q.x + 10, q.y - 8, 11, `rgba(255,255,255,${n.f})`); glow(true); } });
        }
      };
    };
    S.globe = () => { // wireframe globe with pings and arcs between cities
      let pins = [], arcs = [], rot = 0;
      return {
        init() { pins = Array.from({ length: 22 }, () => ({ la: R(-1.1, 1.1), lo: R(0, TAU), f: 0 })); arcs = []; },
        draw(dt) {
          rot += dt * .5; const cx = W / 2, cy = H / 2, r = Math.min(W, H) * .36; glow(true);
          const P3 = (la, lo) => { const x = Math.cos(la) * Math.sin(lo + rot), y = Math.sin(la), z = Math.cos(la) * Math.cos(lo + rot); return { x: cx + x * r, y: cy - y * r, z }; };
          c.lineWidth = 1; for (let i = -4; i <= 4; i++) { c.strokeStyle = A(.16); c.beginPath(); let go = false; for (let lo = 0; lo <= TAU + .1; lo += .12) { const p = P3(i * .33, lo); if (p.z < 0) { go = false; continue; } go ? c.lineTo(p.x, p.y) : c.moveTo(p.x, p.y); go = true; } c.stroke(); }
          for (let i = 0; i < 12; i++) { c.strokeStyle = A(.14); c.beginPath(); let go = false; for (let la = -1.57; la <= 1.57; la += .1) { const p = P3(la, i * TAU / 12); if (p.z < 0) { go = false; continue; } go ? c.lineTo(p.x, p.y) : c.moveTo(p.x, p.y); go = true; } c.stroke(); }
          c.strokeStyle = A(.5); c.lineWidth = 1.5; c.beginPath(); c.arc(cx, cy, r, 0, TAU); c.stroke(); c.fillStyle = A(.05); c.fill();
          if (Math.random() < dt * 2.5) { const a = pick(pins), b = pick(pins); if (a !== b) { arcs.push({ a, b, p: 0 }); a.f = 1; } }
          arcs = arcs.filter(x => (x.p += dt * .7) < 1.3); arcs.forEach(x => { const p1 = P3(x.a.la, x.a.lo), p2 = P3(x.b.la, x.b.lo); if (p1.z < -.2 && p2.z < -.2) return; const mx = (p1.x + p2.x) / 2, my = (p1.y + p2.y) / 2 - r * .35, e = Math.min(1, x.p); c.strokeStyle = B(.7); c.lineWidth = 2; c.beginPath(); for (let k = 0; k <= 24; k++) { const u = k / 24 * e, X = (1 - u) * (1 - u) * p1.x + 2 * (1 - u) * u * mx + u * u * p2.x, Y = (1 - u) * (1 - u) * p1.y + 2 * (1 - u) * u * my + u * u * p2.y; k ? c.lineTo(X, Y) : c.moveTo(X, Y); } c.stroke(); if (x.p > 1) x.b.f = 1; });
          pins.forEach(p => { p.f = Math.max(0, p.f - dt); const q = P3(p.la, p.lo); if (q.z < 0) return; c.fillStyle = B(.9); c.beginPath(); c.arc(q.x, q.y, 2.5 + p.f * 3, 0, TAU); c.fill(); if (p.f > .05) { c.strokeStyle = B(p.f * .8); c.lineWidth = 1.5; c.beginPath(); c.arc(q.x, q.y, 6 + (1 - p.f) * 30, 0, TAU); c.stroke(); } });
        }
      };
    };
    S.voices = () => { // speech bubbles drifting up out of a crowd, rippling
      let bub = [], rip = [], ppl = [];
      return {
        init() { bub = []; rip = []; const n = Math.max(6, Math.floor(W / 46)); ppl = Array.from({ length: n }, (_, i) => ({ x: (i + .5) * W / n, ph: R(0, TAU) })); },
        draw(dt) {
          glow(true); if (Math.random() < dt * 3.2) { const p = pick(ppl); bub.push({ x: p.x, y: H - 54, vy: R(32, 62), w: R(60, 124), tag: Math.random() < .6 ? "first-hand" : "second-hand", l: 1, wob: R(0, TAU) }); rip.push({ x: p.x, y: H - 40, r: 4, a: .8 }); }
          rip = rip.filter(r => (r.r += dt * 60, r.a -= dt * .9) > 0); rip.forEach(r => { c.strokeStyle = B(r.a * .6); c.lineWidth = 1.5; c.beginPath(); c.ellipse(r.x, r.y, r.r, r.r * .35, 0, 0, TAU); c.stroke(); });
          ppl.forEach(p => { const bob = Math.sin(t * 3 + p.ph) * 3; c.fillStyle = A(.75); c.beginPath(); c.arc(p.x, H - 34 + bob, 8, 0, TAU); c.fill(); c.beginPath(); c.arc(p.x, H - 12 + bob, 14, Math.PI, 0); c.fill(); });
          bub = bub.filter(b => (b.y -= b.vy * dt, b.l = Math.min(1, b.y / (H * .5)), b.y > -50)); bub.forEach(b => { const x = b.x + Math.sin(t * 1.6 + b.wob) * 14, a = Math.min(1, b.l * 1.4); c.fillStyle = `hsla(${h0},90%,70%,${.14 * a})`; c.strokeStyle = B(.55 * a, 20); c.lineWidth = 1.2; c.beginPath(); c.roundRect(x - b.w / 2, b.y - 20, b.w, 38, 12); c.fill(); c.stroke(); c.fillStyle = `rgba(255,255,255,${.5 * a})`; for (let i = 0; i < 2; i++) c.fillRect(x - b.w / 2 + 10, b.y - 10 + i * 11, (b.w - 20) * (i ? .55 : .9), 4); glow(false); txt(b.tag, x, b.y - 26, 10, B(.9 * a, 10), "center"); glow(true); });
        }
      };
    };
    S.video = () => { // radial equaliser, play button, scrubbing head
      let bars = [];
      return {
        init() { bars = Array.from({ length: 72 }, () => ({ v: 0, f: R(.8, 3.2), p: R(0, TAU) })); },
        draw(dt) {
          glow(true); const cx = W / 2, cy = H / 2 - 12, r0 = Math.min(W, H) * .2, r1 = Math.min(W, H) * .1 + r0;
          bars.forEach((b, i) => { const a = i / bars.length * TAU - Math.PI / 2, target = (.4 + .6 * Math.abs(Math.sin(t * b.f + b.p))) * (.5 + .5 * Math.sin(t * 1.3 + i * .21)), v = b.v += (target - b.v) * Math.min(1, dt * 9), L = 6 + v * r0 * .95; c.strokeStyle = B(.45 + v * .5, i * 1.2); c.lineWidth = 3; c.beginPath(); c.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0); c.lineTo(cx + Math.cos(a) * (r0 + L), cy + Math.sin(a) * (r0 + L)); c.stroke(); });
          c.fillStyle = A(.18); c.beginPath(); c.arc(cx, cy, r0 - 6, 0, TAU); c.fill(); c.fillStyle = "rgba(255,255,255,.92)"; c.beginPath(); c.moveTo(cx - 9, cy - 13); c.lineTo(cx + 14, cy); c.lineTo(cx - 9, cy + 13); c.closePath(); c.fill();
          const y = H - 30, x0 = 30, x1 = W - 30, p = (t * .09) % 1; c.fillStyle = "rgba(255,255,255,.14)"; c.fillRect(x0, y, x1 - x0, 4); c.fillStyle = B(.9); c.fillRect(x0, y, (x1 - x0) * p, 4); [.14, .37, .58, .81].forEach(m => { c.fillStyle = A(.9); c.fillRect(x0 + (x1 - x0) * m, y - 5, 3, 14); }); c.beginPath(); c.arc(x0 + (x1 - x0) * p, y + 2, 7, 0, TAU); c.fillStyle = "#fff"; c.fill();
          glow(false); const m = ((t * 5) | 0) % 59; txt(`${String(Math.floor(p * 18)).padStart(2, "0")}:${String(m).padStart(2, "0")}`, x0, y - 12, 11, "rgba(255,255,255,.7)");
        }
      };
    };
    S.news = () => { // rows of headlines racing past, RGB-split glitch and a scan line
      let rows = [];
      const mk = () => Array.from({ length: 22 }, () => WORDS[(Math.random() * WORDS.length) | 0].toUpperCase() + "  /  " + domain().toUpperCase()).join("      ");
      return {
        init() { const n = Math.max(5, Math.floor(H / 34)); rows = Array.from({ length: n }, (_, i) => ({ y: 34 + i * ((H - 50) / n), s: mk(), v: (i % 2 ? -1 : 1) * R(40, 120), o: R(0, 900), sz: R(11, 15) })); },
        draw(dt) {
          glow(true); const sy = (t * 90) % H;
          rows.forEach((r, i) => { r.o += r.v * dt; const x = ((r.o % 1400) + 1400) % 1400 - 1400, hit = Math.abs(r.y - sy) < 22, g = hit ? 3 : 0; c.font = `700 ${r.sz}px ui-monospace,Menlo,monospace`; c.textAlign = "left";
            if (hit) { c.fillStyle = "rgba(255,60,90,.55)"; c.fillText(r.s, x - g, r.y); c.fillStyle = "rgba(60,220,255,.55)"; c.fillText(r.s, x + g, r.y); }
            c.fillStyle = hit ? "rgba(255,255,255,.95)" : A(.25 + (i % 3) * .08); c.fillText(r.s, x, r.y); c.fillText(r.s, x + 1400, r.y); });
          const g = c.createLinearGradient(0, sy - 30, 0, sy + 30); g.addColorStop(0, "transparent"); g.addColorStop(.5, A(.35)); g.addColorStop(1, "transparent"); c.fillStyle = g; c.fillRect(0, sy - 30, W, 60);
          glow(false); const on = ((t * 2) | 0) % 2; c.fillStyle = on ? "#ff3b5c" : "rgba(255,59,92,.35)"; c.beginPath(); c.arc(22, 18, 5, 0, TAU); c.fill(); txt("LIVE", 34, 22, 11, "rgba(255,255,255,.85)");
        }
      };
    };
    S.docs = () => { // pages fanning, highlighter sweeping lines, stamp slamming down
      let st = 0;
      return {
        init() { st = 0; },
        draw(dt) {
          glow(false); const cx = W / 2, cy = H / 2 + 6, pw = Math.min(W * .3, 150), ph = pw * 1.3; st = (st + dt) % 4.2;
          for (let k = 3; k >= 0; k--) { c.save(); c.translate(cx, cy); c.rotate((k - 1.5) * .13 + Math.sin(t * .8 + k) * .03); c.translate((k - 1.5) * 18, -k * 4); c.fillStyle = `rgba(${235 - k * 20},${240 - k * 20},255,${.92 - k * .12})`; c.shadowColor = "rgba(0,0,0,.45)"; c.shadowBlur = 24; c.beginPath(); c.roundRect(-pw / 2, -ph / 2, pw, ph, 8); c.fill(); c.shadowBlur = 0;
            if (k === 0) { c.fillStyle = "rgba(20,30,60,.55)"; c.fillRect(-pw / 2 + 14, -ph / 2 + 16, pw * .5, 7); for (let i = 0; i < 9; i++) { c.fillStyle = "rgba(20,30,60,.22)"; c.fillRect(-pw / 2 + 14, -ph / 2 + 36 + i * 14, (pw - 28) * (.55 + ((i * 37) % 45) / 100), 5); }
              const hy = -ph / 2 + 34 + ((t * 1.1) % 1) * (ph - 50); c.fillStyle = `hsla(${(h0 + 130) % 360},95%,60%,.5)`; c.fillRect(-pw / 2 + 10, hy, pw - 20, 12);
              if (st > 2.6) { const e = Math.min(1, (st - 2.6) / .18), sc = 1 + (1 - e) * 1.6; c.save(); c.rotate(-.22); c.scale(sc, sc); c.globalAlpha = e; c.strokeStyle = "#2fd27a"; c.fillStyle = "#2fd27a"; c.lineWidth = 3; c.strokeRect(-48, -4, 96, 30); c.font = "800 15px ui-monospace,monospace"; c.textAlign = "center"; c.fillText("VERIFIED", 0, 17); c.restore(); } }
            c.restore(); }
          if (st > 2.6 && st < 2.85) { shake = 6; flash = Math.max(flash, .12); }
        }
      };
    };
    S.market = () => { // glowing price lines, candles, running counters
      let pts = [], cand = [];
      return {
        init() { pts = []; let v = .5; for (let i = 0; i < 80; i++) { v += R(-.06, .065); v = Math.max(.12, Math.min(.88, v)); pts.push(v); } cand = pts.filter((_, i) => i % 5 === 0).map(v => ({ v, o: R(.02, .08), h: R(.02, .07) })); },
        draw(dt) {
          glow(true); const L = 36, T = 28, w = W - L * 2, h = H - T - 58; c.strokeStyle = "rgba(255,255,255,.07)"; c.lineWidth = 1; for (let i = 0; i <= 5; i++) { c.beginPath(); c.moveTo(L, T + h * i / 5); c.lineTo(L + w, T + h * i / 5); c.stroke(); }
          if (Math.random() < dt * 5) { let v = pts[pts.length - 1] + R(-.07, .075); pts.push(Math.max(.1, Math.min(.9, v))); pts.shift(); }
          cand.forEach((k, i) => { const x = L + w * (i + .5) / cand.length, y = T + h * (1 - k.v), up = i && cand[i - 1].v < k.v; c.strokeStyle = c.fillStyle = up ? "rgba(60,230,150,.55)" : "rgba(255,90,110,.5)"; c.beginPath(); c.moveTo(x, y - k.h * h); c.lineTo(x, y + k.o * h); c.stroke(); c.fillRect(x - 4, y - k.h * h * .4, 8, (k.h + k.o) * h * .5); });
          const path = () => { c.beginPath(); pts.forEach((v, i) => { const x = L + w * i / (pts.length - 1), y = T + h * (1 - v); i ? c.lineTo(x, y) : c.moveTo(x, y); }); }; path(); c.lineTo(L + w, T + h); c.lineTo(L, T + h); const g = c.createLinearGradient(0, T, 0, T + h); g.addColorStop(0, A(.35)); g.addColorStop(1, "transparent"); c.fillStyle = g; c.fill(); path(); c.strokeStyle = B(.95, 20); c.lineWidth = 2.4; c.stroke();
          const sx = L + (w * ((t * .25) % 1)), i = Math.min(pts.length - 1, Math.floor((sx - L) / w * pts.length)); c.strokeStyle = A(.5); c.setLineDash([4, 5]); c.beginPath(); c.moveTo(sx, T); c.lineTo(sx, T + h); c.stroke(); c.setLineDash([]); c.fillStyle = "#fff"; c.beginPath(); c.arc(sx, T + h * (1 - pts[i]), 5, 0, TAU); c.fill();
          glow(false); [["\u00a3" + (1 + Math.abs(Math.sin(t * .7)) * 9).toFixed(1) + "M"], [(40 + Math.abs(Math.sin(t * .5 + 1)) * 55 | 0) + "%"], ["#" + (3 + (t * 2 | 0) % 40)]].forEach(([v], k) => txt(v, L + k * (w / 3), H - 20, 15, "rgba(255,255,255,.8)"));
        }
      };
    };
    S.people = () => { // portraits orbiting and linking up
      let ps = [];
      return {
        init() { ps = Array.from({ length: 9 }, (_, i) => ({ r: R(.25, .95), a: R(0, TAU), v: R(.15, .5) * (i % 2 ? 1 : -1), s: R(7, 15), f: 0 })); },
        draw(dt) {
          glow(true); const cx = W / 2, cy = H / 2, rx = W * .42, ry = H * .38; for (let k = 1; k <= 3; k++) { c.strokeStyle = A(.1); c.beginPath(); c.ellipse(cx, cy, rx * k / 3, ry * k / 3, 0, 0, TAU); c.stroke(); }
          const Q = ps.map(p => { p.a += p.v * dt; return { x: cx + Math.cos(p.a) * rx * p.r, y: cy + Math.sin(p.a) * ry * p.r, p }; });
          Q.forEach((a, i) => Q.forEach((b, j) => { if (j <= i) return; const d = Math.hypot(a.x - b.x, a.y - b.y); if (d < W * .3) { c.strokeStyle = B((1 - d / (W * .3)) * .6); c.lineWidth = 1.2; c.beginPath(); c.moveTo(a.x, a.y); c.lineTo(b.x, b.y); c.stroke(); } }));
          const lead = ((t * .6) | 0) % Q.length; Q.forEach((q, i) => { const on = i === lead; c.fillStyle = on ? B(.95) : A(.7); c.beginPath(); c.arc(q.x, q.y - q.p.s * .3, q.p.s * .45, 0, TAU); c.fill(); c.beginPath(); c.arc(q.x, q.y + q.p.s * .75, q.p.s * .8, Math.PI, 0); c.fill(); if (on) { c.strokeStyle = B(.9); c.lineWidth = 2; c.beginPath(); c.arc(q.x, q.y + 2, q.p.s * 1.7 + Math.sin(t * 8) * 2, 0, TAU); c.stroke(); } });
          c.fillStyle = A(.2); c.beginPath(); c.arc(cx, cy, 22 + Math.sin(t * 3) * 3, 0, TAU); c.fill(); c.fillStyle = B(.9); c.beginPath(); c.arc(cx, cy, 7, 0, TAU); c.fill();
        }
      };
    };
    S.questions = () => { // matrix rain that decodes into real interview questions
      let cols = [], ft = []; const fs = 14;
      return {
        init() { cols = Array.from({ length: Math.floor(W / fs) }, () => ({ y: R(-H, 0), v: R(60, 190), l: (R(8, 22)) | 0 })); ft = []; },
        draw(dt) {
          glow(false); c.font = `600 ${fs}px ui-monospace,monospace`; c.textAlign = "center";
          cols.forEach((k, i) => { k.y += k.v * dt; if (k.y - k.l * fs > H) { k.y = R(-120, 0); k.v = R(60, 190); } for (let j = 0; j < k.l; j++) { const y = k.y - j * fs; if (y < -fs || y > H + fs) continue; c.fillStyle = j === 0 ? "rgba(255,255,255,.95)" : B((1 - j / k.l) * .55, 10); c.fillText(GLYPHS[((i * 7 + j * 13 + (t * 9 | 0) * (j === 0 ? 3 : 0)) % GLYPHS.length)], i * fs + fs / 2, y); } });
          if (Math.random() < dt * 1.1 && ft.length < 3) ft.push({ s: pick(WORDS) + "?", x: R(W * .25, W * .75), y: R(H * .22, H * .78), a: 0, ph: 0 });
          ft = ft.filter(f => (f.ph += dt) < 3); ft.forEach(f => { const a = Math.min(1, f.ph * 2, (3 - f.ph) * 2), n = Math.floor(Math.min(1, f.ph / 1.1) * f.s.length), s = f.s.slice(0, n) + Array.from({ length: f.s.length - n }, () => GLYPHS[(Math.random() * GLYPHS.length) | 0]).join(""); c.fillStyle = `rgba(8,14,30,${.75 * a})`; const w = c.measureText(s).width + 26; c.fillRect(f.x - w / 2, f.y - 17, w, 28); c.font = `700 15px ui-monospace,monospace`; c.fillStyle = `rgba(255,255,255,${a})`; c.fillText(s, f.x, f.y + 3); c.font = `600 ${fs}px ui-monospace,monospace`; });
        }
      };
    };
    S.radar = () => { // sweep that lights up rival blips
      let bl = [];
      return {
        init() { bl = Array.from({ length: 11 }, () => ({ a: R(0, TAU), r: R(.18, .95), f: 0, n: domain().split(".")[0] })); },
        draw(dt) {
          glow(true); const cx = W / 2, cy = H / 2, R0 = Math.min(W, H) * .43, sw = (t * 1.6) % TAU;
          for (let k = 1; k <= 4; k++) { c.strokeStyle = A(.16); c.lineWidth = 1; c.beginPath(); c.arc(cx, cy, R0 * k / 4, 0, TAU); c.stroke(); } for (let k = 0; k < 8; k++) { c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.cos(k * TAU / 8) * R0, cy + Math.sin(k * TAU / 8) * R0); c.stroke(); }
          for (let i = 0; i < 40; i++) { const a = sw - i * .03; c.strokeStyle = A((1 - i / 40) * .4); c.lineWidth = 3; c.beginPath(); c.moveTo(cx, cy); c.lineTo(cx + Math.cos(a) * R0, cy + Math.sin(a) * R0); c.stroke(); }
          bl.forEach(b => { const d = ((sw - b.a) % TAU + TAU) % TAU; if (d < .08) b.f = 1; b.f = Math.max(0, b.f - dt * .35); const x = cx + Math.cos(b.a) * R0 * b.r, y = cy + Math.sin(b.a) * R0 * b.r; if (b.f > 0) { c.fillStyle = B(b.f); c.beginPath(); c.arc(x, y, 4 + b.f * 3, 0, TAU); c.fill(); c.strokeStyle = B(b.f * .6); c.beginPath(); c.arc(x, y, 8 + (1 - b.f) * 22, 0, TAU); c.stroke(); glow(false); txt(b.n, x + 10, y - 8, 11, `rgba(255,255,255,${b.f})`); glow(true); } });
          c.fillStyle = "#fff"; c.beginPath(); c.arc(cx, cy, 4, 0, TAU); c.fill();
        }
      };
    };
    S.helix = () => { // double helix whose rungs tick off as criteria
      return {
        init() { },
        draw(dt) {
          glow(true); const n = 34, cx = W / 2, A0 = Math.min(W * .22, 110); for (let i = 0; i < n; i++) { const y = 18 + (H - 36) * i / (n - 1), ph = t * 1.8 + i * .42, x1 = cx + Math.sin(ph) * A0, x2 = cx - Math.sin(ph) * A0, z1 = Math.cos(ph), z2 = -z1;
            c.strokeStyle = A(.16 + .14 * Math.abs(Math.sin(ph))); c.lineWidth = 1.5; c.beginPath(); c.moveTo(x1, y); c.lineTo(x2, y); c.stroke();
            const tick = ((t * 3 | 0) % n) === i; [[x1, z1, 0], [x2, z2, 90]].forEach(([x, z, o]) => { c.fillStyle = B(.5 + .45 * z, o); c.beginPath(); c.arc(x, y, 3.5 + z * 1.8, 0, TAU); c.fill(); });
            if (tick) { c.strokeStyle = "#2fd27a"; c.lineWidth = 3; c.beginPath(); c.moveTo(cx - 8, y); c.lineTo(cx - 2, y + 6); c.lineTo(cx + 10, y - 7); c.stroke(); } }
        }
      };
    };
    S.write = () => { // particles streaming into lines of a briefing as it is written
      let ps = [], lines = [], done = 0;
      return {
        init() { ps = []; done = 0; const n = Math.floor((H - 70) / 18); lines = Array.from({ length: n }, (_, i) => ({ y: 48 + i * 18, w: (W - 120) * R(.45, 1) * (i % 5 === 0 ? .55 : 1), p: 0 })); },
        draw(dt) {
          glow(true); const x0 = 60; c.strokeStyle = "rgba(255,255,255,.06)"; c.strokeRect(x0 - 20, 22, W - 80 + 20, H - 40);
          done += dt * 1.6; lines.forEach((l, i) => { const p = Math.max(0, Math.min(1, done - i * .55)); l.p = p; c.fillStyle = i % 5 === 0 ? B(.6 * Math.min(1, p * 2), 20) : `rgba(255,255,255,${.22 * Math.min(1, p * 2)})`; c.fillRect(x0, l.y, l.w * p, i % 5 === 0 ? 7 : 5); });
          if (done > lines.length * .55 + 1.5) done = 0;
          const cur = lines.find(l => l.p > 0 && l.p < 1); if (cur && Math.random() < dt * 90) { const sx = pick([0, W]), sy = R(0, H); ps.push({ x: sx, y: sy, tx: x0 + cur.w * cur.p, ty: cur.y + 3, p: 0 }); }
          ps = ps.filter(p => (p.p += dt * 2.2) < 1); ps.forEach(p => { const e = p.p * p.p, x = p.x + (p.tx - p.x) * e, y = p.y + (p.ty - p.y) * e; c.fillStyle = B(.9 * (1 - p.p * .3)); c.beginPath(); c.arc(x, y, 2.2, 0, TAU); c.fill(); });
          if (cur) { c.fillStyle = "#fff"; c.fillRect(x0 + cur.w * cur.p + 2, cur.y - 4, 2, 14); }
        }
      };
    };
    S.panel = () => { // five seats light up around a table, beams to the centre
      let n = 5;
      return {
        init() { },
        draw(dt) {
          glow(true); const cx = W / 2, cy = H * .56, rx = W * .36, ry = H * .3, k = ((t * .9) | 0) % (n + 2);
          c.strokeStyle = A(.3); c.lineWidth = 2; c.beginPath(); c.ellipse(cx, cy, rx * .62, ry * .55, 0, 0, TAU); c.stroke(); c.fillStyle = A(.07); c.fill();
          for (let i = 0; i < n; i++) { const a = Math.PI + (i / (n - 1)) * Math.PI, x = cx + Math.cos(a) * rx, y = cy + Math.sin(a) * ry * 1.05, on = i < k; if (on) { c.strokeStyle = B(.5 + .3 * Math.sin(t * 5 + i)); c.lineWidth = 1.5; c.setLineDash([5, 6]); c.lineDashOffset = -t * 40; c.beginPath(); c.moveTo(x, y + 14); c.lineTo(cx, cy); c.stroke(); c.setLineDash([]); }
            c.fillStyle = on ? B(.95, 20) : "rgba(255,255,255,.14)"; c.beginPath(); c.arc(x, y - 8, 11, 0, TAU); c.fill(); c.beginPath(); c.arc(x, y + 22, 20, Math.PI, 0); c.fill(); if (on) { c.strokeStyle = B(.6); c.lineWidth = 2; c.beginPath(); c.arc(x, y - 8, 17 + Math.sin(t * 6 + i) * 2, 0, TAU); c.stroke(); } }
          c.fillStyle = B(.9); c.beginPath(); c.arc(cx, cy, 8 + Math.sin(t * 4) * 2, 0, TAU); c.fill();
        }
      };
    };


    /* ---------- scenes for the interview ending screen ---------- */
    S.save = () => { // the conversation streams into a file that fills up and locks
      let ps = [], fill = 0;
      return {
        init() { ps = []; fill = 0; },
        draw(dt) {
          glow(true); const cy = H / 2, x0 = 28, fx = W * .62, fw = Math.min(W * .26, 130), fh = fw * 1.2; fill = (fill + dt * .22) % 1.25;
          for (let i = 0; i < 46; i++) { const x = x0 + i * ((fx - x0 - 20) / 46), a = (.25 + .75 * Math.abs(Math.sin(t * 5 + i * .55) * Math.sin(t * 1.7 + i * .2))) * Math.min(1, i / 8) * 34; c.strokeStyle = B(.35 + a / 60, i); c.lineWidth = 2.4; c.beginPath(); c.moveTo(x, cy - a); c.lineTo(x, cy + a); c.stroke(); }
          if (Math.random() < dt * 22) ps.push({ x: x0 + R(0, 60), y: cy + R(-14, 14), p: 0, sp: R(.5, 1.1) });
          ps = ps.filter(q => (q.p += dt * q.sp) < 1); ps.forEach(q => { const x = q.x + (fx - q.x) * q.p, y = q.y + (cy - q.y) * q.p * q.p; c.fillStyle = B(.9 * (1 - q.p * .5)); c.beginPath(); c.arc(x, y, 2.4, 0, TAU); c.fill(); });
          c.fillStyle = A(.1); c.strokeStyle = A(.7); c.lineWidth = 2; c.beginPath(); c.roundRect(fx, cy - fh / 2, fw, fh, 10); c.fill(); c.stroke();
          const f = Math.min(1, fill); c.fillStyle = B(.55, 20); c.fillRect(fx + 8, cy + fh / 2 - 8 - (fh - 16) * f, fw - 16, (fh - 16) * f);
          glow(false); for (let i = 0; i < 5; i++) { c.fillStyle = "rgba(255,255,255,.28)"; c.fillRect(fx + 14, cy - fh / 2 + 16 + i * 12, (fw - 28) * (i % 2 ? .6 : .9), 4); }
          if (fill > 1.02) { const e = Math.min(1, (fill - 1.02) / .15); c.strokeStyle = "#2fd27a"; c.lineWidth = 4; c.globalAlpha = e; c.beginPath(); c.moveTo(fx + fw / 2 - 14, cy + 2); c.lineTo(fx + fw / 2 - 3, cy + 13); c.lineTo(fx + fw / 2 + 16, cy - 12); c.stroke(); c.globalAlpha = 1; }
          txt("everything you said is kept", W / 2, H - 22, 11, "rgba(255,255,255,.65)", "center");
        }
      };
    };
    S.transcript = () => { // the whole conversation scrolling past while a reading beam lights up each answer
      let rows = [], off = 0;
      return {
        init() { rows = Array.from({ length: 40 }, (_, i) => ({ me: i % 2 === 1, w: R(.35, .9), l: 1 + ((Math.random() * 3) | 0) })); off = 0; },
        draw(dt) {
          glow(false); off += dt * 46; const pad = 34, cw = Math.min(W - 2 * pad, 360), x0 = (W - cw) / 2, gap = 52, beam = H * .5, total = rows.length * gap; txt((D.answers ? D.answers + " answers" : "your answers") + " being read", W / 2, 24, 11, "rgba(255,255,255,.7)", "center");
          rows.forEach((r, i) => { const y = ((i * gap - off) % total + total) % total - 10; if (y < 38 || y > H - 8) return; const d = Math.abs(y - beam), hot = r.me && d < 34, a = Math.min(1, (y - 38) / 40, (H - 8 - y) / 40);
            c.globalAlpha = a; const w = cw * .72 * r.w, x = r.me ? x0 + cw - w : x0; c.fillStyle = r.me ? (hot ? B(.5, 20) : A(.28)) : "rgba(255,255,255,.1)"; c.beginPath(); c.roundRect(x, y - 15, w, 12 + r.l * 7, 10); c.fill();
            c.fillStyle = "rgba(255,255,255,.35)"; for (let k = 0; k < r.l; k++) c.fillRect(x + 12, y - 8 + k * 7, (w - 24) * (k === r.l - 1 ? .6 : 1), 3);
            if (hot) { c.strokeStyle = "#2fd27a"; c.lineWidth = 2.2; c.beginPath(); c.moveTo(x - 20, y - 4); c.lineTo(x - 14, y + 2); c.lineTo(x - 4, y - 9); c.stroke(); } c.globalAlpha = 1; });
          glow(true); const g = c.createLinearGradient(0, beam - 26, 0, beam + 26); g.addColorStop(0, "transparent"); g.addColorStop(.5, A(.3)); g.addColorStop(1, "transparent"); c.fillStyle = g; c.fillRect(0, beam - 26, W, 52); c.strokeStyle = B(.8); c.lineWidth = 1.5; c.beginPath(); c.moveTo(x0 - 20, beam); c.lineTo(x0 + cw + 20, beam); c.stroke();
        }
      };
    };
    S.quotes = () => { // every quote the evaluator cites must match the transcript word for word: matches are kept, anything invented is thrown away
      let chips = [], lines = [], spawn = 0;
      return {
        init() { chips = []; spawn = 0; const n = Math.max(6, Math.floor((H - 70) / 26)); lines = Array.from({ length: n }, (_, i) => ({ y: 48 + i * ((H - 80) / n), w: R(.5, .95), f: 0 })); },
        draw(dt) {
          glow(false); const x0 = 34, lw = W * .52; txt("your transcript", x0, 26, 11, "rgba(255,255,255,.55)");
          lines.forEach(l => { l.f = Math.max(0, l.f - dt * .6); c.fillStyle = l.f > 0 ? `hsla(145,70%,55%,${.25 + l.f * .5})` : "rgba(255,255,255,.12)"; c.beginPath(); c.roundRect(x0, l.y, lw * l.w, 9, 4); c.fill(); });
          spawn -= dt; if (spawn <= 0) { spawn = R(.55, .95); const ok = Math.random() < .84, i = (Math.random() * lines.length) | 0; chips.push({ x: W + 20, y: R(40, H - 40), i, ok, p: 0, st: "fly", e: 0 }); }
          chips = chips.filter(k => k.e < 1);
          chips.forEach(k => { const tl = lines[k.i], tx = x0 + lw * tl.w * .5, ty = tl.y + 4;
            if (k.st === "fly") { k.p = Math.min(1, k.p + dt * .9); const e = 1 - Math.pow(1 - k.p, 3), x = k.x + (tx + 60 - k.x) * e, y = k.y + (ty - k.y) * e; this.chip(x, y, 1, k.ok); if (k.p >= 1) { k.st = "hit"; if (k.ok) tl.f = 1; } }
            else { k.e += dt * 1.4; const a = 1 - k.e, x = tx + 60 + (k.ok ? 0 : k.e * 40), y = ty + (k.ok ? 0 : k.e * 26); this.chip(x, y, a, k.ok); glow(false); c.globalAlpha = a; if (k.ok) { c.strokeStyle = "#2fd27a"; c.lineWidth = 3; c.beginPath(); c.moveTo(x + 52, y); c.lineTo(x + 58, y + 6); c.lineTo(x + 70, y - 8); c.stroke(); } else { c.strokeStyle = "#ff5a6e"; c.lineWidth = 3; c.beginPath(); c.moveTo(x + 54, y - 7); c.lineTo(x + 68, y + 7); c.moveTo(x + 68, y - 7); c.lineTo(x + 54, y + 7); c.stroke(); txt("not said", x + 28, y - 16, 10, "#ff8a98", "center"); } c.globalAlpha = 1; } });
          glow(false); txt("only your exact words are kept", W / 2, H - 14, 11, "rgba(255,255,255,.6)", "center");
        },
        chip(x, y, a, ok) { glow(true); c.globalAlpha = a; c.fillStyle = ok ? B(.22, 20) : "rgba(255,90,110,.2)"; c.strokeStyle = ok ? B(.8, 20) : "rgba(255,90,110,.8)"; c.lineWidth = 1.3; c.beginPath(); c.roundRect(x - 56, y - 11, 112, 22, 8); c.fill(); c.stroke(); c.fillStyle = "rgba(255,255,255,.75)"; c.fillRect(x - 46, y - 3, 62, 3); c.fillRect(x - 46, y + 3, 40, 3); c.globalAlpha = 1; }
      };
    };
    S.score = () => { // each area's bar settles on its weighted result, a dial sweeps for the overall score (the number itself stays hidden until it is real)
      let bars = [], ph = 0;
      return {
        init() { const n = Math.max(3, Math.min(8, D.areas || 5)); bars = Array.from({ length: n }, () => ({ v: 0, tg: R(.35, .95), hold: R(0, 1) })); ph = 0; },
        draw(dt) {
          glow(false); ph += dt; const bx = 30, bw = W * .5, top = 34, step = Math.min(34, (H - 78) / bars.length);
          bars.forEach((b, i) => { b.hold -= dt; if (b.hold < 0) { b.tg = R(.3, .97); b.hold = R(1.2, 2.4); } b.v += (b.tg - b.v) * Math.min(1, dt * 3.5); const y = top + i * step;
            c.fillStyle = "rgba(255,255,255,.09)"; c.beginPath(); c.roundRect(bx, y, bw, 12, 6); c.fill(); c.fillStyle = B(.85, i * 14); c.beginPath(); c.roundRect(bx, y, bw * b.v, 12, 6); c.fill(); c.fillStyle = "rgba(255,255,255,.9)"; c.beginPath(); c.arc(bx + bw * b.v, y + 6, 4, 0, TAU); c.fill(); });
          const cx = W * .78, cy = H * .5, r = Math.min(W * .15, H * .3); c.lineWidth = 9; c.lineCap = "round"; c.strokeStyle = "rgba(255,255,255,.1)"; c.beginPath(); c.arc(cx, cy, r, Math.PI * .75, Math.PI * 2.25); c.stroke();
          const sw = .5 + .5 * Math.sin(ph * 1.6); c.strokeStyle = B(.95, 20); c.beginPath(); c.arc(cx, cy, r, Math.PI * .75, Math.PI * (.75 + 1.5 * sw)); c.stroke(); c.lineCap = "butt";
          glow(false); txt("•••", cx, cy + 8, 22, "rgba(255,255,255,.85)", "center"); txt("overall", cx, cy + r + 24, 11, "rgba(255,255,255,.55)", "center");
          txt("weights applied by the system, not the AI", bx, H - 16, 11, "rgba(255,255,255,.6)");
        }
      };
    };

    /* ---------- engine ---------- */
    function frame(now) {
      if (!running) return; raf = requestAnimationFrame(frame); const dt = Math.max(0, Math.min(.05, (now - last) / 1000)); last = now; t += dt; if (W < 10) return;
      c.save(); glow(false); c.globalAlpha = 1; shake = Math.max(0, shake - dt * 30); if (shake) c.translate(R(-shake, shake), R(-shake, shake));
      c.fillStyle = "rgba(9,14,28,.34)"; c.fillRect(-20, -20, W + 40, H + 40);   // fading trails
      if (cur) { trans = Math.min(1, trans + dt * 1.8); c.globalAlpha = trans; cur.draw(dt); c.globalAlpha = 1; }
      glow(false); if (trans < 1) { const e = 1 - trans; c.strokeStyle = B(e * .9); c.lineWidth = 3 + 10 * e; c.beginPath(); c.arc(W / 2, H / 2, (1 - e) * Math.hypot(W, H) * .6, 0, TAU); c.stroke(); for (let i = 0; i < 6; i++) { const y = ((i * 53 + t * 700) % H); c.fillStyle = `rgba(255,255,255,${e * .08})`; c.fillRect(0, y, W, 3); } }
      if (flash > .005) { c.fillStyle = `rgba(255,255,255,${flash})`; c.fillRect(0, 0, W, H); flash *= .9; }
      c.restore();
    }
    function setScene(type, cap, domains, label) {
      if (domains) doms = domains.slice(-14);
      if (hud) { hud.dataset.scene = type; const nm = label || NAMES[type] || ""; if (hud.textContent !== nm) hud.textContent = nm; }
      if (cur && cur.type === type) return; readAcc(); const mk = S[type] || S.crawl; prev = cur; cur = mk(); cur.type = type; cur.init(); trans = 0; flash = .35; c.fillStyle = "#090e1c"; c.fillRect(0, 0, W, H);
    }
    window.addEventListener("resize", size); size(); readAcc(); raf = requestAnimationFrame(frame);
    return { scene: setScene, data(o) { D = o || {}; }, domains(d) { doms = (d || []).slice(-14); }, stop() { running = false; cancelAnimationFrame(raf); }, resume() { if (!running) { running = true; last = performance.now(); raf = requestAnimationFrame(frame); } }, size };
  }
  window.RWFX = { mount, NAMES };
})();
