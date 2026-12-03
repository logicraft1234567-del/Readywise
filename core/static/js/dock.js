/* ReadyWise floating dock (desktop). Rests as icon-only glass pills; opens when the pointer comes near, with a GSAP choreography.
   - proximity: as the pointer nears the left edge the pills lean toward it and a light ring wakes up (--prox, 0 to 1)
   - open: the pills spring wide, icons spin in, labels rise letter by letter, a shock ring and sparks fire from the edge
   - while open: a light glides between rows, rows near the pointer swell like a dock
   Keyboard: focus inside the dock opens it, Esc closes it. Touch (wide tablets): a first tap opens it. Nothing here is needed for navigation to work. */
(function () {
  "use strict";
  const dock = document.getElementById("side");
  if (!dock || !dock.classList.contains("dock")) return;
  const D = document, mqD = matchMedia("(min-width:1001px)"), calmQ = matchMedia("(prefers-reduced-motion: reduce)"), fine = matchMedia("(hover:hover) and (pointer:fine)");
  const nav = dock.querySelector(".dk-nav"), hi = dock.querySelector(".dk-hi"), pills = [...dock.querySelectorAll(".dk-pill")];
  const rows = [...dock.querySelectorAll(".dk-i")];
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
  let state = "idle", prox = 0, proxT = 0, raf = 0, mx = 0, my = 0, closeT = 0, dwellT = 0, enterT = 0, tl = null, fxRaf = 0, lastEv = null;

  /* letters: each label is split once so it can rise letter by letter. The link keeps its aria-label, so nothing is lost for screen readers. */
  dock.querySelectorAll(".t").forEach(t => {
    const txt = t.textContent; if (!txt.trim() || t.querySelector(".ch")) return;
    t.setAttribute("aria-hidden", "true"); t.textContent = "";
    [...txt].forEach(c => { const s = D.createElement("span"); s.className = "ch"; s.textContent = c === " " ? "\u00a0" : c; t.appendChild(s); });
  });

  const navRight = () => { const r = (nav || dock).getBoundingClientRect(); return r.right; };

  /* ---------- proximity (collapsed) ---------- */
  function loop() {
    prox += (proxT - prox) * .16;
    if (Math.abs(proxT - prox) < .004) prox = proxT;
    dock.style.setProperty("--prox", prox.toFixed(3));
    raf = (prox !== proxT) ? requestAnimationFrame(loop) : 0;
  }
  const setProx = v => { proxT = v; if (!raf && !calmQ.matches) raf = requestAnimationFrame(loop); else if (calmQ.matches) { prox = v; dock.style.setProperty("--prox", v); } };

  /* ---------- open / close ---------- */
  function open() {
    clearTimeout(closeT); clearTimeout(dwellT); clearTimeout(enterT);
    if (state === "open" || !mqD.matches) return;
    state = "open"; dock.dataset.state = "open"; setProx(0); play();
  }
  function close(now) {
    clearTimeout(dwellT); clearTimeout(enterT); clearTimeout(closeT);
    if (state !== "open") return;
    const go = () => {
      state = "idle"; dock.dataset.state = "idle"; if (tl) { tl.kill(); tl = null; }
      rows.forEach(r => r.style.removeProperty("--m")); if (nav) nav.classList.remove("hov");
      if (window.gsap) gsap.set(dock.querySelectorAll(".ic,.t,.dk-who,.dk-brand img,.dk-pill"), { clearProps: "all" });
    };
    if (now) go(); else closeT = setTimeout(go, 100);
  }

  function play() {
    if (calmQ.matches || !window.gsap) return;
    if (tl) tl.kill();
    /* short and light: only transform/opacity, no blur filters, no particles */
    const icons = dock.querySelectorAll(".dk-i .ic,.dk-new .ic"), labels = dock.querySelectorAll(".dk-i .t,.dk-new .t,.dk-brand .t,.dk-who");
    tl = gsap.timeline({ defaults: { overwrite: "auto" } });
    tl.fromTo(icons, { scale: .7 }, { scale: 1, duration: .22, ease: "back.out(2)", stagger: .012, clearProps: "scale" }, 0)
      .fromTo(labels, { x: -8 }, { x: 0, duration: .22, ease: "power2.out", stagger: .01, clearProps: "x" }, .03);
  }

  /* ---------- while open: pointer-following effects ---------- */
  function fx() {
    fxRaf = 0; const e = lastEv; if (!e || state !== "open") return;
    pills.forEach(p => { const r = p.getBoundingClientRect(); if (e.clientY >= r.top - 40 && e.clientY <= r.bottom + 40) { p.style.setProperty("--mx", (e.clientX - r.left) + "px"); p.style.setProperty("--my", (e.clientY - r.top) + "px"); } });
    const over = e.target && e.target.closest ? e.target.closest(".dk-i") : null, nr = nav.getBoundingClientRect();
    rows.forEach(r => { const b = r.getBoundingClientRect(), c = b.top + b.height / 2, m = b.height ? clamp(1 - Math.abs(e.clientY - c) / 110, 0, 1) : 0; r.style.setProperty("--m", (e.clientX < navRight() + 10 ? m : 0).toFixed(3)); });
    if (over && hi) { const b = over.getBoundingClientRect(); hi.style.setProperty("--hy", (b.top - nr.top) + "px"); hi.style.setProperty("--hh", b.height + "px"); nav.classList.add("hov"); }
    else if (nav) nav.classList.remove("hov");
  }

  /* ---------- pointer ---------- */
  D.addEventListener("pointermove", e => {
    if (!mqD.matches || e.pointerType === "touch" || !fine.matches) return;
    mx = e.clientX; my = e.clientY; lastEv = e;
    if (state === "open") {
      if (mx > navRight() + 70) { if (!closeT) closeT = setTimeout(() => { closeT = 0; if (mx > navRight() + 70) close(); }, 120); }
      else { clearTimeout(closeT); closeT = 0; }
      if (!fxRaf) fxRaf = requestAnimationFrame(fx);
      return;
    }
    setProx(clamp(1 - (mx - 30) / 160, 0, 1));
    if (mx <= 34) { if (!dwellT) dwellT = setTimeout(() => { dwellT = 0; if (mx <= 44) open(); }, 20); }
    else if (dwellT) { clearTimeout(dwellT); dwellT = 0; }
  }, { passive: true });
  pills.forEach(p => p.addEventListener("pointerenter", e => { if (e.pointerType === "touch" || !fine.matches) return; clearTimeout(enterT); enterT = setTimeout(open, 0); }));
  D.documentElement.addEventListener("mouseleave", () => { setProx(0); close(); });
  addEventListener("blur", () => { setProx(0); close(true); });

  /* ---------- keyboard ---------- */
  dock.addEventListener("focusin", e => { if (e.target.matches && e.target.matches(":focus-visible")) open(); });
  dock.addEventListener("focusout", e => { if (!e.relatedTarget || !dock.contains(e.relatedTarget)) close(); });
  D.addEventListener("keydown", e => { if (e.key === "Escape" && state === "open") { close(true); if (dock.contains(D.activeElement)) D.activeElement.blur(); } });

  /* ---------- touch (wide tablets): the first tap opens, a tap elsewhere closes ---------- */
  dock.addEventListener("click", e => { if (!fine.matches && state !== "open" && mqD.matches) { e.preventDefault(); e.stopPropagation(); open(); } }, true);
  D.addEventListener("pointerdown", e => { if (state === "open" && !fine.matches && !dock.contains(e.target)) close(true); });

  /* leave collapsed whenever a page is shown (also from the back/forward cache) and just before navigating away */
  addEventListener("pageshow", () => { state = "open"; close(true); setProx(0); });
  dock.addEventListener("click", e => { if (e.target.closest && e.target.closest("a[href]") && (fine.matches)) { setTimeout(() => close(true), 60); } });
  mqD.addEventListener && mqD.addEventListener("change", e => { if (!e.matches) { state = "open"; close(true); } });

  /* a first-visit hint: the icons ripple once so people know the dock is alive */
  (function hint() {
    if (calmQ.matches || !window.gsap || !mqD.matches || !fine.matches) return;
    let seen = false; try { seen = sessionStorage.getItem("rw-dock-hint") === "1"; sessionStorage.setItem("rw-dock-hint", "1"); } catch (e) { }
    if (seen) return;
    setTimeout(() => { if (state === "open") return; gsap.fromTo(dock.querySelectorAll(".dk-i .ic,.dk-new .ic"), { x: 0 }, { x: 9, duration: .35, ease: "power2.out", yoyo: true, repeat: 1, stagger: .06, clearProps: "x" }); }, 1400);
  })();
})();
