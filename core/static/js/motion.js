/* ReadyWise motion. One small script, no dependencies. It only adds classes and CSS variables; polish.css does the drawing.
   Off for prefers-reduced-motion, quiet inside the interview room, and nothing here is needed for the app to work. */
(function () {
  "use strict";
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fine = matchMedia("(hover:hover) and (pointer:fine)").matches;
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const styleOf = Object.getOwnPropertyDescriptor(HTMLElement.prototype, "style");
  const S = el => (styleOf && styleOf.get ? styleOf.get.call(el) : el.style);   // a form with a field named "style" hides its own .style
  const ready = fn => document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", fn) : fn();

  ready(() => {
    if (document.body.classList.contains("focus")) return;   // the interview room stays calm

    /* scroll progress + nav tightening (the page scrolls on public pages, the main column scrolls inside the app) */
    const bar = document.createElement("div"); bar.id = "rw-progress"; document.body.appendChild(bar);
    const nav = document.querySelector(".nav"), col = document.querySelector(".main"); let tick = false;
    const onScroll = () => {
      tick = false; const h = document.documentElement;
      const y = col && col.scrollHeight > col.clientHeight ? col.scrollTop : scrollY, max = col && col.scrollHeight > col.clientHeight ? col.scrollHeight - col.clientHeight : h.scrollHeight - innerHeight;
      bar.style.transform = `scaleX(${max > 0 ? Math.min(1, y / max) : 0})`; if (nav) nav.classList.toggle("scrolled", y > 12);
    };
    const queue = () => { if (!tick) { tick = true; requestAnimationFrame(onScroll); } };
    addEventListener("scroll", queue, { passive: true }); if (col) col.addEventListener("scroll", queue, { passive: true }); onScroll();

    /* safety: an intro or video that died must never leave the page locked */
    let guard = 0; const unlock = setInterval(() => {
      guard++; const html = document.documentElement;
      if (html.style.overflow === "hidden" && !document.getElementById("rw-intro") && !document.getElementById("rw-reveal")) { html.style.overflow = ""; }
      if (guard > 12) clearInterval(unlock);
    }, 2500);

    /* leaving a page: a short fade where the browser has no view transitions */
    if (!calm && !("startViewTransition" in document)) {
      document.addEventListener("click", e => {
        const a = e.target.closest && e.target.closest("a[href]"); if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
        const u = new URL(a.href, location.href); if (u.origin !== location.origin || a.target || a.hasAttribute("download") || (u.pathname === location.pathname && u.hash)) return;
        document.documentElement.classList.add("leaving"); setTimeout(() => { location.href = a.href; }, 190); e.preventDefault();
      });
      addEventListener("pageshow", () => document.documentElement.classList.remove("leaving"));
    }

    /* the readiness ring fills when it appears */
    document.querySelectorAll(".mc-ring").forEach(r => { r.style.setProperty("--p", r.dataset.pct || 0); setTimeout(() => r.classList.add("go"), 120); });
    if (calm) return;

    /* hero: aurora and dot-matrix field */
    const hero = document.querySelector(".lp-hero");
    if (hero) {
      const au = document.createElement("div"); au.className = "aurora"; au.setAttribute("aria-hidden", "true"); au.innerHTML = "<i></i><i></i><i></i>";
      const dots = document.createElement("div"); dots.className = "dotfield"; dots.setAttribute("aria-hidden", "true");
      hero.prepend(dots); hero.prepend(au);
      if (fine) hero.addEventListener("pointermove", e => { const r = hero.getBoundingClientRect(); dots.style.setProperty("--mx", (e.clientX - r.left) + "px"); dots.style.setProperty("--my", (e.clientY - r.top) + "px"); }, { passive: true });
    }

    /* cursor orb */
    if (fine) {
      const orb = document.createElement("div"); orb.id = "rw-orb"; orb.setAttribute("aria-hidden", "true"); document.body.appendChild(orb);
      let x = innerWidth / 2, y = innerHeight / 3, tx = x, ty = y, raf = 0;
      const loop = () => { x += (tx - x) * .08; y += (ty - y) * .08; orb.style.transform = `translate(${x}px,${y}px)`; raf = (Math.abs(tx - x) + Math.abs(ty - y) > .5) ? requestAnimationFrame(loop) : 0; };
      addEventListener("pointermove", e => { tx = e.clientX; ty = e.clientY; orb.classList.add("on"); if (!raf) raf = requestAnimationFrame(loop); }, { passive: true });
      document.addEventListener("pointerleave", () => orb.classList.remove("on"));
    }

    /* spotlight on cards */
    if (fine) {
      const SEL = ".glass,.pf-tile,.lp-step,.dx-list a,.cmp,.wz-opt,.pick,.iv-card,.lp-why a";
      $$(SEL).forEach(el => {
        if (el.closest(".rm,.film,.sv")) return;
        if (getComputedStyle(el).position === "static") el.classList.add("rel");
        el.classList.add("has-spot"); const s = document.createElement("span"); s.className = "rw-spot"; s.setAttribute("aria-hidden", "true"); el.appendChild(s);
      });
      document.addEventListener("pointermove", e => {
        const el = e.target.closest && e.target.closest(".has-spot"); if (!el) return;
        const r = el.getBoundingClientRect(); S(el).setProperty("--sx", (e.clientX - r.left) + "px"); S(el).setProperty("--sy", (e.clientY - r.top) + "px");
      }, { passive: true });
    }

    /* tilt with glare */
    if (fine) $$("[data-tilt],.lp-panel figure").forEach(el => {
      el.setAttribute("data-tilt", ""); if (getComputedStyle(el).position === "static") S(el).position = "relative";
      const g = document.createElement("span"); g.className = "rw-glare"; g.setAttribute("aria-hidden", "true"); el.appendChild(g);
      const max = 9;
      el.addEventListener("pointermove", e => {
        const r = el.getBoundingClientRect(), px = (e.clientX - r.left) / r.width, py = (e.clientY - r.top) / r.height;
        el.classList.add("tilting"); S(el).transform = `perspective(900px) rotateX(${((.5 - py) * max).toFixed(2)}deg) rotateY(${((px - .5) * max * 1.2).toFixed(2)}deg) translateZ(0)`;
        S(el).setProperty("--gx", px * 100 + "%"); S(el).setProperty("--gy", py * 100 + "%");
      });
      el.addEventListener("pointerleave", () => { el.classList.remove("tilting"); S(el).transform = ""; });
    });

    /* magnetic call-to-action */
    if (fine) $$(".lp-cta-row .btn,.au-form .btn.solid").forEach(b => {
      b.setAttribute("data-magnet", "");
      b.addEventListener("pointermove", e => { const r = b.getBoundingClientRect(); b.style.transform = `translate(${((e.clientX - r.left - r.width / 2) * .16).toFixed(1)}px,${((e.clientY - r.top - r.height / 2) * .22).toFixed(1)}px)`; });
      b.addEventListener("pointerleave", () => { b.style.transform = ""; });
    });

    /* press ripple */
    document.addEventListener("pointerdown", e => {
      const b = e.target.closest && e.target.closest(".btn"); if (!b || b.disabled) return;
      const r = b.getBoundingClientRect(), d = Math.max(r.width, r.height) * 2, s = document.createElement("span"); s.className = "rw-ripple";
      s.style.cssText = `width:${d}px;height:${d}px;left:${e.clientX - r.left - d / 2}px;top:${e.clientY - r.top - d / 2}px`; b.appendChild(s); setTimeout(() => s.remove(), 650);
    });

    /* the interview-types strip becomes a slow marquee (the list is doubled, the copy is hidden from screen readers) */
    const ul = document.querySelector(".lp-types ul");
    if (ul) {
      ul.classList.add("marquee"); ul.parentElement.classList.add("mq");
      $$("li", ul).forEach(li => { const c = li.cloneNode(true); c.setAttribute("aria-hidden", "true"); ul.appendChild(c); });
    }

    /* scroll reveals: images wipe in, text rises, siblings stagger */
    if ("IntersectionObserver" in window) {
      const groups = new Map();
      const targets = $$(".lp-rows>*,.lp-steps>li,.lp-panel figure,.lp-why a,.lp-status,.gd-tr,.dx-strip>div,.dx-next,.pg-card,.dx-list,.grid>.glass,.grid>div>.glass,.cmp,.tk-wrap section,.rp-pri>li,.rp-good>li").filter(el => !el.classList.contains("rv") && !el.closest(".rm,.film"));
      targets.forEach(el => {
        const p = el.parentElement, n = groups.get(p) || 0; groups.set(p, n + 1);
        S(el).setProperty("--d", Math.min(n, 8) * .07 + "s");
        el.classList.add("m-pre"); if (el.matches(".lp-panel figure")) el.classList.add("m-wipe");
      });
      const io = new IntersectionObserver(es => es.forEach(e => { if (e.isIntersecting) { const t = e.target; t.classList.add("m-in"); io.unobserve(t); setTimeout(() => t.classList.remove("m-pre", "m-in", "m-wipe", "m-left"), 1500); } }), { threshold: .12, rootMargin: "0px 0px -6% 0px" });
      targets.forEach(el => io.observe(el));
      setTimeout(() => targets.forEach(el => { el.classList.add("m-in"); setTimeout(() => el.classList.remove("m-pre", "m-in", "m-wipe", "m-left"), 1500); }), 4000);   // never leave anything hidden
    }

    /* count-up for the big numbers (first number found in the element, text around it is kept) */
    const nums = $$(".dx-strip b,.dx-count b,.tk-strip b,.rp-score b,.strip b,.mc-in b,.lp-stats b").filter(el => /^\s*\d+(\.\d+)?\s*$/.test(el.firstChild && el.firstChild.nodeType === 3 ? el.firstChild.textContent : ""));
    if (nums.length && "IntersectionObserver" in window) {
      const io2 = new IntersectionObserver(es => es.forEach(e => {
        if (!e.isIntersecting) return; io2.unobserve(e.target);
        const node = e.target.firstChild, end = parseFloat(node.textContent), dec = (node.textContent.split(".")[1] || "").length, t0 = performance.now(), dur = 1100;
        const step = t => { const k = Math.min(1, (t - t0) / dur), v = end * (1 - Math.pow(1 - k, 3)); node.textContent = v.toFixed(dec); if (k < 1) requestAnimationFrame(step); else node.textContent = end.toFixed(dec); };
        requestAnimationFrame(step);
      }), { threshold: .4 });
      nums.forEach(n => io2.observe(n));
    }
  });
})();
