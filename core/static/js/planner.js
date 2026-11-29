/* Planner: draws task cards (plan page, calendar, bell panel, dashboard), ticks tasks off (with a small celebration), shows the grouped notification panel and the once-a-day popup,
   runs the countdown dials and rings the practice-interview alarm.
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
      invite: svg('<rect width="20" height="16" x="2" y="4" rx="2"/><path d="m22 7-8.97 5.7a1.94 1.94 0 0 1-2.06 0L2 7"/>', 16),
      schedule: svg('<path d="M21 7.5V6a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h3.5"/><path d="M16 2v4M8 2v4M3 10h5"/><circle cx="17.5" cy="17.5" r="4.5"/><path d="M17.5 15.5v2l1 1"/>', 16),
      tasks: svg('<path d="m3 17 2 2 4-4M3 7l2 2 4-4M13 6h8M13 12h8M13 18h8"/>', 16),
      interview: svg('<path d="M4 22V4M4 4h13l-2 4 2 4H4"/>', 16),
      team: svg('<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>', 16),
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
    if (t.who) chips.push(`<span class="chip who"><i data-lucide="user-round" width="11"></i>${esc(t.who)}</span>`);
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
  /* one notification. Types: task cards, invitations, the team schedule (with its own buttons) and plain notes */
  function slotActions(it) {
    const d = it.slot, id = d.id, ws = d.ws, out = [];
    if (d.locked && d.code) out.push(`<div class="np-lock"><span class="np-done" aria-hidden="true">&#10003;</span><div><b>Locked in. You cannot pick busy any more.</b><div class="np-code">Room ID <code>${esc(d.code)}</code></div></div></div>${d.join ? `<div class="np-act"><a class="btn sm solid" href="${esc(d.join)}">Join the room</a></div>` : ""}`);
    else if ((d.state === "open" || d.state === "proceed") && !d.past) out.push(`<div class="np-act"><button type="button" class="btn sm solid" data-vote="yes" data-ws="${ws}" data-slot="${id}" ${d.mine === "yes" ? "disabled" : ""}>I am free</button><button type="button" class="btn sm" data-vote="no" data-ws="${ws}" data-slot="${id}" ${d.mine === "no" ? "disabled" : ""}>I am busy</button></div>`);
    if (d.needs_times) out.push(`<div class="np-times"><label>When are you free instead?<input class="field" type="datetime-local" data-when aria-label="A time you are free"></label><button type="button" class="btn sm solid" data-times data-ws="${ws}" data-slot="${id}">Send my time</button></div>`);
    if (d.can_proceed || d.can_pick) out.push(`<div class="np-act">${d.can_proceed ? `<button type="button" class="btn sm solid" data-proceed data-ws="${ws}" data-slot="${id}">Continue without them</button>` : ""}${d.can_pick ? `<button type="button" class="btn sm" data-pick data-ws="${ws}" data-slot="${id}">${I.spark} Let the AI pick</button>` : ""}</div>`);
    return out.join("");
  }
  function noteHTML(it) {
    if (it.task) return taskHTML(it.task, { compact: true, showWs: true, msg: it.message });
    if (it.type === "invite") return `<article class="np-note invite" data-invite="${it.invite}"><b>${esc(it.title)}</b>${more(it.message, it.key)}<div class="np-act"><button type="button" class="btn sm solid" data-ans="accept">Accept</button><button type="button" class="btn sm" data-ans="decline">Decline</button></div></article>`;
    if (it.type === "slot") {
      const d = it.slot, cd = d.counting ? `<div class="np-cd"><span class="dot"></span><span data-cd-mini data-to="${esc(d.iso)}">Counting down</span></div>` : "";
      return `<article class="np-note slot ${esc(d.state)}${d.ai ? " ai" : ""}" data-slot-card="${d.id}"><b>${d.ai ? I.spark + " " : ""}${esc(it.title)}</b>${cd}${more(it.message, it.key)}${slotActions(it)}<a href="/w/${d.ws}/team/">Open the team page and chat</a></article>`;
    }
    if (it.type === "missed") return `<article class="np-note missed"><b>${esc(it.title)}</b>${more(it.message, it.key)}<a href="${esc(it.link)}">${esc(it.label || "Set another time")}</a></article>`;
    if (it.type === "lobby") return `<article class="np-note lobby"><b>${esc(it.title)}</b>${more(it.message, it.key)}<a href="${esc(it.link)}">Go to the waiting room</a></article>`;
    const a = it.type === "interview" ? `<a href="/w/${it.workspace_id}/#interview">Open the practice room</a>` : it.link ? `<a href="${esc(it.link)}">Open the team page</a>` : "";
    return `<article class="np-note ${esc(it.type)}"><b>${esc(it.title)}</b>${more(it.message, it.key)}${a}</article>`;
  }
  function groupsHTML(d) {
    const cats = d.cats || [], known = new Set(cats.map(c => c.key)), out = [];
    cats.forEach(c => {
      const its = d.items.filter(i => (i.cat || "tasks") === c.key); if (!its.length) return;
      const shut = !UNFOLDED.has(c.key), act = its.filter(i => i.needs || i.type === "invite" || i.task).length;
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
  /* Clear all: hides what does not need an answer. Tasks stay in the plan; invitations and team votes stay until answered */
  document.addEventListener("click", async e => {
    const b = e.target.closest("#np-clear"); if (!b) return; b.disabled = true;
    try { const d = await post("/notifications/clear/", {}); render(d); toast(d.items.length ? "Cleared. What still needs your answer stays." : "All cleared."); }
    catch (err) { toast(err.message, true); }
    b.disabled = false;
  });
  /* team schedule buttons inside the bell */
  async function slotCall(btn, path, fields, ok) {
    btn.disabled = true; const fd = new FormData(); Object.entries(fields || {}).forEach(([k, v]) => fd.append(k, v));
    try { const d = await post(`/w/${btn.dataset.ws}/team/${path}/${btn.dataset.slot}/`, fd, true); toast(d.message || ok || "Done."); await refresh(); return d; }
    catch (err) { toast(err.message, true); btn.disabled = false; }
  }
  document.addEventListener("click", e => {
    const v = e.target.closest("[data-vote]"); if (v) { slotCall(v, "vote", { vote: v.dataset.vote }); return; }
    const t = e.target.closest("[data-times]"); if (t) { const i = t.closest(".np-times").querySelector("[data-when]"); if (!i.value) { toast("Pick a date and a time first.", true); return; } slotCall(t, "times", { when: i.value }); return; }
    const p = e.target.closest("[data-proceed]"); if (p) { if (confirm("Go ahead at this time without the people who are busy?")) slotCall(p, "proceed"); return; }
    const k = e.target.closest("[data-pick]"); if (k) slotCall(k, "pick");
  });

  document.addEventListener("click", async e => {   // accept or decline an invitation straight from the bell
    const b = e.target.closest("[data-ans]"), card = b && b.closest("[data-invite]"); if (!card) return; b.disabled = true;
    try {
      const r = await fetch(`/team/invite/${card.dataset.invite}/${b.dataset.ans}/`, { method: "POST", headers: { "X-CSRFToken": (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "" }, credentials: "same-origin" }); const d = await r.json(); if (!r.ok) throw new Error(d.error || "Could not answer the invitation.");
      card.innerHTML = `<b>${b.dataset.ans === "accept" ? "You joined the team" : "Invitation declined"}</b>${d.url && b.dataset.ans === "accept" ? `<p><a href="${d.url}">Open the team page and fill in your part</a></p>` : ""}`; refresh();
    } catch (err) { b.disabled = false; alert(err.message); }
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
    syncAlarms(d.alarms || []); tick();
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

  /* ----- countdown dials and the alarm ----- */
  const pad = n => String(n).padStart(2, "0");
  function parts(ms) { const s = Math.max(0, Math.floor(ms / 1000)); return { d: Math.floor(s / 86400), h: Math.floor(s % 86400 / 3600), m: Math.floor(s % 3600 / 60), s: s % 60 }; }
  function dial(el) {
    el.innerHTML = `<svg class="cd-ring" viewBox="0 0 64 64" aria-hidden="true"><circle class="cd-bg" cx="32" cy="32" r="28"/><circle class="cd-fg" cx="32" cy="32" r="28" pathLength="100"/></svg><div class="cd-t"><b data-m></b><small data-s></small></div>`;
  }
  function tick() {
    const now = Date.now();
    $$("[data-cd]").forEach(el => {
      if (!el.firstChild) dial(el);
      const to = Date.parse(el.dataset.to), from = Date.parse(el.dataset.from) || (to - 864e5), left = to - now, p = parts(left), m = $("[data-m]", el), sub = $("[data-s]", el), fg = $(".cd-fg", el);
      if (left <= 0) { m.textContent = "Now"; sub.textContent = "time to start"; el.classList.add("now"); if (fg) fg.style.strokeDashoffset = 0; return; }
      el.classList.remove("now");
      m.textContent = p.d ? `${p.d}d ${pad(p.h)}h ${pad(p.m)}m` : `${pad(p.h)}:${pad(p.m)}:${pad(p.s)}`; sub.textContent = p.d ? "until the practice interview" : "left";
      if (fg) fg.style.strokeDashoffset = String(100 - Math.max(2, Math.min(100, 100 * (now - from) / Math.max(1, to - from))));
    });
    $$("[data-cd-mini]").forEach(el => { const left = Date.parse(el.dataset.to) - now, p = parts(left); el.textContent = left <= 0 ? "It is time" : p.d ? `Starts in ${p.d}d ${p.h}h` : p.h ? `Starts in ${p.h}h ${pad(p.m)}m` : `Starts in ${pad(p.m)}:${pad(p.s)}`; });
    Object.values(ALARMS).forEach(a => { if (!a.fired && now >= a.at) { a.fired = true; ring(a); } });
  }
  const ALARMS = {};
  const heard = () => { try { return JSON.parse(localStorage.getItem("rw-rung") || "[]"); } catch (e) { return []; } };
  const markHeard = id => { try { const h = heard(); if (!h.includes(id)) { h.push(id); localStorage.setItem("rw-rung", JSON.stringify(h.slice(-30))); } } catch (e) { } };
  /* The AI call. The practice interview rings you at 30, 10, 5 and 1 minutes before and at the start, as an incoming call from one of your interviewers.
     When you answer, the voice in your browser (free, nothing is sent anywhere) tells you what to do. It works while ReadyWise is open in a tab. */
  const STAGES = [30, 10, 5, 1, 0];
  const stageKey = (a, m) => m === 0 ? a.slot : `${a.slot}:${m}`;
  function syncAlarms(list) {
    const ids = new Set(list.map(a => a.slot)), now = Date.now();
    Object.keys(ALARMS).forEach(k => { if (!ALARMS[k].fired && !ids.has(ALARMS[k].slot)) delete ALARMS[k]; });   // a cancelled time no longer rings
    list.forEach(a => STAGES.forEach(m => {
      const key = stageKey(a, m), at = now + a.ms - m * 60000;
      if (ALARMS[key] || heard().includes(key)) return;
      if (m > 0 && at < now - 90000) return;   // an early call that is already well past is not worth ringing for
      ALARMS[key] = Object.assign({}, a, { at, fired: false, stage: m, key });
    }));
  }
  let AC = null, snd = null, flash = null;
  function unlock() { try { AC = AC || new (window.AudioContext || window.webkitAudioContext)(); if (AC.state === "suspended") AC.resume(); } catch (e) { } }
  ["pointerdown", "keydown", "touchstart"].forEach(ev => addEventListener(ev, unlock, { passive: true }));
  function beep(at, f, dur) { const o = AC.createOscillator(), g = AC.createGain(); o.type = "triangle"; o.frequency.value = f; g.gain.setValueAtTime(.0001, at); g.gain.exponentialRampToValueAtTime(.32, at + .02); g.gain.exponentialRampToValueAtTime(.0001, at + dur); o.connect(g); g.connect(AC.destination); o.start(at); o.stop(at + dur + .03); }
  function burst() { unlock(); if (!AC) return; if (AC.state === "suspended") AC.resume(); const t = AC.currentTime + .03; [0, .2, .4, .6].forEach((o, i) => beep(t + o, i % 2 ? 1046 : 784, .14)); [1, 1.2, 1.4, 1.6].forEach((o, i) => beep(t + o, i % 2 ? 1046 : 784, .14)); }
  function stopSound() { clearInterval(snd); snd = null; clearInterval(flash); flash = null; if (document.body.dataset.title) { document.title = document.body.dataset.title; delete document.body.dataset.title; } }
  function startSound() { stopSound(); burst(); snd = setInterval(burst, 3200); setTimeout(stopSound, 90000); }
  const WORDS = { 30: "30 minutes", 10: "10 minutes", 5: "5 minutes", 1: "1 minute" };
  function callText(a) {
    const hi = `Hi ${a.name || "there"}, it is ${a.caller} from ReadyWise.`, what = a.title ? ` for ${a.title}` : "";
    if (a.stage === 30) return `${hi} Your interview${what} starts in 30 minutes. No stress, you have prepared for this. Drink some water, find a quiet spot, and I will call you again closer to the time.`;
    if (a.stage === 10) return `${hi} You have 10 minutes before your interview${what}. Check that your microphone and camera work, close other tabs, and take three slow breaths. You are ready.`;
    if (a.stage === 5) return `${hi} You have 5 minutes before your interview${what}. Sit comfortably and open the interview room. Answer in your own words, and it is fine to pause and think. You have got this.`;
    if (a.stage === 1) return `${hi} One minute to go. Open the interview room now. Smile, breathe, and begin whenever you are ready.`;
    return `${hi} It is time. Your interview${what} is starting now. Open the room, take a breath, and let us begin.`;
  }
  const initials = n => String(n || "RW").split(/\s+/).filter(Boolean).slice(0, 2).map(x => x[0].toUpperCase()).join("") || "RW";
  let callTimer = null;
  function endCall() { clearTimeout(callTimer); stopSound(); try { speechSynthesis.cancel(); } catch (e) { } const ov = $("#rw-alarm"); if (ov) ov.remove(); }
  function ring(a) {
    if (heard().includes(a.key != null ? a.key : a.slot)) return; markHeard(a.key != null ? a.key : a.slot);
    if (a.stage === 0 || a.stage == null) fetch(`/w/${a.workspace_id}/team/alarm/${a.slot}/`, { method: "POST", headers: { "X-CSRFToken": csrf(), "X-Requested-With": "XMLHttpRequest" }, credentials: "same-origin" }).catch(() => { });
    let ov = $("#rw-alarm"); if (ov) ov.remove();
    const when = a.stage ? `Interview in ${WORDS[a.stage]}` : "Your interview is starting";
    ov = document.createElement("div"); ov.id = "rw-alarm"; ov.className = "al call"; ov.setAttribute("role", "alertdialog"); ov.setAttribute("aria-modal", "true"); ov.setAttribute("aria-labelledby", "cl-n");
    ov.innerHTML = `<div class="al-card cl-card"><div class="cl-av" aria-hidden="true"><i class="r1"></i><i class="r2"></i><span>${esc(initials(a.caller))}</span></div><p class="cl-sub" id="cl-sub">Incoming call from ReadyWise</p><h2 id="cl-n">${esc(a.caller)}</h2><p class="cl-role">${esc(a.caller_role || when)}</p><p class="cl-line" id="cl-line">${esc(when)}</p><div class="cl-act" id="cl-act"><button type="button" class="cl-btn no" data-call-no aria-label="Decline the call">${I.x}<span>Decline</span></button><button type="button" class="cl-btn yes" data-call-yes aria-label="Answer the call">${I.phone}<span>Answer</span></button></div></div>`;
    ov._a = a; document.body.appendChild(ov); const yes = $("[data-call-yes]", ov); if (yes) yes.focus();
    startSound(); try { navigator.vibrate && navigator.vibrate([300, 150, 300, 150, 600]); } catch (e) { }
    try { if ("Notification" in window && Notification.permission === "granted" && document.hidden) new Notification("ReadyWise is calling: " + when, { body: `${a.caller}: ${a.title}, ${a.label}` }); } catch (e) { }
    document.body.dataset.title = document.title; let on = false; flash = setInterval(() => { on = !on; document.title = on ? "📞 ReadyWise is calling" : document.body.dataset.title || "ReadyWise"; }, 900);
    clearTimeout(callTimer); callTimer = setTimeout(() => { if ($("#rw-alarm") && !ov._on) { endCall(); toast(`Missed call from ${a.caller}: ${when.toLowerCase()}.`, true); } }, 28000);   // nobody answered: it stops, like a missed call
  }
  function answerCall() {
    const ov = $("#rw-alarm"); if (!ov || ov._on) return; ov._on = true; clearTimeout(callTimer); stopSound(); const a = ov._a, text = callText(a);
    $("#cl-sub").textContent = "On call"; $("#cl-line").textContent = text; ov.classList.add("live");
    const act = $("#cl-act"), room = `<a class="btn solid" href="/w/${a.workspace_id}/#interview" data-call-end>Open the practice room</a>`, close = `<button type="button" class="btn" data-call-end>Thanks, close</button>`;
    act.innerHTML = `<button type="button" class="cl-btn no" data-call-end aria-label="Hang up">${I.x}<span>Hang up</span></button>`;
    const done = () => { if ($("#rw-alarm") === ov) { $("#cl-sub").textContent = "Call ended"; act.innerHTML = `${room}${close}`; ov.classList.remove("live"); } };
    if (!("speechSynthesis" in window)) { done(); return; }   // no voice on this device: the message is on the screen
    try {
      speechSynthesis.cancel(); const u = new SpeechSynthesisUtterance(text), vs = speechSynthesis.getVoices().filter(v => /^en/i.test(v.lang)); if (vs.length) u.voice = vs.find(v => /female|samantha|zira|aria|jenny|google uk english female/i.test(v.name)) || vs[0];
      u.rate = .97; u.onend = done; u.onerror = done; speechSynthesis.speak(u);
    } catch (e) { done(); }
  }
  document.addEventListener("click", e => {
    if (e.target.closest("[data-call-yes]")) { unlock(); answerCall(); return; }
    if (e.target.closest("[data-call-no]")) { endCall(); return; }
    if (e.target.closest("[data-call-end]")) { const link = e.target.closest("a"); try { speechSynthesis.cancel(); } catch (x) { } if (!link) endCall(); else { clearTimeout(callTimer); stopSound(); } return; }
    if (e.target.closest("[data-call-test]")) { unlock(); ring({ slot: 0, key: "demo-" + Date.now(), stage: 5, workspace_id: "", name: (document.body.dataset.firstName || ""), caller: "Your ReadyWise coach", caller_role: "Example call", title: "your practice interview", label: "in 5 minutes" }); }
  });
  document.addEventListener("click", e => { if (e.target.closest("[data-al-stop]")) { endCall(); } if (e.target.closest("[data-alarm-test]")) { unlock(); burst(); toast("That is how the alarm will sound. If you heard nothing, check your volume."); } });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#rw-alarm")) endCall(); });
  setInterval(tick, 1000);
  document.addEventListener("DOMContentLoaded", tick);

  window.RW = { taskHTML, store, rerender, refresh, esc, I, tickCountdowns: tick, celebrate };
})();
