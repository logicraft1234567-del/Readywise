/* The team's group chat: shows the messages, sends new ones, and checks for others every few seconds. */
(() => {
  const box = document.getElementById("chat"); if (!box) return;
  const list = document.getElementById("chat-list"), form = document.getElementById("chat-form"), input = document.getElementById("chat-in");
  const csrf = () => (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "";
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  let last = 0, lastDay = "", sending = false;
  const near = () => list.scrollHeight - list.scrollTop - list.clientHeight < 90;
  function draw(items) {
    if (!items.length) return;
    const stick = near() || !last; const empty = list.querySelector(".tpc-empty"); if (empty) empty.remove();
    for (const m of items) {
      if (m.id <= last) continue; last = m.id;
      if (m.day !== lastDay) { lastDay = m.day; list.insertAdjacentHTML("beforeend", `<div class="tpc-day">${esc(m.day)}</div>`); }
      list.insertAdjacentHTML("beforeend", m.kind === "sys"
        ? `<div class="tpc-sys">${esc(m.text)}</div>`
        : `<div class="tpc-m${m.me ? " me" : ""}">${m.me ? "" : `<span class="who">${esc(m.name)}</span>`}<div class="bub">${esc(m.text)}</div><time>${esc(m.time)}</time></div>`);
    }
    if (stick) list.scrollTop = list.scrollHeight;
  }
  async function poll() {
    if (document.hidden) return;
    try { const r = await fetch(`${box.dataset.url}?after=${last}`, { headers: { Accept: "application/json" }, credentials: "same-origin" }); if (r.ok) draw((await r.json()).items || []); } catch (e) { }
  }
  async function send(text) {
    if (sending || !text.trim()) return; sending = true;
    try {
      const fd = new FormData(); fd.append("text", text);
      const r = await fetch(box.dataset.url, { method: "POST", body: fd, headers: { "X-CSRFToken": csrf(), "X-Requested-With": "XMLHttpRequest" }, credentials: "same-origin" });
      if (!r.ok) { const d = await r.json().catch(() => ({})); alert(d.error || "Your message was not sent."); return; }
      input.value = ""; input.style.height = ""; await poll(); list.scrollTop = list.scrollHeight;
    } finally { sending = false; }
  }
  form.addEventListener("submit", e => { e.preventDefault(); send(input.value); });
  input.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(input.value); } });
  input.addEventListener("input", () => { input.style.height = "auto"; input.style.height = Math.min(110, input.scrollHeight) + "px"; });
  box.querySelectorAll("[data-q]").forEach(b => b.addEventListener("click", () => { input.value = (input.value ? input.value + " " : "") + b.dataset.q; input.focus(); }));
  let init = []; try { init = JSON.parse(document.getElementById("chat-init").textContent) || []; } catch (e) { }
  if (init.length) draw(init); else list.innerHTML = `<p class="tpc-empty">No messages yet. Say hello and agree on a time that works for everyone.</p>`;
  setInterval(poll, 3000); document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
  if (window.lucide) lucide.createIcons({ attrs: { "stroke-width": 1.75 } });
})();
