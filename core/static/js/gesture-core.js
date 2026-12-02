/* ReadyWise hand gestures from hand landmarks. Pure geometry, no browser APIs, so it is tested in Node (node tests/js/gesture.test.js).

   Input: the 21 hand landmarks MediaPipe's Hand Landmarker returns for one hand, as [{x, y}] in image coordinates (0..1, y grows downwards).
   Output: { g, conf } where g is one of raised_hand, open_palm, pointing, thumbs_up, thumbs_down, closed_fist, middle_finger, or null.

   How: for each finger the question is whether its tip is far from the wrist compared with its knuckle (extended) or close (curled). That makes the result independent of
   which way the hand points and of how big it is in the picture. A hand that does not clearly match any pattern returns null: no guess is better than a wrong one.
   This reports what the hand looks like. It never says what the person meant. */
(function (root, factory) { if (typeof module === "object" && module.exports) module.exports = factory(); else root.GestureCore = factory(); })(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  const WRIST = 0, FINGERS = { index: [5, 6, 8], middle: [9, 10, 12], ring: [13, 14, 16], pinky: [17, 18, 20] };   // [knuckle, middle joint, tip]
  const d = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  const EXT = 1.55, CURL = 1.25;   // tip-to-wrist divided by knuckle-to-wrist

  function fingerState(L, [mcp, , tip]) {
    const r = d(L[tip], L[WRIST]) / Math.max(1e-6, d(L[mcp], L[WRIST]));
    return { r, state: r >= EXT ? "ext" : r <= CURL ? "curl" : "mid", margin: r >= EXT ? Math.min(1, (r - EXT) / .6 + .5) : r <= CURL ? Math.min(1, (CURL - r) / .45 + .5) : 0 };
  }
  function thumbState(L) {   // the thumb folds sideways, so compare its tip with the base of the little finger and the index knuckle
    const tip = L[4], ip = L[3], mcp = L[2], handSize = Math.max(1e-6, d(L[WRIST], L[9]));
    const out = d(tip, L[17]) / handSize, bent = d(tip, L[WRIST]) < d(ip, L[WRIST]) * 1.02;
    return { ext: out > .95 && !bent, curl: out < .75 || bent, up: tip.y < mcp.y - handSize * .25, down: tip.y > mcp.y + handSize * .25 };
  }

  function classify(L) {
    if (!Array.isArray(L) || L.length < 21) return { g: null, conf: 0 };
    const f = {}; for (const k of Object.keys(FINGERS)) f[k] = fingerState(L, FINGERS[k]);
    const th = thumbState(L), states = Object.values(f).map(x => x.state), ext = states.filter(s => s === "ext").length, curl = states.filter(s => s === "curl").length;
    const conf = names => +Math.min(...names.map(n => f[n].margin)).toFixed(2);
    const others = names => Object.keys(f).filter(k => !names.includes(k));
    // middle finger: only the middle finger is clearly out, the other three clearly folded
    if (f.middle.state === "ext" && others(["middle"]).every(k => f[k].state === "curl")) return { g: "middle_finger", conf: conf(Object.keys(f)) };
    // pointing: only the index finger out
    if (f.index.state === "ext" && others(["index"]).every(k => f[k].state === "curl")) return { g: "pointing", conf: conf(Object.keys(f)) };
    // thumbs up or down: the four fingers folded and the thumb clearly out and clearly up or down
    if (curl === 4 && th.ext && (th.up || th.down)) return { g: th.up ? "thumbs_up" : "thumbs_down", conf: +Math.min(...Object.values(f).map(x => x.margin), .9).toFixed(2) };
    // closed fist: everything folded
    if (curl === 4 && th.curl) return { g: "closed_fist", conf: conf(Object.keys(f)) };
    // open hand: all four fingers out. A raised hand is an open hand held up, with the fingertips above the wrist and the wrist in the upper part of the picture.
    if (ext === 4) {
      const up = Object.values(FINGERS).every(([, , tip]) => L[tip].y < L[WRIST].y - .05), high = L[WRIST].y < .62;
      return { g: up && high ? "raised_hand" : "open_palm", conf: conf(Object.keys(f)) };
    }
    return { g: null, conf: 0 };
  }

  /* many hands in one frame: the best reading for each */
  function classifyAll(hands) { return (hands || []).map(h => classify(h)).filter(x => x.g); }

  return { classify, classifyAll, EXT, CURL };
});
