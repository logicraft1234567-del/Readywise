/* ReadyWise alive layer. Pairs with css/alive.css.
   It only adds elements, classes and CSS variables. Nothing here is needed for the app to work, it is skipped inside the interview room,
   and prefers-reduced-motion switches off everything that moves. */
(function () {
  "use strict";
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fine = matchMedia("(hover:hover) and (pointer:fine)").matches;
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const ready = fn => document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", fn) : fn();
  /* a form with a field named "style" hides its own .style, so always read the real one */
  const styleOf = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "style");
  const S = el => (styleOf && styleOf.get ? styleOf.get.call(el) : el.style);

  /* ---- light and dark switch: a circle grows from the button (browsers without view transitions simply switch) ---- */
  if (typeof window.toggleTheme === "function" && "startViewTransition" in document && !calm) {
    const base = window.toggleTheme;
    window.toggleTheme = function () {
      if (document.querySelector("canvas")) return base();            // pages with charts reload, keep that exactly as it was
      const ev = window.event, t = ev && ev.target && ev.target.closest ? ev.target.closest("button") : null;
      if (t) { const r = t.getBoundingClientRect(); S(document.documentElement).setProperty("--tx", (r.left + r.width / 2) + "px"); S(document.documentElement).setProperty("--ty", (r.top + r.height / 2) + "px"); }
      document.documentElement.classList.add("av-theme");
      const vt = document.startViewTransition(() => base());
      vt.finished.finally(() => document.documentElement.classList.remove("av-theme"));
    };
  }

  ready(() => {
    if (document.body.classList.contains("focus")) return;           // the interview room stays calm

    /* charts draw themselves in */
    if (window.Chart && !calm) { try { Chart.defaults.animation = { duration: 1400, easing: "easeOutQuart" }; } catch (e) { } }

    /* the sidebar slides in once per session */
    const side = $(".side");
    if (side && !calm) {
      let seen = false; try { seen = sessionStorage.getItem("rw-side") === "1"; sessionStorage.setItem("rw-side", "1"); } catch (e) { }
      if (!seen) { Array.from(side.children).forEach((c, i) => S(c).setProperty("--i", Math.min(i, 18))); document.body.classList.add("av-first"); setTimeout(() => document.body.classList.remove("av-first"), 1800); }
    }

    if (calm) return;

    /* ---- scroll position for parallax (public pages scroll the window, the app scrolls .main) ---- */
    const pars = $$(".lp-hero .hero-frame,.lp-hero .aurora");
    if (pars.length) {
      let tick = false;
      const upd = () => { tick = false; const y = Math.min(scrollY, 900); pars.forEach(p => S(p).setProperty("--py", (p.classList.contains("aurora") ? y * .18 : -y * .06).toFixed(1) + "px")); };
      addEventListener("scroll", () => { if (!tick) { tick = true; requestAnimationFrame(upd); } }, { passive: true });
    }

    /* ---- landing hero: a quiet network of light that leans toward the cursor ---- */
    const hero = $(".lp-hero");
    if (hero && innerWidth > 760) {
      const cv = document.createElement("canvas"); cv.className = "av-net"; cv.setAttribute("aria-hidden", "true"); hero.prepend(cv);
      const ctx = cv.getContext("2d");
      let W = 0, H = 0, dpr = Math.min(devicePixelRatio || 1, 2), pts = [], mx = -999, my = -999, run = true, vis = true, raf = 0, col = "53,86,240";
      const readCol = () => { const dark = document.documentElement.dataset.theme === "dark"; col = dark ? "142,157,255" : "53,86,240"; };
      const size = () => { const r = cv.getBoundingClientRect(); W = r.width; H = r.height; cv.width = W * dpr; cv.height = H * dpr; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); const n = Math.round(Math.min(70, W * H / 15000)); pts = Array.from({ length: n }, () => ({ x: Math.random() * W, y: Math.random() * H, vx: (Math.random() - .5) * .28, vy: (Math.random() - .5) * .28, r: Math.random() * 1.4 + .7 })); };
      const draw = () => {
        raf = 0; if (!run || !vis) return;
        ctx.clearRect(0, 0, W, H);
        for (let i = 0; i < pts.length; i++) {
          const p = pts[i]; p.x += p.vx; p.y += p.vy; if (p.x < 0 || p.x > W) p.vx *= -1; if (p.y < 0 || p.y > H) p.vy *= -1;
          const dx = mx - p.x, dy = my - p.y, d = Math.hypot(dx, dy); if (d < 160 && d > 1) { p.x += dx / d * .5; p.y += dy / d * .5; }
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r, 0, 6.283); ctx.fillStyle = `rgba(${col},.55)`; ctx.fill();
          for (let j = i + 1; j < pts.length; j++) { const q = pts[j], ex = p.x - q.x, ey = p.y - q.y, e = ex * ex + ey * ey; if (e < 14400) { ctx.strokeStyle = `rgba(${col},${(1 - e / 14400) * .22})`; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y); ctx.stroke(); } }
          if (d < 190) { ctx.strokeStyle = `rgba(61,185,228,${(1 - d / 190) * .5})`; ctx.beginPath(); ctx.moveTo(p.x, p.y); ctx.lineTo(mx, my); ctx.stroke(); }
        }
        raf = requestAnimationFrame(draw);
      };
      const go = () => { if (!raf && run && vis) raf = requestAnimationFrame(draw); };
      readCol(); size(); go();
      if (fine) hero.addEventListener("pointermove", e => { const r = cv.getBoundingClientRect(); mx = e.clientX - r.left; my = e.clientY - r.top; }, { passive: true });
      hero.addEventListener("pointerleave", () => { mx = my = -999; });
      addEventListener("resize", () => { clearTimeout(size.t); size.t = setTimeout(() => { size(); }, 200); });
      document.addEventListener("visibilitychange", () => { run = !document.hidden; go(); });
      if ("IntersectionObserver" in window) new IntersectionObserver(es => { vis = es[0].isIntersecting; go(); }).observe(hero);
      new MutationObserver(readCol).observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    }

    /* ---- landing hero: three small proofs float around the practice window ---- */
    const frame = $(".lp-hero .hero-frame");
    if (hero && frame && innerWidth > 1100) {
      const svg = p => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
      const chips = [
        { x: .01, y: -.15, t: 7.5, dl: 0, h: `<span class="ic">${svg('<path d="M20 6 9 17l-5-5"/>')}</span><span>Sources checked<small>every claim is marked</small></span>` },
        { x: .70, y: -.17, t: 6.5, dl: -2, h: `<span class="ring" style="--p:82"><b>82</b></span><span>Readiness<small>example score</small></span>` },
        { x: .5, y: 1.03, t: 8, dl: -4, h: `<span class="live"></span><span>Panel is ready<small>up to 5 interviewers</small></span>` }
      ].map(c => { const el = document.createElement("div"); el.className = "av-chip"; el.setAttribute("aria-hidden", "true"); el.innerHTML = c.h; el.style.setProperty("--t", c.t + "s"); el.style.setProperty("--dl", c.dl + "s"); el._c = c; hero.appendChild(el); return el; });
      const place = () => chips.forEach(el => { const c = el._c; el.style.left = (frame.offsetLeft + frame.offsetWidth * c.x) + "px"; el.style.top = (frame.offsetTop + frame.offsetHeight * c.y) + "px"; });
      const show = () => { place(); chips.forEach((el, i) => setTimeout(() => el.classList.add("in"), 2400 + i * 450)); };
      show();
      addEventListener("resize", () => { if (innerWidth > 1100) place(); });
      if ("ResizeObserver" in window) new ResizeObserver(place).observe(frame);
    }

    /* ---- headings arrive word by word as they enter the screen ---- */
    if ("IntersectionObserver" in window) {
      const heads = $$(".lp-h2,.rw-film-head h2,.lp-split h2,.gd-head h1,.gd-head h2").filter(h => !h.querySelector("*") && h.textContent.trim().length);
      const ioH = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); ioH.unobserve(e.target); } }), { threshold: .3 });
      heads.forEach(h => {
        const txt = h.textContent.trim(); h.setAttribute("aria-label", txt); h.classList.add("av-split");
        h.innerHTML = txt.split(/\s+/).map((w, i) => `<span class="av-w" aria-hidden="true"><span style="--wi:${i}">${w.replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]))}</span></span>`).join(" ");
        ioH.observe(h);
      });
      setTimeout(() => heads.forEach(h => h.classList.add("in")), 6000);   // never leave a heading hidden

      /* sections draw their light line when they come into view */
      const secs = $$("section.sec.wrap");
      const ioS = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { e.target.classList.add("in"); ioS.unobserve(e.target); } }), { threshold: .08 });
      secs.forEach(s => ioS.observe(s)); setTimeout(() => secs.forEach(s => s.classList.add("in")), 6000);
    }

    /* ---- the top menu shows which part of the landing page you are in ---- */
    const links = $$('.nav a.lk[href^="/#"]');
    if (links.length && "IntersectionObserver" in window && location.pathname === "/") {
      const map = new Map(); links.forEach(a => { const el = document.getElementById(a.getAttribute("href").slice(2)); if (el) map.set(el, a); });
      const ioN = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { links.forEach(l => l.classList.remove("on")); const a = map.get(e.target); if (a) a.classList.add("on"); } }), { rootMargin: "-45% 0px -50% 0px" });
      map.forEach((a, el) => ioN.observe(el));
    }

    /* ---- dashboard hero: small lights rise and fade ---- */
    const bg = $(".mc-bg");
    if (bg) for (let i = 0; i < 16; i++) {
      const s = document.createElement("b"); s.className = "av-spark"; s.setAttribute("aria-hidden", "true");
      s.style.left = (6 + Math.random() * 88) + "%"; s.style.top = (10 + Math.random() * 78) + "%"; s.style.setProperty("--t", (3 + Math.random() * 4) + "s"); s.style.setProperty("--dl", (-Math.random() * 6) + "s");
      bg.appendChild(s);
    }

    /* ---- sign-in and sign-up: the art panel gets three slow lights ---- */
    const art = $(".au-art");
    if (art) for (let i = 0; i < 3; i++) { const o = document.createElement("i"); o.className = "av-orb"; o.setAttribute("aria-hidden", "true"); art.prepend(o); }

    /* ---- cards get a light edge that travels round the border (fine pointers only) ---- */
    if (fine) $$(".iv-card,.lp-why a,.dx-list a,.cmp,.grid>.glass,.grid>div>.glass").forEach(el => {
      if (el.closest(".rm,.film,.sv")) return;
      const pos = getComputedStyle(el).position; if (pos !== "static" && pos !== "relative") return;   // never change how something is placed
      if (pos === "static") el.classList.add("av-rel"); el.classList.add("av-edge");
    });
  });
})();
