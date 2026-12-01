/* ReadyWise Studio motion. Authored moments only; everything is progressive and off for prefers-reduced-motion.
   1. The "how it works" line draws as you scroll and lights each step.
   2. Panel portraits drift at slightly different speeds (parallax).
   3. The interview-types marquee speeds up with your scroll and eases back.
   4. Headings with .hl get their amber underline when they come into view.
   5. Number tiles and cards lift on press. */
(function () {
  "use strict";
  var calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  function ready(fn) { document.readyState === "loading" ? document.addEventListener("DOMContentLoaded", fn) : fn(); }

  ready(function () {
    if (document.body.classList.contains("focus")) return;     // the interview room stays calm

    /* 1. timeline */
    var ol = document.querySelector(".lp-steps");
    if (ol) {
      var line = document.createElement("i"); line.className = "lp-line"; line.setAttribute("aria-hidden", "true"); ol.appendChild(line);
      var steps = $$("li", ol);
      var upd = function () {
        var r = ol.getBoundingClientRect(), vh = innerHeight, vertical = getComputedStyle(ol).gridTemplateColumns.split(" ").length === 1;
        var p = Math.max(0, Math.min(1, (vh * .78 - r.top) / (vertical ? r.height : Math.max(vh * .35, 260))));
        ol.style.setProperty("--p", calm ? 1 : p.toFixed(3));
        steps.forEach(function (li, i) { li.classList.toggle("lit", calm || p >= (i / steps.length) + .02); });
      };
      addEventListener("scroll", upd, { passive: true }); addEventListener("resize", upd); upd();
    }

    if (calm) return;

    /* 2. parallax on portraits */
    var figs = $$("[data-parallax]");
    if (figs.length && innerWidth > 900) {
      var tick = false;
      var par = function () {
        tick = false;
        figs.forEach(function (f, i) {
          var r = f.getBoundingClientRect(); if (r.bottom < -100 || r.top > innerHeight + 100) return;
          var c = (r.top + r.height / 2 - innerHeight / 2) / innerHeight;
          f.style.setProperty("--py", (c * (i % 2 ? -26 : 18)).toFixed(1) + "px");
        });
      };
      addEventListener("scroll", function () { if (!tick) { tick = true; requestAnimationFrame(par); } }, { passive: true }); par();
    }

    /* 3. marquee speeds up with scroll */
    var last = scrollY, vel = 0, mq = null;
    var loop = function () {
      var y = scrollY; vel += (Math.min(Math.abs(y - last), 60) - vel) * .12; last = y;
      if (!mq) { var ul = document.querySelector("ul.marquee"); mq = ul && ul.getAnimations && ul.getAnimations()[0]; }
      if (mq) mq.playbackRate = 1 + vel * .18;
      requestAnimationFrame(loop);
    };
    if (document.querySelector(".lp-types")) requestAnimationFrame(loop);

    /* 4. underline draws when a .hl scrolls into view (the hero one runs on load) */
    var io = new IntersectionObserver(function (es) { es.forEach(function (e) { if (e.isIntersecting) { e.target.classList.add("hl-in"); io.unobserve(e.target); } }); }, { threshold: .6 });
    $$("[data-hl]").forEach(function (el) { io.observe(el); });
  });
})();
