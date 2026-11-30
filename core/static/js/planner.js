/* Planner: draws task cards (plan page, calendar, bell panel, dashboard), ticks tasks off (with a small celebration), shows the grouped notification panel and the once-a-day popup,

   One source of truth: every card is drawn from the same task data by taskHTML(), so a tick shows everywhere at once. */
(function () {
  "use strict";
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const svg = (p, n = 14) => `<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${p}</svg>`;
  const I = {
    check: svg('<path d="M20 6 9 17l-5-5"/>', 15),
    lock: svg('<rect x="4" y="11" width="16" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>', 13),
    book: svg('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>'),
    play: svg('<rect x="2" y="5" width="20" height="14" rx="3"/><path d="m10 9 5 3-5 3z"/>'),
    flag: svg('<path d="M4 22V4M4 4h13l-2 4 2 4H4"/>'),
    x: svg('<path d="M18 6 6 18M6 6l12 12"/>', 16),
    chev: svg('<path d="m6 9 6 6 6-6"/>', 16),
    bell: svg('<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>', 34),
    phone: svg('<path d="M22 16.9v3a2 2 0 0 1-2.2 2 19.8 19.8 0 0 1-8.6-3.1 19.5 19.5 0 0 1-6-6 19.8 19.8 0 0 1-3.1-8.7A2 2 0 0 1 4.1 2h3a2 2 0 0 1 2 1.7c.1.9.4 1.8.7 2.7a2 2 0 0 1-.5 2.1L8.1 9.8a16 16 0 0 0 6 6l1.3-1.3a2 2 0 0 1 2.1-.4c.9.3 1.8.6 2.7.7a2 2 0 0 1 1.7 2z"/>', 34),
    spark: svg('<path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z"/><path d="M19 15l.7 1.8 1.8.7-1.8.7L19 20l-.7-1.8-1.8-.7 1.8-.7z"/>', 13),
    cat: {
      tasks: svg('<path d="m3 17 2 2 4-4M3 7l2 2 4-4M13 6h8M13 12h8M13 18h8"/>', 16),
      interview: svg('<path d="M4 22V4M4 4h13l-2 4 2 4H4"/>', 16),
    },
  };
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const store = {}, KIND = { learn: "Learn", practice: "Practise", mock: "Interview", review: "Review" };
  const today = () => document.body.dataset.today || "";
  const store_ = t => (store[t.id] = t);

  /* ----- one task card ----- */
  function tickBtn(t) {   // any task can be ticked the moment it is done, today's or a later day's
    const label = t.done ? "Mark as not done" : "Mark as done";
    return `<button type="button" class="tick${t.done ? " on" : ""}" data-tick="${t.id}" aria-pressed="${t.done}" aria-label="${esc(label)}: ${esc(t.title)}" title="${esc(label)}">${t.done ? I.check : ""}</button>`;
  }
  function linksHTML(t) {
    const L = t.links || {}, a = (x, ic, word) => x ? `<a href="${esc(x.url)}" target="_blank" rel="noopener">${ic}<span class="l">${x.found ? `<small>${word}</small> ` : ""}${esc(x.label)}</span></a>` : "";
    let iv = "";
    if (L.interview) iv = t.open && !t.done ? `<button type="button" class="btn sm solid" data-start="${L.interview.workspace}">${I.flag}<span class="bl">${esc(L.interview.label)}</span><span class="bs">Start interview</span></button>` : t.done ? "" : `<span class="tk-lock">${I.lock}Interview opens ${esc(t.when)}</span>`;
    return `<div class="tk-links">${a(L.read, I.book, "Read")}${a(L.watch, I.play, "Watch")}${iv}</div>`;
  }
  /* long messages show two lines and a "Read more" button; the open ones are remembered so a refresh does not close them */
  const OPEN = new Set(), UNFOLDED = new Set(), LIMIT = 90;   // UNFOLDED: the notification groups the person has opened (every group starts closed)
  const kid = k => "m-" + String(k).replace(/[^\w-]/g, "");
  function more(text, key, cls = "np-msg") {
    const t = String(text || ""); if (!t) return "";
    if (t.length <= LIMIT) return `<p class="${cls}">${esc(t)}</p>`;
    const open = OPEN.has(key);
    return `<p class="${cls} clamp${open ? " open" : ""}" id="${kid(key)}">${esc(t)}</p><button type="button" class="np-more" data-more="${esc(key)}" aria-expanded="${open}" aria-controls="${kid(key)}">${open ? "Show less" : "Read more"}</button>`;
  }
  function taskHTML(t, o = {}) {
    store_(t);
    const chips = [`<span class="chip">${esc(KIND[t.kind] || t.kind)}</span>`];
    if (o.showWs) chips.push(`<span class="chip">${esc(t.workspace)}</span>`);
    if (t.moved) chips.push(`<span class="chip warn">Moved from ${esc(t.moved.label)}</span>`);
    if (t.auto) chips.push(`<span class="chip soft">Added from your results</span>`);
    if (t.state === "later") chips.push(`<span class="chip">Opens ${esc(t.when)}</span>`);
    const body = o.msg ? more(o.msg, "task-" + t.id, "tk-msg") : (t.detail ? `<p class="tk-d">${esc(t.detail)}</p>` : "");
    return `<article class="tk ${t.state}${t.moved ? " moved" : ""}" data-card="${t.id}" data-compact="${o.compact ? 1 : 0}" data-showws="${o.showWs ? 1 : 0}" ${o.msg ? `data-msg="${esc(o.msg)}"` : ""}>${tickBtn(t)}<div class="tk-main"><div class="tk-t">${esc(t.title)}</div><div class="tk-meta">${chips.join("")}</div>${body}${linksHTML(t)}</div></article>`;
  }

  /* ----- ticking a task ----- */
  function rerender(id) {
    const t = store[id]; if (!t) return;
    $$(`[data-card="${id}"]`).forEach(el => {
      const tmp = document.createElement("div"); tmp.innerHTML = taskHTML(t, { compact: el.dataset.compact === "1", showWs: el.dataset.showws === "1", msg: el.dataset.msg });
      el.replaceWith(tmp.firstElementChild);
    });
    $$(`[data-pill="${id}"]`).forEach(p => { p.classList.toggle("done", t.done); p.classList.toggle("today", !t.done && t.state === "today" && !t.moved); });
  }
  /* the small celebration when a task is ticked: the check draws itself, a ring and sparks leave the circle, a green sweep crosses the card */
  function celebrate(id) {
    $$(`[data-card="${id}"]`).forEach(card => {
      const tb = $(".tick", card); if (!tb) return;
      tb.classList.add("pop"); card.classList.add("tk-win");
      if (!reduce) {
        const n = 12; for (let i = 0; i < n; i++) {
          const sp = document.createElement("i"), a = (i / n) * Math.PI * 2 + Math.random() * .4, r = 20 + Math.random() * 16;
          sp.className = "spark"; sp.style.setProperty("--dx", Math.cos(a) * r + "px"); sp.style.setProperty("--dy", Math.sin(a) * r + "px"); sp.style.setProperty("--d", (Math.random() * 90) + "ms"); sp.dataset.k = i % 3; tb.appendChild(sp);
        }
        setTimeout(() => $$(".spark", tb).forEach(x => x.remove()), 900);
      }
      setTimeout(() => card.classList.remove("tk-win"), 1100);
    });
  }
  async function toggle(id, btn) {
    btn.disabled = true;
    try {
      const d = await post(`/task/${id}/toggle/`), t = store[id];
      if (t) { t.done = d.done; t.state = d.state || (d.done ? "done" : "today"); rerender(id); if (d.done) celebrate(id); }
      toast(d.done ? "Nice. Marked as done." : "Task reopened.");
      // lists that re-sort themselves wait a moment so the celebration is seen before the card moves
      setTimeout(() => document.dispatchEvent(new CustomEvent("rw:task", { detail: d })), d.done && !reduce ? 950 : 0);
    } catch (e) { toast(e.message, true); btn.disabled = false; }
  }
  function startInterview(ws) {
    const f = document.createElement("form"); f.method = "post"; f.action = `/w/${ws}/session/`;
    const i = document.createElement("input"); i.type = "hidden"; i.name = "csrfmiddlewaretoken"; i.value = csrf(); f.appendChild(i); document.body.appendChild(f); f.submit();
  }
  document.addEventListener("click", e => {
    const b = e.target.closest("[data-tick]"); if (b && !b.disabled) { toggle(b.dataset.tick, b); return; }
    const s = e.target.closest("[data-start]"); if (s) { s.disabled = true; startInterview(s.dataset.start); return; }
    const np = $("#notif"); if (np && !np.hidden && !e.target.closest(".np-wrap") && !e.target.closest("#rw-pop")) closePanel();
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape") { closePanel(); const b = $("#bell"); if (b) b.focus(); } });

  /* ----- the plan page: counters follow every tick ----- */
  document.addEventListener("rw:task", e => {
    const d = e.detail || {}, box = $("#plan-list");
    if (box && String(box.dataset.ws) === String(d.workspace_id)) {
      const c = $("#plan-count"); if (c) c.textContent = `${d.done_count}/${d.total} tasks done`;
      const bar = $("#plan-bar"); if (bar && d.total) bar.style.width = Math.round(100 * d.done_count / d.total) + "%";
    }
    refresh();
  });
  function renderPlan() {
    const box = $("#plan-list"), data = $("#plan-data"); if (!box || !data) return;
    const tasks = JSON.parse(data.textContent || "[]");
    if (!tasks.length) { box.innerHTML = `<div class="plan-empty">No plan yet. Run research and choose a panel first for the best result, then generate.</div>`; return; }
    let out = "", cur = "";
    tasks.forEach(t => {
      if (t.due !== cur) { cur = t.due; const n = tasks.filter(x => x.due === cur); out += `${out ? "</div>" : ""}<h4 class="plan-day">${esc(t.when)}${t.when.length > 9 ? "" : ` <small>${esc(new Date(t.due + "T00:00").toLocaleDateString(undefined, { day: "numeric", month: "short" }))}</small>`}<small>· ${n.filter(x => x.done).length}/${n.length} done</small></h4><div class="plan-list">`; }
      out += taskHTML(t);
    });
    box.innerHTML = out + "</div>";
  }

  /* ----- notifications: bell panel + once-a-day popup ----- */
  let last = null;
  const panel = () => $("#notif"), bell = () => $("#bell");
  function closePanel() { const p = panel(); if (p && !p.hidden) { p.hidden = true; bell().setAttribute("aria-expanded", "false"); } }
  function openPanel() { const p = panel(); p.hidden = false; bell().setAttribute("aria-expanded", "true"); const pop = $("#rw-pop"); if (pop) pop.hidden = true; }
  /* one notification. Types: task cards, missed interview dates, interview reminders and plain notes */
  function noteHTML(it) {
    if (it.task) return taskHTML(it.task, { compact: true, showWs: true, msg: it.message });
    if (it.type === "missed") return `<article class="np-note missed"><b>${esc(it.title)}</b>${more(it.message, it.key)}<a href="${esc(it.link)}">${esc(it.label || "Reschedule")}</a></article>`;
    const a = it.type === "interview" ? `<a href="/w/${it.workspace_id}/#interview">Open the practice room</a>` : it.link ? `<a href="${esc(it.link)}">Open</a>` : "";
    return `<article class="np-note ${esc(it.type)}"><b>${esc(it.title)}</b>${more(it.message, it.key)}${a}</article>`;
  }
  function groupsHTML(d) {
    const cats = d.cats || [], known = new Set(cats.map(c => c.key)), out = [];
    cats.forEach(c => {
      const its = d.items.filter(i => (i.cat || "tasks") === c.key); if (!its.length) return;
      const shut = !UNFOLDED.has(c.key), act = its.filter(i => i.task).length;
      out.push(`<section class="np-g" data-g="${c.key}"><button type="button" class="np-gh" id="gh-${c.key}" data-gh="${c.key}" aria-expanded="${!shut}" aria-controls="g-${c.key}"><span class="np-gi">${I.cat[c.key] || ""}</span><span class="np-gt">${esc(c.label)}</span><span class="np-gn${act ? " hot" : ""}">${its.length}</span><span class="np-gc">${I.chev}</span></button><div class="np-gb${shut ? "" : " open"}" id="g-${c.key}" role="region" aria-labelledby="gh-${c.key}"${shut ? " inert" : ""}><div class="np-gi2">${its.map(noteHTML).join("")}</div></div></section>`);
    });
    const rest = d.items.filter(i => !known.has(i.cat || "tasks")); if (rest.length) out.push(`<section class="np-g"><div class="np-gb open"><div class="np-gi2">${rest.map(noteHTML).join("")}</div></div></section>`);
    return out.join("");
  }
  document.addEventListener("click", e => {   // read more / show less, and opening or closing a group, without redrawing (so typed times are kept)
    const m = e.target.closest("[data-more]");
    if (m) { const k = m.dataset.more, p = $("#" + kid(k)); if (!p) return; const o = !OPEN.has(k); o ? OPEN.add(k) : OPEN.delete(k); p.classList.toggle("open", o); m.textContent = o ? "Show less" : "Read more"; m.setAttribute("aria-expanded", o); return; }
    const g = e.target.closest("[data-gh]");
    if (g) { const k = g.dataset.gh, body = $("#g-" + k), unfold = !UNFOLDED.has(k); unfold ? UNFOLDED.add(k) : UNFOLDED.delete(k); if (body) { body.classList.toggle("open", unfold); body.toggleAttribute("inert", !unfold); } g.setAttribute("aria-expanded", unfold); }
  });
  /* Clear all: hides what does not need an answer. Tasks stay in the plan, and a notification that changes comes back */
  document.addEventListener("click", async e => {
    const b = e.target.closest("#np-clear"); if (!b) return; b.disabled = true;
    try { const d = await post("/notifications/clear/", {}); render(d); toast(d.items.length ? "Cleared. What still needs your answer stays." : "All cleared."); }
    catch (err) { toast(err.message, true); }
    b.disabled = false;
  });
  function render(d) {
    last = d;
    const bd = $("#bell-badge"); if (bd) { bd.textContent = d.count; bd.hidden = !d.count; }
    const nt = d.tasks == null ? d.count : d.tasks; const side = $("#side-n"); if (side) { side.textContent = nt; side.hidden = !nt; }
    const tab = $("#tab-n"); if (tab) { tab.textContent = nt; tab.hidden = !nt; }
    const clr = $("#np-clear"); if (clr) clr.hidden = !d.clearable;
    const list = $("#np-list"), typing = list && list.contains(document.activeElement) && /^(INPUT|TEXTAREA)$/.test(document.activeElement.tagName);
    if (list && !typing) list.innerHTML = d.items.length ? groupsHTML(d) : `<div class="np-empty">Nothing to do right now. Your plan is clear.</div>`;
    const f = $("#focus-list");
    if (f) { const t = d.focus || d.items.filter(i => i.task); f.innerHTML = t.length ? t.slice(0, 6).map(i => taskHTML(i.task, { compact: true, showWs: true, msg: i.message })).join("") : `<p class="text-sm" style="color:var(--mut)">All clear. Start a practice interview to keep your skills sharp.</p>`; }
  }
  async function refresh(first) {
    try { const r = await fetch("/notifications/", { headers: { Accept: "application/json" } }); if (!r.ok) return; const d = await r.json(); render(d); if (first) maybePopup(d); } catch (e) { }
  }
  function seenToday() { try { return localStorage.getItem("rw-pop-" + today()); } catch (e) { return "1"; } }
  function markSeen() { try { localStorage.setItem("rw-pop-" + today(), "1"); } catch (e) { } }
  function maybePopup(d) {
    const tasks = d.focus || d.items.filter(i => i.task); if (!tasks.length || seenToday()) return; markSeen();
    const moved = tasks.filter(i => i.task.moved).length, pop = $("#rw-pop"); if (!pop) return;
    const title = moved ? `${moved} missed task${moved > 1 ? "s" : ""} moved to today` : `${tasks.length} task${tasks.length > 1 ? "s" : ""} for today`;
    pop.innerHTML = `<div class="pop-h"><b>${esc(title)}</b><button type="button" class="pop-x" data-pop-close aria-label="Dismiss">${I.x}</button></div><ul>${tasks.slice(0, 3).map(i => `<li data-pop-task="${i.task.id}">${tickBtn(i.task)}<span>${esc(i.task.title)}</span></li>`).join("")}</ul>${tasks.length > 3 ? `<p class="text-sm" style="color:var(--mut);margin-top:.5rem">and ${tasks.length - 3} more</p>` : ""}<div class="pop-a"><button type="button" class="btn sm solid" data-pop-open>See details</button><a class="btn sm" href="/calendar/"><span class="bl">Open calendar</span><span class="bs">Calendar</span></a></div>`;
    pop.hidden = false;
    try { if ("Notification" in window && Notification.permission === "granted" && document.hidden) new Notification("ReadyWise: " + title, { body: tasks.slice(0, 3).map(i => i.task.title).join("\n") }); } catch (e) { }
  }
  document.addEventListener("click", e => {
    if (e.target.closest("[data-pop-close]")) $("#rw-pop").hidden = true;
    if (e.target.closest("[data-pop-open]")) { $("#rw-pop").hidden = true; openPanel(); }
  });
  document.addEventListener("rw:task", e => {   // a tick inside the popup crosses the task out there too
    const d = e.detail || {}, li = $(`[data-pop-task="${d.id}"]`); if (!li) return; li.classList.toggle("done", !!d.done); const tb = $(".tick", li); if (tb) { tb.disabled = false; tb.classList.toggle("on", !!d.done); tb.innerHTML = d.done ? I.check : ""; }
  });

  document.addEventListener("DOMContentLoaded", () => {
    renderPlan();
    const b = bell(); if (!b) return;
    b.addEventListener("click", () => (panel().hidden ? openPanel() : closePanel()));
    const al = $("#np-alerts");
    if (al) {
      if (!("Notification" in window) || Notification.permission !== "default") al.hidden = true;
      al.addEventListener("click", async () => { try { const p = await Notification.requestPermission(); al.hidden = true; if (p === "granted") toast("Desktop alerts are on."); } catch (e) { } });
    }
    refresh(true);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
    setInterval(() => { if (!document.hidden) refresh(); }, 45000);
  });

  window.RW = { taskHTML, store, rerender, refresh, esc, I, celebrate };
})();
