/* ReadyWise vision, part two: hands and objects, run entirely in the browser.
   - MediaPipe Hand Landmarker finds up to two hands; gesture-core.js turns their landmarks into a gesture name.
   - MediaPipe Object Detector (EfficientDet-Lite0, trained on the COCO classes) looks for a cell phone, a laptop or a screen.
   Nothing here is uploaded: the camera pictures stay in the page, only a short reading ({gesture, confidence}, phone confidence) goes to the event engine, and only the
   engine's debounced events ever reach the server. If the library or a model cannot be loaded (offline, blocked, old browser) this module reports "unavailable" and
   the rest of the room carries on exactly as before. Library and models are fetched once from a CDN; set window.RW_VISION to self-host them:
   { lib: "<url of vision_bundle.mjs>", wasm: "<url of the wasm folder>", hand: "<url of hand_landmarker.task>", object: "<url of efficientdet_lite0.tflite>" }.
   Limits to keep in mind: a phone is only seen if it is in the camera's view and big enough in the picture; a hand is only seen if it is in view and lit; the models make
   mistakes, which is why readings must persist for seconds before they become events (env-core.js). */
const VisionExtra = (() => {
  "use strict";
  const V = "0.10.14", CDN = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@" + V, GCS = "https://storage.googleapis.com/mediapipe-models";
  const cfg = () => Object.assign({ lib: CDN + "/vision_bundle.mjs", wasm: CDN + "/wasm",
    hand: GCS + "/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
    object: GCS + "/object_detector/efficientdet_lite0/float16/1/efficientdet_lite0.tflite" }, window.RW_VISION || {});
  const api = { state: "off", last: null, lastAt: 0 };
  let hand = null, obj = null, video = null, timer = null, busy = false, handAt = 0, objAt = 0, phone = 0, device = 0, hands = [], seq = 0, off = false;
  const HAND_EVERY = 350, OBJ_EVERY = 1100;   // milliseconds between runs: light enough for a laptop, and a phone is only seen if it stays in view for seconds anyway

  async function load() {
    const c = cfg(); const lib = await import(/* @vite-ignore */ c.lib), fileset = await lib.FilesetResolver.forVisionTasks(c.wasm);
    const mk = async (Cls, base, extra) => { for (const delegate of ["GPU", "CPU"]) { try { return await Cls.createFromOptions(fileset, Object.assign({ baseOptions: Object.assign({ modelAssetPath: base }, { delegate }), runningMode: "VIDEO" }, extra)); } catch (e) { if (delegate === "CPU") throw e; } } };
    hand = await mk(lib.HandLandmarker, c.hand, { numHands: 2, minHandDetectionConfidence: .6, minHandPresenceConfidence: .6, minTrackingConfidence: .6 });
    obj = await mk(lib.ObjectDetector, c.object, { scoreThreshold: .4, maxResults: 6, categoryAllowlist: ["cell phone", "laptop", "tv"] });
  }

  function run() {
    if (busy || off || !video || !video.videoWidth || video.readyState < 2 || video.paused) return; const t = performance.now(); busy = true;
    try {
      if (hand && t - handAt >= HAND_EVERY) {
        handAt = t; const r = hand.detectForVideo(video, t), G = window.GestureCore;
        hands = G ? G.classifyAll(r && r.landmarks || []).map(x => ({ g: x.g, conf: x.conf })) : [];
      }
      if (obj && t - objAt >= OBJ_EVERY) {
        objAt = t; const r = obj.detectForVideo(video, t); phone = device = 0;
        for (const d of (r && r.detections || [])) { const c = d.categories && d.categories[0]; if (!c) continue; if (c.categoryName === "cell phone") phone = Math.max(phone, c.score); else device = Math.max(device, c.score); }
      }
      api.last = { hands, phone, device }; api.lastAt = Date.now();
    } catch (e) { api.state = "unavailable"; api.stop(); }
    busy = false;
  }

  api.start = async function (el) {
    if (api.state === "loading" || api.state === "ready") return; video = el; off = false; api.state = "loading"; const mine = ++seq;
    try { await load(); if (mine !== seq || off) { api.stop(); return; } api.state = "ready"; timer = setInterval(run, 150); }
    catch (e) { console.warn("[vision] hands and objects unavailable:", e && e.message || e); api.state = "unavailable"; api.stop(false); }
  };
  api.stop = function (keepState) {
    off = true; seq++; clearInterval(timer); timer = null; try { if (hand) hand.close(); } catch (e) { } try { if (obj) obj.close(); } catch (e) { }
    hand = obj = null; video = null; api.last = null; hands = []; phone = device = 0; if (keepState !== false) api.state = api.state === "unavailable" ? "unavailable" : "off";
  };
  /* the latest reading if it is fresh, otherwise nothing: a stale reading must never keep an object "visible" */
  api.read = () => api.last && Date.now() - api.lastAt < 3000 ? api.last : null;
  return api;
})();
window.VisionExtra = VisionExtra;
