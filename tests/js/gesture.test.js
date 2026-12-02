// Hand gestures from landmarks. These use SYNTHETIC landmark sets built from geometry. They prove the classification rules, not how accurately a camera and
// the Hand Landmarker model find real hands; that needs real-world testing.
const G = require("../../core/static/js/gesture-core.js");
let fails = 0; const ok = (c, m) => { console.log((c ? "ok  : " : "FAIL: ") + m); if (!c) fails++; };

/* a hand pointing straight up in the picture; wrist at (.5,.8). state per finger: "ext" | "curl". rot turns the whole hand (radians) around the wrist. */
function hand(s, o) {
  o = Object.assign({ rot: 0, wx: .5, wy: .8, scale: 1, thumb: "curl", thumbDir: "side" }, o || {});
  const P = [], W = { x: 0, y: 0 }, push = (x, y) => P.push({ x, y });
  push(0, 0);                                                  // 0 wrist
  const cols = { index: -.045, middle: -.005, ring: .035, pinky: .07 }, base = {};
  // thumb: 1..4
  const ts = o.thumb === "ext" ? 1 : 0;
  const tdx = o.thumbDir === "up" ? -.02 : o.thumbDir === "down" ? -.02 : -.12, tdy = o.thumbDir === "up" ? -.2 : o.thumbDir === "down" ? .2 : -.1;
  push(-.04, -.03); push(-.07, -.07);
  if (ts) { push(-.07 + tdx * .5, -.07 + tdy * .5); push(-.07 + tdx, -.07 + tdy); } else { push(-.06, -.1); push(-.03, -.09); }
  for (const k of ["index", "middle", "ring", "pinky"]) {
    const x = cols[k], mcp = { x, y: -.13 };
    push(mcp.x, mcp.y);
    if (s[k] === "ext") { push(x, -.2); push(x, -.26); push(x, -.31); } else { push(x, -.17); push(x + .005, -.12); push(x + .005, -.1); }   // curled: the tip folds back to the palm
  }
  const c = Math.cos(o.rot), n = Math.sin(o.rot);
  return P.map(p => ({ x: o.wx + (p.x * c - p.y * n) * o.scale, y: o.wy + (p.x * n + p.y * c) * o.scale }));
}
const E = "ext", C = "curl";
let r;
r = G.classify(hand({ index: C, middle: E, ring: C, pinky: C })); ok(r.g === "middle_finger" && r.conf >= .7, "only the middle finger out = middle finger (conf " + r.conf + ")");
r = G.classify(hand({ index: E, middle: C, ring: C, pinky: C })); ok(r.g === "pointing", "only the index finger out = pointing");
r = G.classify(hand({ index: C, middle: C, ring: C, pinky: C })); ok(r.g === "closed_fist", "all folded = closed fist");
r = G.classify(hand({ index: E, middle: E, ring: E, pinky: E }, { wy: .55 })); ok(r.g === "raised_hand", "open hand held up high = raised hand");
r = G.classify(hand({ index: E, middle: E, ring: E, pinky: E }, { wy: .8 })); ok(r.g === "open_palm", "open hand low in the picture = open palm (not raised)");
r = G.classify(hand({ index: C, middle: C, ring: C, pinky: C }, { thumb: "ext", thumbDir: "up" })); ok(r.g === "thumbs_up", "fist with thumb up = thumbs up");
r = G.classify(hand({ index: C, middle: C, ring: C, pinky: C }, { thumb: "ext", thumbDir: "down" })); ok(r.g === "thumbs_down", "fist with thumb down = thumbs down");
r = G.classify(hand({ index: E, middle: E, ring: C, pinky: C })); ok(r.g === null, "two fingers out matches nothing: no guess");
r = G.classify(hand({ index: C, middle: E, ring: C, pinky: C }, { rot: Math.PI / 2 })); ok(r.g === "middle_finger", "the middle-finger shape is recognised when the hand is turned sideways");
r = G.classify(hand({ index: C, middle: E, ring: C, pinky: C }, { scale: .3 })); ok(r.g === "middle_finger", "and when the hand is small in the picture");
r = G.classify(hand({ index: C, middle: E, ring: C, pinky: C }, { rot: Math.PI })); ok(r.g === "middle_finger", "and upside down: it is shape, not direction");
r = G.classify([]); ok(r.g === null && r.conf === 0, "no landmarks = no gesture");
r = G.classify(null); ok(r.g === null, "null input is safe");
ok(G.classifyAll([hand({ index: E, middle: C, ring: C, pinky: C }), hand({ index: C, middle: C, ring: C, pinky: C }), hand({ index: E, middle: E, ring: C, pinky: C })]).length === 2, "several hands: only the recognised ones are returned");
process.exit(fails ? 1 : 0);
