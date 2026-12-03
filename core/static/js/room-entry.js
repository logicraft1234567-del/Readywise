/* ReadyWise: the way into the interview room.
   Camera and microphone check -> face scan -> tick what you want -> enter.

   This is a layer over the lobby in room.html, not a replacement for it. The original lobby (#setup) stays in the page, hidden, and
   remains the single source of truth: this script drives the SAME functions and inputs that room.js already uses
   (checkDevices(), Vis.detect(), the checkboxes allowint / autosend / pause / envconsent / vtrack / consent / vconsent / liveconsent,
   and begin()). If anything here fails to start, the gate removes itself and the original lobby is shown as before.
   Loaded after room.js (it needs its globals). Styles: css/room-entry.css. */
(function () {
  "use strict";
  const rm = document.getElementById("rm"), setup = document.getElementById("setup");
  if (!rm || !setup || !document.getElementById("go") || typeof checkDevices !== "function" || typeof begin !== "function") return;

  const byId = id => document.getElementById(id);
  const q = (s, r) => (r || document).querySelector(s);
  const qa = (s, r) => Array.from((r || document).querySelectorAll(s));
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const svg = (p, s, w) => '<svg width="' + (s || 18) + '" height="' + (s || 18) + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="' + (w || 1.75) + '" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + p + "</svg>";
  const IC = {
    video: '<path d="m16 13 5.223 3.482a.5.5 0 0 0 .777-.416V7.87a.5.5 0 0 0-.752-.432L16 10.5"/><rect x="2" y="6" width="14" height="12" rx="2"/>',
    face: '<path d="M3 7V5a2 2 0 0 1 2-2h2"/><path d="M17 3h2a2 2 0 0 1 2 2v2"/><path d="M21 17v2a2 2 0 0 1-2 2h-2"/><path d="M7 21H5a2 2 0 0 1-2-2v-2"/><path d="M8 14s1.5 2 4 2 4-2 4-2"/><path d="M9 9h.01"/><path d="M15 9h.01"/>',
    tune: '<path d="M10 5H3"/><path d="M12 19H3"/><path d="M14 3v4"/><path d="M16 17v4"/><path d="M21 12h-9"/><path d="M21 19h-5"/><path d="M21 5h-7"/><path d="M8 10v4"/><path d="M8 12H3"/>',
    enter: '<path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/><path d="m10 17 5-5-5-5"/><path d="M15 12H3"/>',
    mic: '<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><path d="M12 19v3"/>',
    check: '<path d="M20 6 9 17l-5-5"/>',
    x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
    back: '<path d="m12 19-7-7 7-7"/><path d="M19 12H5"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2"/><path d="M12 20v2"/><path d="m4.93 4.93 1.41 1.41"/><path d="m17.66 17.66 1.41 1.41"/><path d="M2 12h2"/><path d="M20 12h2"/><path d="m6.34 17.66-1.41 1.41"/><path d="m19.07 4.93-1.41 1.41"/>',
    moon: '<path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"/>',
    shield: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/>',
    spark: '<path d="M12 2l2.2 6.3L20.5 10l-6.3 1.7L12 18l-2.2-6.3L3.5 10l6.3-1.7z" fill="currentColor" stroke="none"/>',
  };
  const TICK = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg>';

  /* ---------- what the page already knows ---------- */
  const title = ((q("#setup-h") || {}).textContent || "Your interview").trim();
  const dur = (((q("#setup .sub") || {}).textContent || "").match(/(\d+)\s*minute/) || [])[1] || "";
  const parts = qa("#stagelist li").length;
  const panel = qa("#people .rm-person").map(p => ({
    name: ((q("b", p) || {}).textContent || "Interviewer").trim(),
    role: (((q("small", p) || {}).textContent || "").split(". ")[0] || "").trim(),
    img: (q("img", p) || {}).src || "",
  }));
  const leaveHref = rm.dataset.leave || (q(".hdr a[href]") || {}).href || "";

  const G = { step: 0, scanRun: 0, scanning: false, busy: false, noCam: false, noMic: false, faceOk: false, faceSkipped: false, entering: false, joined: false, queue: [], defaults: {}, auto: 0 };

  /* ---------- build ---------- */
  const STEPS = [["video", "Camera"], ["face", "Face scan"], ["tune", "Your choices"], ["enter", "Enter"]];
  const gate = document.createElement("div");
  gate.className = "rw-gate"; gate.id = "rw-gate"; gate.setAttribute("role", "dialog"); gate.setAttribute("aria-modal", "true"); gate.setAttribute("aria-label", "Get ready to join the interview");
  gate.innerHTML =
    '<div class="rw-g-bg" aria-hidden="true"></div><div class="rw-g-scroll" id="rw-scroll"><div class="rw-g-wrap">' +
    '<header class="rw-g-top"><div class="rw-g-brand"><i>' + svg(IC.spark, 16) + '</i><span>ReadyWise</span></div>' +
    '<div class="rw-g-ctx"><b>' + esc(title) + "</b>" + (dur ? "<span>" + esc(dur) + " minute interview" + (parts > 1 ? ", " + parts + " parts" : "") + "</span>" : "") + "</div>" +
    '<span class="rw-g-sp"></span><button type="button" class="rw-g-ico rw-theme-btn" data-theme-btn><span class="sun">' + svg(IC.sun, 18) + '</span><span class="moon">' + svg(IC.moon, 18) + "</span></button>" +
    (leaveHref ? '<a class="rw-g-leave" href="' + esc(leaveHref) + '">Leave</a>' : "") + "</header>" +
    '<main class="rw-g-main">' +
    /* left: viewfinder + panel */
    '<section class="rw-g-view" aria-label="Camera preview"><div class="rw-vf" id="rw-vf" data-state="idle" data-cam="off">' +
    '<div class="rw-vf-empty"><div class="rw-ring">' + svg(IC.video, 30, 1.5) + '</div><p>Your camera is off</p></div>' +
    '<svg class="rw-oval" viewBox="0 0 100 125" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><path class="rw-dim" fill-rule="evenodd" d="M0 0H100V125H0Z M20 58a30 40 0 1 0 60 0a30 40 0 1 0 -60 0Z"/>' +
    '<ellipse class="rw-guide" cx="50" cy="58" rx="30" ry="40"/><ellipse class="rw-prog-el" id="rw-prog" cx="50" cy="58" rx="30" ry="40" pathLength="100"/></svg>' +
    '<div class="rw-scan" aria-hidden="true"><i></i></div><svg class="rw-brk" id="rw-brk" aria-hidden="true"><path id="rw-brk-p" d=""/></svg>' +
    '<div class="rw-ripple" aria-hidden="true"></div><div class="rw-lock" aria-hidden="true">' + svg(IC.check, 28, 3) + "</div>" +
    '<div class="rw-hud"><span class="cam-chip" id="rw-camchip">Camera</span><span id="rw-micchip" hidden>' + svg(IC.mic, 14) + '<span class="rw-bars" id="rw-bars"><i></i><i></i><i></i><i></i><i></i></span></span></div></div>' +
    '<div class="rw-panel"><p class="rw-panel-cap" id="rw-pcap">Your panel is waiting for you</p><ul id="rw-av">' +
    panel.map(p => '<li class="rw-av"><img src="' + esc(p.img) + '" alt=""><div><b>' + esc(p.name) + "</b><small>" + esc(p.role) + "</small></div></li>").join("") + "</ul></div></section>" +
    /* right: rail + steps */
    '<section class="rw-g-step"><ol class="rw-rail" id="rw-rail" aria-label="Steps">' +
    STEPS.map((s, i) => '<li data-i="' + i + '"><span class="rw-node"><span class="rw-ic">' + svg(IC[s[0]], 17) + '</span><span class="rw-ck">' + svg(IC.check, 17, 2.6) + "</span></span><small>" + s[1] + "</small></li>").join("") + "</ol>" +
    '<div class="rw-steps">' +
    /* step 1 */
    '<div class="rw-s" data-s="0"><h2 tabindex="-1">Let’s check your camera and microphone</h2><p class="lead">The panel will see and hear you like a real interviewer would. Your browser will ask for permission first.</p>' +
    '<div class="rw-chk" data-chk="cam" data-state="idle"><span class="rw-st"><svg class="i-idle" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="1.5"/></svg><svg class="i-ok" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg><svg class="i-bad" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">' + IC.x + '</svg></span><div class="rw-tx"><b>Camera</b><span data-t>Not checked yet</span></div></div>' +
    '<div class="rw-chk" data-chk="mic" data-state="idle"><span class="rw-st"><svg class="i-idle" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="1.5"/></svg><svg class="i-ok" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 6 9 17l-5-5"/></svg><svg class="i-bad" width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true">' + IC.x + '</svg></span><div class="rw-tx"><b>Microphone</b><span data-t>Not checked yet</span></div></div>' +
    '<div class="rw-note" id="rw-n1" role="status"></div>' +
    '<div class="rw-actions"><button type="button" class="rw-b rw-pri rw-big" id="rw-start"><span class="rw-sp"></span><span class="rw-ic">' + svg(IC.video, 18) + '</span><span class="rw-l">Turn on camera and microphone</span></button>' +
    '<button type="button" class="rw-b rw-link" id="rw-nocam" hidden>Continue without them</button></div></div>' +
    /* step 2 */
    '<div class="rw-s" data-s="1"><h2 tabindex="-1">Now a quick face scan</h2><p class="rw-coach" id="rw-coach">Sit centred, with light on your face, and look at the screen.</p>' +
    '<ul class="rw-pills" id="rw-pills"><li data-k="found"><i>' + TICK + '</i>Face found</li><li data-k="centre"><i>' + TICK + '</i>Centred</li><li data-k="light"><i>' + TICK + "</i>Good light</li></ul>" +
    '<div class="rw-note" id="rw-n2" role="status"></div><p class="lead" style="margin:.2rem 0 0;font-size:.9rem;color:var(--g-mut)">This runs in your browser. Nobody is identified, and no picture leaves your device.</p>' +
    '<div class="rw-actions"><button type="button" class="rw-b" id="rw-back2">' + svg(IC.back, 16) + 'Back</button><button type="button" class="rw-b rw-pri" id="rw-next2" disabled>Continue</button>' +
    '<button type="button" class="rw-b rw-link" id="rw-retry" hidden>Try again</button><button type="button" class="rw-b rw-link" id="rw-skip">Skip face scan</button></div></div>' +
    /* step 3 */
    '<div class="rw-s" data-s="2"><h2 tabindex="-1">Tick what you want</h2><p class="lead">You choose how the interview runs. Nothing optional is on unless it is ticked here.</p>' +
    '<div class="rw-presets" role="group" aria-label="Quick choices"><button type="button" data-p="rec" aria-pressed="true">Recommended</button><button type="button" data-p="priv" aria-pressed="false">Keep it private</button></div>' +
    '<div id="rw-opts"></div><div class="rw-actions"><button type="button" class="rw-b" id="rw-back3">' + svg(IC.back, 16) + 'Back</button><button type="button" class="rw-b rw-pri" id="rw-next3">Continue</button></div></div>' +
    /* step 4 */
    '<div class="rw-s" data-s="3"><h2 tabindex="-1" id="rw-h4">Your panel is ready for you</h2><p class="lead" id="rw-lead4">Here is what you set up. You can still go back and change anything.</p>' +
    '<ul class="rw-sum" id="rw-sum"></ul><div class="rw-real" id="rw-real">' + svg(IC.shield, 20) + '<span>Once you enter, it is the real thing. You will not be able to pause it.</span></div>' +
    '<ul class="rw-joinlog" id="rw-joinlog" aria-hidden="true">' + panel.map(p => "<li>" + esc(p.name) + " joined the room</li>").join("") + "</ul>" +
    '<div class="rw-actions"><button type="button" class="rw-b" id="rw-back4">' + svg(IC.back, 16) + 'Back</button><button type="button" class="rw-b rw-pri rw-big" id="rw-enter"><span class="rw-sp"></span><span class="rw-ic">' + svg(IC.enter, 18) + '</span><span class="rw-l">Enter the interview</span></button></div></div>' +
    "</div></section></main></div></div><div class=\"sr\" id=\"rw-live\" role=\"status\" aria-live=\"polite\"></div>";

  /* ---------- helpers ---------- */
  const R = id => gate.querySelector("#" + id);
  const vf = R("rw-vf");
  const say = t => { R("rw-live").textContent = ""; setTimeout(() => { R("rw-live").textContent = t; }, 30); };
  function setChk(kind, state, text) { const r = q('[data-chk="' + kind + '"]', gate); r.dataset.state = state; if (text != null) q("[data-t]", r).textContent = text; }
  function note(id, html) { const n = R(id); if (!html) { n.classList.remove("on"); n.innerHTML = ""; } else { n.innerHTML = html; n.classList.add("on"); } }
  function syncOpt(id, on) { const o = byId(id); if (!o) return; o.checked = !!on; o.dispatchEvent(new Event("change", { bubbles: true })); }
  const hasStream = () => (typeof stream !== "undefined" && stream) || null;
  const resetBaseline = () => { try { Vis.cal = []; Vis.base = null; } catch (e) { } };   /* the scan must not pre-set the "how you sit" baseline the room calibrates itself */

  /* ---------- theme (no page reload: this runs during a live interview too) ---------- */
  function themeNow() { return document.documentElement.dataset.theme === "dark" ? "dark" : "light"; }
  function syncThemeButtons() {
    const lab = themeNow() === "dark" ? "Switch to light mode" : "Switch to dark mode";
    qa("[data-theme-btn],#rm-theme").forEach(b => { b.setAttribute("aria-label", lab); b.title = lab; });
  }
  function flipTheme() { const n = themeNow() === "dark" ? "light" : "dark"; try { localStorage.setItem("rw-theme", n); } catch (e) { } document.documentElement.dataset.theme = n; syncThemeButtons(); }

  /* ---------- steps ---------- */
  function fit() { const sc = R("rw-scroll"); if (sc) gate.classList.toggle("rw-over", sc.scrollHeight > sc.clientHeight + 4); }
  function go(n) {
    if (G.entering && n !== 3) return;
    const prev = G.step; G.step = n;
    if (prev === 1 && n !== 1) stopScan();
    if (n !== 1) vf.dataset.state = "idle";
    if (n === 0) { const sb = R("rw-start"); sb.hidden = false; q(".rw-l", sb).textContent = "Try again"; }
    qa(".rw-s", gate).forEach(s => s.classList.toggle("on", +s.dataset.s === n));
    qa("#rw-rail li", gate).forEach((li, i) => { li.classList.toggle("cur", i === n); li.classList.toggle("done", i < n); if (i === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current"); });
    const h = q('.rw-s[data-s="' + n + '"] h2', gate); if (h) { try { h.focus({ preventScroll: true }); } catch (e) { h.focus(); } }
    R("rw-scroll").scrollTop = 0; requestAnimationFrame(fit);
    if (n === 1) startScan();
    if (n === 2) { resetBaseline(); syncOpts(); }
    if (prev === 3 && n !== 3) unprepare();
    if (n === 3) { resetBaseline(); renderSummary(); prepare(); }
  }

  /* ---------- step 1: camera and microphone ---------- */
  async function startDevices() {
    if (G.busy) return; G.busy = true;
    const b = R("rw-start"); b.disabled = true; b.classList.add("busy"); q(".rw-l", b).textContent = "Checking…";
    note("rw-n1", ""); R("rw-nocam").hidden = true;
    setChk("cam", "pending", "Waiting for your browser’s permission…"); setChk("mic", "pending", "Waiting for your browser’s permission…");
    try { await checkDevices(); } catch (e) { /* checkDevices reports its own problems in the hidden rows; we read the result below */ }
    const st = hasStream(), vt = st && st.getVideoTracks()[0], at = st && st.getAudioTracks()[0];
    G.noCam = !vt; G.noMic = !at || byId("chk-mic").classList.contains("bad");
    if (vt) {
      const s = vt.getSettings ? vt.getSettings() : {};
      vf.dataset.cam = "on";
      setChk("cam", "ok", s.width ? "Working, " + s.width + " × " + s.height : "Working");
      R("rw-camchip").textContent = s.width ? s.width + " × " + s.height : "Camera";
      const pre = byId("pre"); if (pre && pre.paused) pre.play().catch(() => { });
    } else { vf.dataset.cam = "off"; setChk("cam", "bad", "Not available"); }
    if (!G.noMic) { setChk("mic", "ok", "Connected. Say a few words and watch the bars."); R("rw-micchip").hidden = false; }
    else setChk("mic", "bad", "Not available");
    b.disabled = false; b.classList.remove("busy"); q(".rw-l", b).textContent = "Try again";
    G.busy = false;
    if (vt) {
      b.hidden = true;
      say("Camera and microphone are working." + (G.noMic ? " The microphone is not available, so you will type your answers." : ""));
      if (G.noMic) note("rw-n1", "<b>No microphone.</b> You can still interview by typing your answers. Allow the microphone in your browser’s address bar and press Try again to speak.");
      await sleep(calm() ? 250 : 1100); if (G.step === 0) go(1);
    } else {
      const both = G.noMic;
      note("rw-n1", both
        ? "<b>Camera and microphone are blocked.</b> Allow them in your browser’s address bar, then press Try again. Or continue and type your answers."
        : "<b>No camera found.</b> You can still interview with your microphone. Check that no other app is using the camera, then press Try again.");
      R("rw-nocam").hidden = false; R("rw-nocam").textContent = both ? "Continue and type my answers" : "Continue without camera";
      say(both ? "Camera and microphone are blocked." : "No camera found.");
    }
  }
  function continueWithout() {
    G.faceSkipped = true; syncOpt("vtrack", false); syncOpt("vconsent", false);
    go(2);
  }

  /* mirror the live microphone level that room.js writes into its own (hidden) meter */
  (function mic() {
    const m = byId("meter"); if (!m) return; const bars = qa("#rw-bars i", gate);
    new MutationObserver(() => {
      const w = parseFloat(m.style.width) || 0, n = Math.round(w / 100 * bars.length * 1.6);
      bars.forEach((b, i) => { const on = i < n; b.classList.toggle("on", on); b.style.transform = "scaleY(" + (on ? (.45 + .55 * ((i + 1) / bars.length)).toFixed(2) : .25) + ")"; });
    }).observe(m, { attributes: true, attributeFilter: ["style"] });
  })();

  /* ---------- step 2: face scan ---------- */
  const brk = { on: false, raf: 0, cur: null, tgt: null, cw: 0, ch: 0 };
  const ro = typeof ResizeObserver === "function" ? new ResizeObserver(() => { const r = vf.getBoundingClientRect(); brk.cw = r.width; brk.ch = r.height; R("rw-brk").setAttribute("viewBox", "0 0 " + r.width + " " + r.height); }) : null;
  if (ro) ro.observe(vf);
  function mapBox(r, v) {   /* detector box (in its 320px frame) -> screen box in the viewfinder: object-fit:cover, and the preview is mirrored */
    const vw = v.videoWidth || 640, vh = v.videoHeight || 480, cw = brk.cw || vf.clientWidth, ch = brk.ch || vf.clientHeight;
    const sc = Math.max(cw / vw, ch / vh), dw = vw * sc, dh = vh * sc, ox = (cw - dw) / 2, oy = (ch - dh) / 2, k = vw / r.W;
    const x = ox + r.box.x * k * sc, y = oy + r.box.y * k * sc, w = r.box.w * k * sc, h = r.box.h * k * sc;
    const pad = Math.min(w, h) * .14;
    return { x: cw - (x + w) - pad, y: y - pad * 1.3, w: w + pad * 2, h: h + pad * 2 };
  }
  function drawBrk() {
    if (!brk.on) return; const t = brk.tgt; if (t) { if (!brk.cur) brk.cur = { ...t }; const c = brk.cur; const e = calm() ? 1 : .22; c.x += (t.x - c.x) * e; c.y += (t.y - c.y) * e; c.w += (t.w - c.w) * e; c.h += (t.h - c.h) * e;
      const L = Math.max(14, Math.min(c.w, c.h) * .22), x = c.x, y = c.y, w = c.w, h = c.h;
      R("rw-brk-p").setAttribute("d", "M" + x + " " + (y + L) + "V" + y + "H" + (x + L) + "M" + (x + w - L) + " " + y + "H" + (x + w) + "V" + (y + L) + "M" + (x + w) + " " + (y + h - L) + "V" + (y + h) + "H" + (x + w - L) + "M" + (x + L) + " " + (y + h) + "H" + x + "V" + (y + h - L)); }
    brk.raf = requestAnimationFrame(drawBrk);
  }
  function brkOn(on) { brk.on = on; cancelAnimationFrame(brk.raf); vf.dataset.brk = on ? "on" : "off"; if (on) brk.raf = requestAnimationFrame(drawBrk); else { brk.cur = null; brk.tgt = null; } }
  const ring = f => { R("rw-prog").style.strokeDashoffset = String(100 - Math.round(100 * f)); };   /* the ring itself is only visible while scanning or locked (CSS) */
  const coach = t => { const c = R("rw-coach"); if (c.textContent !== t) c.textContent = t; };
  function pills(found, centre, light) { [["found", found], ["centre", centre], ["light", light]].forEach(([k, v]) => q('[data-k="' + k + '"]', R("rw-pills")).classList.toggle("ok", !!v)); }
  function stopScan() { G.scanRun++; G.scanning = false; brkOn(false); clearTimeout(G.auto); }

  async function startScan() {
    const run = ++G.scanRun; G.scanning = true; G.faceOk = false;
    R("rw-next2").disabled = true; R("rw-retry").hidden = true; R("rw-skip").hidden = false; note("rw-n2", "");
    vf.dataset.state = "scanning"; ring(0); pills(false, false, false); brkOn(false); coach("Looking for your face…");
    if (!hasStream() || !hasStream().getVideoTracks().length) { vf.dataset.state = "idle"; coach("There is no camera to scan."); return; }
    let ready = false; try { ready = await Vis.init(); } catch (e) { }
    if (run !== G.scanRun) return;
    if (!ready) { vf.dataset.state = "idle"; coach("Face detection is not available here."); note("rw-n2", "<b>Face scan is not available.</b> The panel can still see and hear you, but it will not follow eye contact. You can carry on without it."); R("rw-skip").textContent = "Continue without face tracking"; return; }
    R("rw-skip").textContent = "Skip face scan";
    const v = byId("pre"); let hits = 0, miss = 0; const t0 = Date.now();
    while (run === G.scanRun) {
      if (v.videoWidth && v.readyState >= 2) {
        let r = null; try { r = await Vis.detect(v); } catch (e) { r = null; }
        if (run !== G.scanRun) return;
        if (r && r.present) {
          hits++; miss = 0;
          if (r.box) { brk.tgt = mapBox(r, v); if (!brk.on) brkOn(true); }
          const lum = Vis.lum || 128, size = r.box ? r.box.w / r.W : .3, cx = r.box ? (r.box.x + r.box.w / 2) / r.W : .5, cy = r.box ? (r.box.y + r.box.h / 2) / r.H : .5;
          const bright = lum >= 70, centred = !r.box || (Math.abs(cx - .5) < .2 && Math.abs(cy - .5) < .26 && size > .15 && size < .62);
          pills(true, centred, bright);
          coach(r.faces > 1 ? "I can see more than one person. The panel will notice if someone else is in view." : !bright ? "Found you. It is a bit dark: turn on a light in front of you." : size >= .62 ? "Found you. Move back a little." : size <= .15 ? "Found you. Move a little closer." : !centred ? "Found you. Sit a little closer to the middle." : "Found you. Hold still for a moment…");
        } else {
          miss++; if (miss >= 2) { hits = Math.max(0, hits - 1); brkOn(false); pills(false, false, (Vis.lum || 128) >= 70); coach((Vis.lum || 128) < 60 ? "It is too dark to see you. Turn on a light in front of you." : "I can’t see your face yet. Sit centred and face the screen."); }
        }
        ring(Math.min(1, hits / 4));
        if (hits >= 4) { return lockFace(); }
      }
      if (Date.now() - t0 > 15000) return scanTimeout();
      await sleep(240);
    }
  }
  function lockFace() {
    G.scanning = false; G.faceOk = true; G.scanRun++; brkOn(false); resetBaseline();
    vf.dataset.state = "locked"; ring(1); coach("Got you. You are clear and in frame."); say("Face scan complete.");
    const n = R("rw-next2"); n.disabled = false; R("rw-skip").hidden = true;
    G.auto = setTimeout(() => { if (G.step === 1 && G.faceOk) go(2); }, calm() ? 400 : 1500);
  }
  function scanTimeout() {
    G.scanning = false; G.scanRun++; brkOn(false); vf.dataset.state = "idle"; resetBaseline();
    coach("I could not see your face.");
    note("rw-n2", "<b>Try this:</b> sit in the middle of the picture, face a window or a lamp so light falls on your face, and raise the camera to eye level.");
    R("rw-retry").hidden = false; say("The face scan did not find you. Try again, or skip it.");
  }
  function skipFace() { stopScan(); G.faceSkipped = true; syncOpt("vtrack", false); vf.dataset.state = "idle"; go(2); }

  /* ---------- step 3: your choices (every card is bound to the original checkbox) ---------- */
  const noticeOf = id => { const o = byId(id), l = o && o.closest("label"), s = l && l.querySelector("span"); return s ? s.textContent.replace(/\s+/g, " ").trim() : ""; };
  const GROUPS = [
    ["How you answer", [
      { id: "allowint", t: "Let me interrupt by speaking", s: "Talk over the interviewer to take the floor. Use headphones, or the room may hear itself. You can always press Interrupt.", needs: "mic" },
      { id: "autosend", t: "Send my answer when I pause", s: "Your answer is sent after a short silence. Choose how long below.", select: "pause" },
    ]],
    ["What the panel can notice", [
      { id: "envconsent", t: "Room awareness", s: "Notices if you leave the frame, there is loud noise or other voices. Analysed in your browser and never part of your score.", more: "env" },
      { id: "vtrack", t: "Face, eye-contact and expression tracking", s: "Runs in your browser. Nothing is uploaded.", needs: "cam" },
    ]],
    ["What is kept or shared", [
      { id: "consent", t: "Record this session", s: "So you can replay it. Recordings stay in your account.", needs: "cam" },
      { id: "vconsent", t: "Share camera snapshots for feedback", s: "Up to 5 snapshots are analysed for presentation feedback. They are sent to Groq and not stored.", more: "full", needs: "cam" },
      { id: "liveconsent", t: "Use the live voice interviewer (beta)", s: "Your microphone and about one camera picture a second are streamed to Google Gemini. On Google’s free tier Google may use them to improve its products.", more: "full" },
    ]],
  ];
  function buildOpts() {
    const host = R("rw-opts"); host.innerHTML = "";
    GROUPS.forEach(([gname, items], gi) => {
      const fs = document.createElement("fieldset"); fs.className = "rw-grp"; fs.innerHTML = "<legend>" + esc(gname) + "</legend>";
      items.forEach(it => {
        const o = byId(it.id); if (!o) return;
        const wrap = document.createElement("div"); wrap.className = "rw-opt"; wrap.dataset.id = it.id;
        wrap.innerHTML = '<label><input type="checkbox" id="rwo-' + it.id + '"><span class="rw-box" aria-hidden="true">' + TICK.replace('width="14" height="14"', 'width="15" height="15"') + '</span><span class="rw-t"><b>' + esc(it.t) + "</b><span>" + esc(it.s) + "</span></span></label>";
        const extra = document.createElement("div"); extra.className = "xtra"; let hasX = false;
        if (it.select && byId(it.select)) { const sel = document.createElement("select"); sel.id = "rwo-" + it.select; sel.setAttribute("aria-label", "Pause length before your answer is sent"); sel.innerHTML = byId(it.select).innerHTML; sel.value = byId(it.select).value; sel.addEventListener("change", () => { byId(it.select).value = sel.value; }); extra.appendChild(sel); hasX = true; }
        if (it.more) {
          const d = document.createElement("details"), body = document.createElement("div");
          d.innerHTML = "<summary>" + (it.more === "env" ? "What exactly is analysed, and where does it go?" : "Read the full notice") + "</summary>";
          if (it.more === "env") { const ul = o.closest(".env-consent") && q("details ul", o.closest(".env-consent")); body.innerHTML = ul ? ul.outerHTML : ""; }
          else body.textContent = noticeOf(it.id);
          d.appendChild(body); extra.appendChild(d); hasX = true;
        }
        if (hasX) wrap.appendChild(extra);
        const box = q("input", wrap);
        box.addEventListener("change", () => { syncOpt(it.id, box.checked); setPreset(null); });
        fs.appendChild(wrap);
      });
      host.appendChild(fs);
    });
  }
  function syncOpts() {
    GROUPS.forEach(([, items]) => items.forEach(it => {
      const o = byId(it.id), box = byId("rwo-" + it.id); if (!o || !box) return;
      const na = (it.needs === "cam" && G.noCam) || (it.needs === "mic" && G.noMic);
      if (na && o.checked) syncOpt(it.id, false);
      box.checked = o.checked; box.disabled = !!na;
      const w = box.closest(".rw-opt"); w.classList.toggle("na", !!na);
      const s = q(".rw-t span", w); if (s) { const orig = it.s; s.textContent = na ? (it.needs === "cam" ? "Needs a camera, which is not available." : "Needs a microphone, which is not available.") : orig; }
    }));
    const sel = byId("rwo-pause"); if (sel && byId("pause")) sel.value = byId("pause").value;
  }
  const PRESETS = { rec: null, priv: { allowint: false, autosend: true, envconsent: false, vtrack: false, consent: false, vconsent: false, liveconsent: false } };
  function setPreset(p) { qa(".rw-presets button", gate).forEach(b => b.setAttribute("aria-pressed", String(b.dataset.p === p))); }
  function applyPreset(p) { const set = p === "rec" ? G.defaults : PRESETS.priv; Object.keys(set).forEach(id => { if (byId(id)) syncOpt(id, set[id]); }); syncOpts(); setPreset(p); }

  /* ---------- step 4: enter ---------- */
  function renderSummary() {
    const on = id => !!(byId(id) && byId(id).checked), li = (ok, t) => '<li class="' + (ok ? "" : "skip") + '">' + (ok ? svg(IC.check, 14, 2.6) : svg(IC.x, 14, 2.2)) + esc(t) + "</li>";
    const items = [li(!G.noCam, G.noCam ? "No camera" : "Camera working"), li(!G.noMic, G.noMic ? "No microphone, you will type" : "Microphone working"),
      li(G.faceOk, G.faceOk ? "Face scan done" : "Face scan skipped"), li(on("allowint"), on("allowint") ? "You can interrupt" : "Interrupt with the button"),
      li(on("envconsent"), on("envconsent") ? "Room awareness on" : "Room awareness off"), li(on("consent"), on("consent") ? "Recording on" : "Not recording"),
      li(on("liveconsent"), on("liveconsent") ? "Live voice interviewer" : "Standard interview voice")];
    R("rw-sum").innerHTML = items.join("");
  }
  /* The panel is made ready BEFORE Enter: each interviewer shows as present only once they are really there (for the live voice, once their connection is up).
     Enter stays disabled until then, so nobody joins after the candidate is already in the room. */
  function resetPanelUI() { qa("#rw-av .rw-av", gate).forEach(a => a.classList.remove("present", "wait", "absent")); qa("#rw-joinlog li", gate).forEach(l => l.classList.remove("on")); }
  function setEnter(ok, label) { const b = R("rw-enter"); b.disabled = !ok; b.classList.toggle("busy", !ok); q(".rw-l", b).textContent = label; }
  function unprepare() { if (G.entering) return; if (G.prep && G.prep.live && typeof Live !== "undefined" && Live.discard) Live.discard(); G.prep = null; resetPanelUI(); gate.classList.remove("is-prep"); R("rw-h4").textContent = "Your panel is ready for you"; setEnter(true, "Enter the interview"); }
  function prepare() {
    if (G.prep || G.entering) return;
    const avs = qa("#rw-av .rw-av", gate), cb = byId("liveconsent"), live = !!(cb && cb.checked && !G.noMic && typeof Live !== "undefined" && Live.prepare && hasStream());
    const rec = G.prep = { live, done: false }, step = calm() ? 60 : 260;
    const lead = R("rw-lead4"), cap = R("rw-pcap"), h = R("rw-h4");
    gate.classList.add("is-prep"); resetPanelUI(); setEnter(false, "Getting the panel ready…");
    h.textContent = "Your panel is getting ready"; lead.textContent = "The interviewers are taking their seats. You can enter as soon as everyone is here."; cap.textContent = "Interviewers are joining";
    const finish = (note) => {
      if (G.prep !== rec) return; rec.done = true; h.textContent = "Your panel is ready for you";
      lead.textContent = note || "Everyone is in the room. Here is what you set up. You can still go back and change anything.";
      cap.textContent = qa("#rw-av .rw-av.present", gate).length > 1 ? "Everyone is here" : "Your interviewer is here"; setEnter(true, "Enter the interview"); say("Your panel is ready. You can enter the interview.");
    };
    const standard = note => { avs.forEach((a, i) => setTimeout(() => { if (G.prep === rec) { a.classList.remove("wait", "absent"); a.classList.add("present"); } }, 120 + i * step)); setTimeout(() => finish(note), 200 + avs.length * step); };
    if (!live) { standard(); return; }
    avs.forEach(a => a.classList.add("wait"));
    const idx = id => (typeof PANEL_ALL !== "undefined" ? PANEL_ALL : []).findIndex(p => p.id === id);
    const timeout = new Promise((_, rej) => setTimeout(() => rej(new Error("The live voice took too long to connect.")), 22000));
    Promise.race([Live.prepare((id, ok) => { const a = avs[idx(id)]; if (!a || G.prep !== rec) return; a.classList.remove("wait"); a.classList.add(ok ? "present" : "absent"); }), timeout])
      .then(() => finish())
      .catch(e => { if (G.prep !== rec) return; console.warn("room-entry: live panel not ready", e); try { Live.discard(); } catch (x) { } rec.live = false;
        standard("The live voice is not available right now, so this will be the standard interview. You can still enter.");
        const cb2 = byId("liveconsent"); if (cb2) { cb2.checked = false; cb2.dispatchEvent(new Event("change", { bubbles: true })); } renderSummary(); });
  }
  async function enter() {
    if (G.entering || (G.prep && !G.prep.done)) return; G.entering = true; clearTimeout(G.auto); stopScan(); resetBaseline();
    setEnter(false, "Entering…"); qa("#rw-back4", gate).forEach(x => x.disabled = true); say("Entering the interview.");
    try { await begin(); }   /* the original join: full screen, panel, camera tracking, recording. Called straight from the click so browsers allow full screen. */
    catch (e) { failJoin(e); }
  }
  function failJoin(e) {
    console.warn("room-entry: join failed", e); G.entering = false; setEnter(true, "Try again");
    qa("#rw-back4", gate).forEach(x => x.disabled = false); R("rw-h4").textContent = "We could not start the interview"; R("rw-lead4").textContent = "Check your connection and press Try again.";
  }
  /* begin() starts the 3-2-1 countdown by calling rwCountdown(). The panel is already in the room, so the gate lifts away as the countdown rises. */
  if (typeof window.rwCountdown === "function") {
    const orig = window.rwCountdown;
    window.rwCountdown = function (o) {
      if (!G.entering || !document.body.contains(gate)) return orig(o);
      leave(); orig(o);
    };
  }
  function leave() {
    gate.classList.add("is-leaving"); clearTimeout(G.auto); stopScan();
    const app = q(".app"); if (app && "inert" in app) app.inert = false;
    setTimeout(() => { gate.remove(); document.documentElement.classList.remove("rw-gated"); if (ro) ro.disconnect(); }, calm() ? 60 : 560);
  }
  function bail(e) {   /* if the gate cannot run, show the original lobby exactly as it was */
    console.warn("room-entry: falling back to the original lobby", e);
    try { stopScan(); } catch (x) { }
    const pre = byId("pre"), me = q(".rm-me"); if (pre && me && !me.contains(pre)) me.insertBefore(pre, me.firstChild);
    rm.classList.remove("rm-gated"); document.documentElement.classList.remove("rw-gated"); gate.remove();
    const app = q(".app"); if (app && "inert" in app) app.inert = false;
  }

  /* ---------- start ---------- */
  const roomThemeBtn = byId("rm-theme"); if (roomThemeBtn) roomThemeBtn.addEventListener("click", flipTheme);
  try {
    ["allowint", "autosend", "envconsent", "vtrack", "consent", "vconsent", "liveconsent"].forEach(id => { if (byId(id)) G.defaults[id] = byId(id).checked; });
    document.body.appendChild(gate);
    q(".rw-vf", gate).insertBefore(byId("pre"), q(".rw-vf-empty", gate).nextSibling);   /* the live preview moves into the viewfinder; room.js keeps using it by id */
    const pre = byId("pre"); pre.setAttribute("aria-label", "Your camera preview");
    buildOpts(); syncOpts(); syncThemeButtons();
    rm.classList.add("rm-gated"); document.documentElement.classList.add("rw-gated");
    const app = q(".app"); if (app && "inert" in app) app.inert = true;
    if (!calm()) gate.classList.add("is-in");
    R("rw-start").addEventListener("click", startDevices);
    R("rw-nocam").addEventListener("click", continueWithout);
    R("rw-back2").addEventListener("click", () => go(0));
    R("rw-next2").addEventListener("click", () => { clearTimeout(G.auto); go(2); });
    R("rw-retry").addEventListener("click", startScan);
    R("rw-skip").addEventListener("click", skipFace);
    R("rw-back3").addEventListener("click", () => go(G.noCam ? 0 : 1));
    R("rw-next3").addEventListener("click", () => go(3));
    R("rw-back4").addEventListener("click", () => go(2));
    R("rw-enter").addEventListener("click", enter);
    qa(".rw-presets button", gate).forEach(b => b.addEventListener("click", () => applyPreset(b.dataset.p)));
    gate.addEventListener("toggle", fit, true); addEventListener("resize", fit);
    qa("[data-theme-btn]", gate).forEach(b => b.addEventListener("click", flipTheme));
    go(0);
  } catch (e) { bail(e); }
  syncThemeButtons();
})();
