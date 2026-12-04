/* Research overlay: a stage that shows the work being done for the step that is running (reading official pages, scanning candidate accounts, watching interview videos, writing the briefing, choosing the panel), with the real research steps ticking off.
   Needs post() from app.js and the #rs overlay + #rs-ui data rendered by workspace.html. */
(function () {
  const dataEl = document.getElementById("rs-ui"), root = document.getElementById("rs");
  if (!dataEl || !root) return;
  const ui = JSON.parse(dataEl.textContent), $ = id => document.getElementById(id), R = (a, b) => a + Math.random() * (b - a);
  const stage = $("rs-stage"), cv = $("rs-cv"), hud = $("rs-hud"), cnt = $("rs-cnt");
  let fx = null, timer = null, startedAt = 0, noteTimer = null, cycle = null, current = "", lastKey = "", domains = [];
  const seen = new Set();
  /* which animation a step gets, from what the step is actually doing. The last two steps are fixed; the rest are matched by the words in their label. */
  const RULES = [
    [/competitor|rival|alternative|positioning|peers/i, "radar"],
    [/fund|invest|valuation|market|numbers|pay\b|pay,|fees|financ|benchmark|pass rate|success rate|traction|business model|terms|award size|rankings|salary/i, "market"],
    [/video|transcript/i, "video"],
    [/experience|review|people who did|reported|awardee|fellows|refused/i, "voices"],
    [/news|latest|recent|current topics|changes/i, "news"],
    [/official|document|guideline|pdf|requirement|admission|exam|version|rules|criteria|process|selection|review process/i, "docs"],
    [/blog|newsletter|write-up|long/i, "write"],
    [/founder|team|culture|host|mentor|judge|faculty|funder|investor|values|people/i, "people"],
    [/question|ask|scenario|format|practice|trap|objection/i, "questions"],
    [/competenc|assess|exercise|domain|skills|stage|technical|tech stack|feasib|demands/i, "helix"],
    [/problem|sector|context|company|role|course|department|scheme|programme|fellowship|hackathon|space|landscape|internship|how they hire|how the interview/i, "crawl"]
  ];
  const POOL = ["crawl", "globe", "docs", "people", "helix", "market", "news", "radar", "questions", "voices"];
  function sceneFor(i) {
    const n = ui.steps.length; if (i >= n - 1) return "panel"; if (i === n - 2) return "write";
    const lab = ui.steps[i] || ""; for (const [re, name] of RULES) if (re.test(lab)) return name;
    return POOL[i % POOL.length];
  }
  function setScene(name, label) {
    if (!fx) return; fx.scene(name, label, domains); current = name;
  }
  function play(active, step) {
    const idx = (active && active.length) ? active.slice().sort((a, b) => a - b) : [step || 0], key = idx.join(",");
    if (key === lastKey) return; lastKey = key; clearInterval(cycle);
    const go = k => { const i = idx[k % idx.length]; let nm = sceneFor(i); if (idx.length > 1 && nm === current) { const alt = idx.map(sceneFor).find(x => x !== current); if (alt) nm = alt; } setScene(nm, ui.steps[i]); };
    let k = 0; go(0); if (idx.length > 1) cycle = setInterval(() => go(++k), 3600);
  }

  function setup() {
    root.dataset.kind = ui.kind; stage.style.setProperty("--acc", (ui.colors && ui.colors[0]) || "#8E9DFF"); current = ""; lastKey = ""; domains = [];
    if (!fx && window.RWFX) fx = RWFX.mount(cv, hud); else if (fx) { fx.resume(); fx.size(); }
    $("rs-title").textContent = ui.title + (ui.name ? ": " + ui.name : "");
    $("rs-steps").innerHTML = ui.steps.map(s => `<li>${s.replace(/</g, "&lt;")}</li>`).join("");
    $("rs-found").innerHTML = ""; $("rs-note").textContent = ""; $("rs-close").hidden = true; if ($("rs-again")) $("rs-again").hidden = true; seen.clear();
  }
  function show(step, found, pr) {
    const lis = $("rs-steps").children, done = new Set((pr && pr.done) || []), active = new Set((pr && pr.active) || []), multi = pr && pr.done;
    for (let i = 0; i < lis.length; i++) lis[i].className = multi ? (done.has(i) ? "done" : active.has(i) ? "on" : "") : (i < step ? "done" : i === step ? "on" : "");
    const names = multi ? [...active].sort((a, b) => a - b).map(i => ui.steps[i]).filter(Boolean) : [ui.steps[step]].filter(Boolean);
    if (names.length) $("rs-step").textContent = names.join("  ·  ");
    play(multi ? [...active] : [step], step);
    domains = (found || []).slice(); if (fx) fx.domains(domains); cnt.textContent = domains.length ? domains.length + " sources" : "";
    (found || []).forEach(d => { if (seen.has(d)) return; seen.add(d); const s = document.createElement("span"); s.textContent = d; $("rs-found").appendChild(s); });
  }
  function notes() {
    const t = (Date.now() - startedAt) / 1000;
    $("rs-note").textContent = t > 150 ? "Still working. Search is slower than usual right now, hang on." : t > 50 ? "Good research takes a minute or two: each angle is searched and checked separately." : "";
  }
  function open() { setup(); startedAt = Date.now(); root.hidden = false; document.body.style.overflow = "hidden"; show(0, [], null); clearInterval(noteTimer); noteTimer = setInterval(notes, 3000); }
  function fail(msg) {
    clearTimeout(timer); clearInterval(noteTimer); clearInterval(cycle); if (fx) fx.stop(); $("rs-step").textContent = "Research could not finish"; $("rs-note").textContent = msg || "Something went wrong. Please try again.";
    $("rs-steps").querySelectorAll("li.on").forEach(l => l.className = ""); $("rs-close").hidden = false;
    $("rs-close").onclick = () => { root.hidden = true; document.body.style.overflow = ""; location.reload(); };
    let again = $("rs-again");   // finished angles are kept on the server, so trying again only redoes what is missing
    if (!again) { again = document.createElement("button"); again.type = "button"; again.id = "rs-again"; again.className = "btn rs-close"; again.style.marginLeft = ".6rem"; again.textContent = "Try again"; $("rs-close").after(again); }
    again.hidden = false; again.onclick = () => { again.hidden = true; window.rsStart(); };
  }
  function finish() {
    clearInterval(noteTimer); clearInterval(cycle); lastKey = ""; setScene("write", ""); show(ui.steps.length, [], null); $("rs-step").textContent = "Your briefing is ready"; $("rs-note").textContent = "";
    setTimeout(() => location.reload(), 1300);
  }
  async function poll() {
    try {
      const d = await (await fetch(ui.job, { headers: { Accept: "application/json" } })).json(), pr = d.progress || {};
      if (d.state === "error") return fail(d.error);
      if (d.stale) return fail("The last research run stopped unexpectedly. Close this and run research again.");
      if (pr.steps && typeof pr.step === "number") show(pr.step, pr.found, pr);
      if (d.state === "running") timer = setTimeout(poll, 1400); else finish();
    } catch (e) { timer = setTimeout(poll, 3000); }
  }
  window.rsStart = async function (btn) {
    open();
    try { const d = await post(ui.run, {}); if (d.job) poll(); else finish(); }
    catch (e) { fail(e.message); }
  };
  if (ui.running) { open(); poll(); }  // a run is already going (page reloaded): pick it up again
})();
