"use strict";
const root = document.getElementById("root");
let main = null;            // the element the current page renders into
let token = null, user = null, pollTimer = null, rec = null;

/* ---------- helpers ---------- */
function h(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === "class") e.className = v;
    else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
  }
  for (const c of kids.flat()) if (c != null && c !== false) e.append(c.nodeType ? c : document.createTextNode(String(c)));
  return e;
}
function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
function fmt(sec) { sec = Math.round(sec || 0); return Math.floor(sec / 60) + ":" + String(sec % 60).padStart(2, "0"); }
function mb(b) { return b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(b / 1024)) + " KB"; }
function when(iso) { return new Date(iso).toLocaleString(); }
function page(...nodes) { clearInterval(pollTimer); clear(main); main.append(...nodes); window.scrollTo(0, 0); }
function hero(title, sub) { return h("div", { class: "hero" }, h("h1", {}, title), h("p", {}, sub)); }
function badge(status) { return h("span", { class: "badge s-" + status }, status); }

async function api(path, opts = {}) {
  const headers = Object.assign({}, opts.headers || {});
  if (token) headers.Authorization = "Bearer " + token;
  if (opts.json) { headers["Content-Type"] = "application/json"; opts.body = JSON.stringify(opts.json); }
  const r = await fetch("/api" + path, { method: opts.method || "GET", headers, body: opts.body });
  if (opts.blob && r.ok) return r.blob();
  let data = null; try { data = await r.json(); } catch (_) {}
  if (r.status === 401 && token) { logout(); throw new Error("Please log in again"); }
  if (!r.ok) throw new Error((data && data.detail) || ("Error " + r.status));
  return data;
}
async function act(fn) { try { await fn(); } catch (e) { toast(e.message, "err"); } }

let noteTimer = null;
function logout() {
  token = null; user = null; sessionStorage.removeItem("boses_token");
  clearInterval(pollTimer); clearInterval(noteTimer); document.title = "BOSES"; document.onclick = null; PREFS = { done: true, fail: true, compact: false }; document.body.classList.remove("compact"); showLogin();
}

/* ---------- login ---------- */
function showLogin() {
  clear(root);
  const msg = h("div", { class: "err" });
  const email = h("input", { type: "email", placeholder: "Email", autocomplete: "username" });
  const pw = h("input", { type: "password", placeholder: "Password", autocomplete: "current-password" });
  const go = async () => {
    msg.textContent = "";
    try {
      const d = await api("/login", { method: "POST", json: { email: email.value, password: pw.value } });
      token = d.token; user = d.user; sessionStorage.setItem("boses_token", token); start();
    } catch (e) {
      if (/Verify your email/.test(e.message)) return showVerify(email.value.trim().toLowerCase(), true);
      msg.textContent = e.message;
    }
  };
  pw.addEventListener("keydown", ev => { if (ev.key === "Enter") go(); });
  root.append(h("div", { style: "max-width:400px;margin:70px auto;padding:0 16px" },
    h("div", { class: "row", style: "justify-content:space-between;margin:0 0 22px 8px" }, h("div", { style: "font:30px var(--disp);background:var(--sky);border:3px solid var(--ink);box-shadow:4px 4px 0 var(--ink);display:inline-block;padding:4px 18px;transform:rotate(-3deg)" }, "BOSES"), langSwitch()),
    h("div", { class: "card" }, h("h2", {}, "Log in"), email, pw, h("button", { class: "primary", onclick: go }, "Log in"), msg,
      h("p", { class: "mut", style: "margin:12px 0 0" }, h("a", { href: "#", onclick: ev => { ev.preventDefault(); showForgot(email.value.trim()); } }, "Forgot password?")),
      h("p", { class: "mut", style: "margin:8px 0 0" }, "New here? ", h("a", { href: "#", onclick: ev => { ev.preventDefault(); showSignup(); } }, "Create an account"))),
    h("p", { class: "mut", style: "margin-top:18px" }, "Classroom speech transcription for Bisaya, Tagalog and English lessons.")));
}

/* ---------- sign up ---------- */
async function showSignup() {
  clear(root);
  let opt = { student: true, teacher: true, teacher_needs_approval: true, password_min: 8 };
  try { opt = await api("/signup-options"); } catch (_) {}
  const roles = [["student", "Student"], ["teacher", "Teacher"]].filter(([k]) => opt[k]);
  const msg = h("div", { class: "err" }), ok = h("div", { class: "ok" });
  const role = h("select", {}, roles.map(([k, l]) => h("option", { value: k }, l)));
  const name = h("input", { type: "text", placeholder: "Full name" });
  const email = h("input", { type: "email", placeholder: "Email", autocomplete: "username" });
  const pw = h("input", { type: "password", placeholder: "Password (" + opt.password_min + "+ characters)", autocomplete: "new-password" });
  const pw2 = h("input", { type: "password", placeholder: "Type the password again", autocomplete: "new-password" });
  const agree = h("input", { type: "checkbox", style: "width:auto;margin-right:8px" });
  const note = h("p", { class: "mut" }, "");
  const upd = () => { note.textContent = role.value === "teacher" && opt.teacher_needs_approval ? "Teacher accounts must be approved by an administrator before you can log in." : role.value === "student" ? "After signing up, use the code from your teacher to join a class." : ""; };
  role.onchange = upd; upd();
  const go = async () => {
    msg.textContent = ""; ok.textContent = "";
    if (pw.value !== pw2.value) { msg.textContent = "The two passwords do not match."; return; }
    try {
      const d = await api("/register", { method: "POST", json: { name: name.value, email: email.value, password: pw.value, role: role.value, agree: agree.checked } });
      if (d.verify) return showVerify(d.email, false);
      if (d.pending) { ok.textContent = d.message; return; }
      token = d.token; user = d.user; sessionStorage.setItem("boses_token", token); start();
    } catch (e) { msg.textContent = e.message; }
  };
  root.append(h("div", { style: "max-width:430px;margin:50px auto;padding:0 16px" },
    h("div", { class: "row", style: "justify-content:space-between;margin:0 0 22px 8px" }, h("div", { style: "font:30px var(--disp);background:var(--sky);border:3px solid var(--ink);box-shadow:4px 4px 0 var(--ink);display:inline-block;padding:4px 18px;transform:rotate(-3deg)" }, "BOSES"), langSwitch()),
    h("div", { class: "card" }, h("h2", {}, "Create an account"),
      h("label", { class: "mut" }, "I am a"), role, name, email, pw, pw2, note,
      h("label", { style: "display:flex;align-items:flex-start;font-size:14px;margin:6px 0 12px" }, agree,
        h("span", {}, "I agree that my name, email and class recordings and transcripts are processed by BOSES for classroom use under the Data Privacy Act of 2012 (RA 10173).")),
      h("button", { class: "primary", onclick: go }, "Create account"), msg, ok,
      h("p", { class: "mut", style: "margin:14px 0 0" }, "Already have an account? ", h("a", { href: "#", onclick: ev => { ev.preventDefault(); showLogin(); } }, "Log in")))));
}
/* ======================= APP SHELL (header + sidebar, all roles) ======================= */
let cfg = { student_transcript: true, password_min: 8 };
let current = "dash", navList = [];
let PREFS = { done: true, fail: true, compact: false };  // this account's settings, kept on the server
function prefs() { return PREFS; }
function setPref(k, v) {
  PREFS[k] = v; document.body.classList.toggle("compact", !!PREFS.compact);
  api("/me/prefs", { method: "PUT", json: { [k]: v } }).catch(() => {});
}
async function loadPrefs() {
  PREFS = { done: true, fail: true, compact: false };
  try { Object.assign(PREFS, await api("/me/prefs")); } catch (_) {}
  if (PREFS.lang && PREFS.lang !== lang()) setLang(PREFS.lang);
  document.body.classList.toggle("compact", !!PREFS.compact);
}
function greet() { const hr = new Date().getHours(); return hr < 12 ? "Good morning" : hr < 18 ? "Good afternoon" : "Good evening"; }
function ago(iso) { const m = Math.max(0, Math.round((Date.now() - new Date(iso)) / 60000)); return m < 1 ? "just now" : m < 60 ? m + " min ago" : m < 1440 ? Math.round(m / 60) + " h ago" : Math.round(m / 1440) + " d ago"; }
function initials(n) { return n.split(/\s+/).filter(Boolean).slice(0, 2).map(x => x[0].toUpperCase()).join("") || "?"; }
function stat(value, label, sub, color) { return h("div", { class: "stat" }, h("b", { style: color ? "color:" + color : "" }, value), h("span", { class: "lbl" }, label), sub ? h("span", { class: "sub" }, sub) : null); }
function th2(...cols) { return h("tr", {}, cols.map(c => h("th", {}, c))); }
function empty(msg) { return h("div", { class: "mut", style: "padding:6px 0" }, msg); }

function navFor(role) {
  const tail = [["settings", "Settings", "⚙", settingsPage], ["privacy", "Data & Privacy", "🔒", privacyPage]];
  if (role === "teacher") return [["dash", "Dashboard", "⊞", teacherDash], ["sessions", "Sessions", "◉", teacherSessions],
    ["transcripts", "Transcripts", "≡", () => sessionList("transcript")], ["summaries", "Summaries", "◈", () => sessionList("summary")],
    ["flashcards", "Flashcards", "⬡", flashcardsTeacher], ["logs", "Student Logs", "▦", studentLogs], ...tail];
  if (role === "student") return [["dash", "Dashboard", "⊞", studentDash], ["sessions", "My Sessions", "▦", studentSessions],
    ...(cfg.student_transcript ? [["transcripts", "Transcripts", "≡", () => sessionList("transcript")]] : []),
    ["summaries", "Summaries", "◈", () => sessionList("summary")], ["flashcards", "Flashcards", "⬡", flashcardsStudent], ...tail];
  return [["dash", "Admin Dashboard", "⊞", adminDash], ["lang", "Language Analytics", "◍", languagePage], ["audio", "Raw Audio", "▶", adminAudio], ["users", "User Management", "▦", adminUsers], ["audit", "Activity Log", "☰", auditPage], ...tail];
}

function go(key, hl) {
  const item = navList.find(n => n[0] === key); if (!item) return;
  current = hl || key;
  document.querySelectorAll(".side button").forEach(b => b.classList.toggle("on", b.dataset.k === current));
  item[3]();
}

function buildShell() {
  clear(root);
  document.body.classList.toggle("compact", !!prefs().compact);
  navList = navFor(user.role);
  const side = h("aside", { class: "side" }, navList.map(n => h("button", { "data-k": n[0], onclick: () => go(n[0]) }, h("span", { class: "ic" }, n[2]), h("span", {}, n[1]))),
    h("div", { class: "ver" }, "BOSES v1", h("br"), "Davao de Oro, PH"));
  main = h("main", { class: "content" });
  root.append(h("div", { class: "app" }, headerBar(), h("div", { class: "shellbody" }, side, main)));
}

function headerBar() {
  const label = { teacher: "Teacher", student: "Student", admin: "Administrator" }[user.role];
  const dot = h("span", { class: "dot hidden" });
  const bell = h("button", { class: "bell", title: "Notifications" }, "🔔", dot);
  const nbox = h("div", { class: "pop hidden", style: "width:300px" });
  const avatar = h("button", { class: "avatar" }, initials(user.name));
  const abox = h("div", { class: "pop hidden", style: "min-width:190px" },
    h("div", { class: "pophead" }, h("b", { id: "hdrname" }, user.name), h("div", { class: "mut" }, label)),
    h("button", { class: "popitem", onclick: () => { abox.classList.add("hidden"); go("settings"); } }, "Settings"),
    h("button", { class: "popitem red", onclick: logout }, "Log out"));
  let items = [], unread = 0, known = null;
  const KIND_PREF = { ready: "done", lesson: "done", failed: "fail" };
  const ICON = { ready: "✔", lesson: "📖", deck: "⬡", failed: "⚠", joined: "＋", pending: "⏳" };
  async function loadNotes(quiet) {
    try {
      const d = await api("/notifications");
      items = d.items.filter(n => !(KIND_PREF[n.kind] && prefs()[KIND_PREF[n.kind]] === false));
      unread = items.filter(n => !n.read).length;
      const fresh = items.filter(n => !n.read && known && !known.has(n.id));
      known = new Set(items.map(n => n.id));
      fresh.slice(0, 2).forEach(n => toast(n.text, n.kind === "failed" ? "err" : "ok"));
      dot.textContent = unread > 9 ? "9+" : String(unread || "");
      dot.classList.toggle("hidden", !unread);
      document.title = unread ? "(" + unread + ") BOSES" : "BOSES";
    } catch (_) {}
  }
  function openNote(n) {
    nbox.classList.add("hidden");
    if (!n.read) api("/notifications/read", { method: "POST", json: { ids: [n.id] } }).then(() => loadNotes());
    if (!n.link) return;
    const [k, v] = n.link.split(":");
    if (k === "session") { try { openSession(+v, user.role === "student" ? "summary" : "transcript"); } catch (_) {} } else if (k === "nav") go(v);
  }
  function drawNotes() {
    clear(nbox);
    nbox.append(h("div", { class: "pophead navy row", style: "justify-content:space-between" }, h("span", {}, "Notifications"),
      unread ? h("button", { class: "small", style: "margin:0", onclick: async () => { await api("/notifications/read", { method: "POST", json: {} }); await loadNotes(); drawNotes(); } }, "Mark all read") : null));
    if (!items.length) nbox.append(h("div", { class: "popitem plain" }, "Nothing new."));
    for (const n of items.slice(0, 8)) nbox.append(h("div", { class: "popitem plain link", style: n.read ? "opacity:.6" : "font-weight:700", onclick: () => openNote(n) },
      h("div", {}, (ICON[n.kind] || "•") + " " + n.text), h("div", { class: "when" }, ago(n.at))));
  }
  bell.onclick = async ev => {
    ev.stopPropagation(); abox.classList.add("hidden");
    if (nbox.classList.contains("hidden")) { await loadNotes(); drawNotes(); nbox.classList.remove("hidden"); }
    else nbox.classList.add("hidden");
  };
  avatar.onclick = ev => { ev.stopPropagation(); nbox.classList.add("hidden"); abox.classList.toggle("hidden"); };
  nbox.onclick = abox.onclick = ev => ev.stopPropagation();
  document.onclick = () => { nbox.classList.add("hidden"); abox.classList.add("hidden"); };
  loadNotes(); clearInterval(noteTimer); noteTimer = setInterval(() => { if (document.visibilityState === "visible") loadNotes(); }, 15000);
  return h("header", { class: "top" }, h("b", {}, "BOSES"), h("span", { class: "grow" }),
    h("div", { class: "rel" }, bell, nbox), h("span", { class: "role-pill " + user.role }, label),
    h("span", { class: "hname", id: "hdrname2" }, user.name), h("div", { class: "rel" }, avatar, abox));
}

async function start() {
  if (!user) { try { user = await api("/me"); } catch (_) { return showLogin(); } }
  try { cfg = Object.assign(cfg, await api("/config")); } catch (_) {}
  await loadPrefs();
  buildShell(); go("dash");
}

/* ---------- lists of sessions (Transcripts / Summaries / Flashcards pages) ---------- */
const LIST_INFO = {
  transcript: ["Transcripts", "Full text of each class, with Teacher and Student labels"],
  summary: ["Summaries", "Key sentences, keywords and overview of each class"],
  flashcards: ["Flashcards", "Study cards made from each class"]
};
async function sessionList(kind) {
  const [title, sub] = LIST_INFO[kind];
  page(hero(title, sub), h("div", { class: "card" }, "Loading..."));
  try {
    const ss = (await api("/sessions")).filter(s => user.role === "student" || s.status === "completed" || s.status === "processing" || s.status === "recorded" || s.status === "failed");
    const box = h("div", { class: "card" });
    if (!ss.length) box.append(empty(user.role === "student" ? "No lessons are available yet. Join a class on your Dashboard." : "No sessions yet. Record a class on the Sessions page."));
    else {
      const t = h("table", {}, th2("Lesson", "Class", "Date", "Length", user.role === "student" ? "" : "Status", ""));
      for (const s of ss) {
        const label = kind === "flashcards" ? "Open flashcards" + (s.flashcard_count ? " (" + s.flashcard_count + ")" : "") : kind === "summary" ? "Open summary" : "Open transcript";
        t.append(h("tr", {}, h("td", {}, h("b", {}, s.title)), h("td", { class: "mut" }, s.class_name), h("td", { class: "mut" }, when(s.created_at)),
          h("td", {}, s.duration_sec ? fmt(s.duration_sec) : "-"), h("td", {}, user.role === "student" ? "" : badge(s.status)),
          h("td", {}, h("button", { class: "small blue", onclick: () => openSession(s.id, kind) }, label))));
      }
      box.append(t);
    }
    page(hero(title, sub), box);
  } catch (e) { page(hero(title, sub), h("div", { class: "err" }, e.message)); }
}

/* ======================= TEACHER ======================= */
async function teacherDash() {
  page(hero(greet() + ", " + user.name.split(" ")[0], "Loading your classes..."));
  try {
    const [cs, ss] = await Promise.all([api("/classes"), api("/sessions")]);
    const week = ss.filter(s => Date.now() - new Date(s.created_at) < 7 * 864e5).length;
    const durs = ss.filter(s => s.duration_sec).map(s => s.duration_sec), avgSec = durs.length ? durs.reduce((a, b) => a + b, 0) / durs.length : 0, avg = avgSec >= 60 ? Math.round(avgSec / 60) + " min" : Math.round(avgSec) + " s";
    const waiting = ss.filter(s => s.status === "recorded" || s.status === "failed").length;
    const head = h("div", { class: "hero row", style: "justify-content:space-between" }, h("div", {}, h("h1", {}, greet() + ", " + user.name.split(" ")[0]),
      h("p", {}, cs.length ? cs.map(c => c.name).join(" · ") : "Create your first class to begin")),
      h("button", { class: "coral", onclick: () => go("sessions") }, "● Start New Recording Session"));
    const codes = cs.map(c => h("div", { class: "card" }, h("h2", {}, "Class Code"), h("div", { class: "mut", style: "text-transform:uppercase;font-family:var(--mono);font-size:11px" }, c.name + (c.subject ? " — " + c.subject : "")),
      h("div", { class: "row", style: "margin:12px 0" }, h("span", { class: "code big" + (c.is_open ? "" : " off") }, c.code),
        h("button", { onclick: ev => { navigator.clipboard && navigator.clipboard.writeText(c.code); ev.target.textContent = "Copied ✓"; } }, "Copy code")),
      h("div", { class: "mut" }, c.is_open ? "Share this code with students to let them join your class. " : "Joining is closed for this class. ", c.student_count + " student(s) joined.")));
    const recent = h("div", {}, h("h2", {}, "Recent Sessions"));
    if (!ss.length) recent.append(h("div", { class: "card" }, empty("No recordings yet.")));
    ss.slice(0, 5).forEach(s => recent.append(h("div", { class: "card row sesrow" }, h("span", { class: "mut" }, "#" + String(s.id).padStart(3, "0")),
      h("div", { class: "grow" }, h("b", {}, s.title), h("div", { class: "mut" }, s.class_name + " · " + when(s.created_at) + (s.duration_sec ? " · " + fmt(s.duration_sec) : ""))),
      badge(s.status), h("button", { class: "small blue", onclick: () => openSession(s.id, user.role === "student" ? "summary" : "transcript") }, "View →"))));
    page(head, h("div", { class: "stats" }, stat(week, "Sessions This Week", "last 7 days"), stat(avg, "Avg. Session Length", "across all sessions"), stat(waiting, "Waiting To Process", "need your attention")),
      ...codes, recent);
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

async function teacherSessions() {
  const name = h("input", { type: "text", placeholder: "Class name, e.g. Creative Writing - 12 HUMSS A" });
  const subj = h("input", { type: "text", placeholder: "Subject, e.g. Creative Writing" });
  const recBox = h("div", {}), list = h("div", { class: "grid" }, "Loading..."), tbl = h("div", { class: "card" }, "Loading...");
  const create = () => act(async () => { await api("/classes", { method: "POST", json: { name: name.value, subject: subj.value } }); teacherSessions(); });
  page(hero("Sessions", "Record a class, then open it to process and review"), recBox,
    h("div", { class: "card" }, h("h2", {}, "Create a class"), h("div", { class: "row" }, h("div", { class: "grow" }, name), h("div", { class: "grow" }, subj)),
      h("button", { class: "primary", onclick: create }, "Create class and get join code")),
    h("div", {}, h("h2", {}, "Your classes"), list), h("div", {}, h("h2", {}, "All sessions"), tbl));
  try {
    const [cs, ss] = await Promise.all([api("/classes"), api("/sessions")]);
    clear(list); if (!cs.length) list.append(h("div", { class: "mut" }, "No classes yet. Create your first class above."));
    for (const c of cs) list.append(h("div", { class: "card class-card", onclick: () => teacherClass(c.id) }, h("h3", {}, c.name), h("div", { class: "mut" }, c.subject || "No subject"),
      h("div", { class: "row", style: "margin-top:8px" }, h("span", { class: "code" + (c.is_open ? "" : " off"), style: "font-size:16px;letter-spacing:3px" }, c.code), h("span", { class: "mut" }, c.student_count + " students, " + c.session_count + " sessions"))));
    if (cs.length) {
      const sel = h("select", { style: "width:auto;margin:0" }, cs.map(c => h("option", { value: c.id }, c.name)));
      const holder = h("div", {});
      const draw = () => { clear(holder); holder.append(recorderCard(+sel.value, id => showSession(id, () => go("sessions")))); };
      sel.onchange = draw; recBox.append(h("div", { class: "row" }, h("b", {}, "Record for class:"), sel), holder); draw();
    } else recBox.append(h("div", { class: "card" }, h("h2", {}, "Record a class"), empty("Create a class first, then you can record here.")));
    clear(tbl);
    if (!ss.length) tbl.append(empty("No recordings yet."));
    else { const t = h("table", {}, th2("Title", "Class", "Date", "Length", "Status"));
      for (const s of ss) t.append(h("tr", { class: "click", onclick: () => showSession(s.id, () => go("sessions")) }, h("td", {}, s.title), h("td", { class: "mut" }, s.class_name), h("td", { class: "mut" }, when(s.created_at)), h("td", {}, s.duration_sec ? fmt(s.duration_sec) : "-"), h("td", {}, badge(s.status))));
      tbl.append(t); }
  } catch (e) { clear(list); list.append(h("div", { class: "err" }, e.message)); }
}

async function teacherClass(cid) {
  let c;
  try { c = await api("/classes/" + cid); } catch (e) { toast(e.message, "err"); return go("sessions"); }
  current = "sessions"; document.querySelectorAll(".side button").forEach(b => b.classList.toggle("on", b.dataset.k === "sessions"));
  const back = () => teacherClass(cid);
  const codeBox = h("span", { class: "code" + (c.is_open ? "" : " off") }, c.code);
  const info = h("div", { class: "card" },
    h("div", { class: "row" }, h("button", { onclick: () => go("sessions") }, "< All classes")),
    h("h2", { style: "margin-top:12px" }, c.name), h("div", { class: "mut" }, c.subject || ""),
    h("p", { class: "mut", style: "margin:12px 0 6px" }, "Students enter this code to join your class:"),
    h("div", { class: "row" }, codeBox,
      h("button", { class: "small", onclick: () => navigator.clipboard && navigator.clipboard.writeText(c.code) }, "Copy"),
      h("button", { class: "small", onclick: () => act(async () => { await api("/classes/" + cid, { method: "PATCH", json: { is_open: !c.is_open } }); back(); }) }, c.is_open ? "Close joining" : "Open joining"),
      h("button", { class: "small", onclick: async () => { if (await ask("Make a new code? The old code will stop working.")) act(async () => { await api("/classes/" + cid, { method: "PATCH", json: { regenerate_code: true } }); back(); }); } }, "New code")));
  const sess = h("div", { class: "card" }, h("h2", {}, "Sessions"));
  if (!c.sessions.length) sess.append(h("div", { class: "mut" }, "No recordings yet."));
  else { const t = h("table", {}, th2("Title", "Date", "Length", "Status"));
    for (const s of c.sessions) t.append(h("tr", { class: "click", onclick: () => showSession(s.id, back) }, h("td", {}, s.title), h("td", { class: "mut" }, when(s.created_at)), h("td", {}, s.duration_sec ? fmt(s.duration_sec) : "-"), h("td", {}, badge(s.status))));
    sess.append(t); }
  const stu = h("div", { class: "card" }, h("h2", {}, "Students (" + c.students.length + ")"));
  if (!c.students.length) stu.append(h("div", { class: "mut" }, "Nobody has joined yet. Share the code above."));
  for (const s of c.students) stu.append(h("div", { class: "row", style: "padding:4px 0" }, h("span", { class: "grow" }, s.name, " ", h("span", { class: "mut" }, s.email)),
    h("button", { class: "small danger", onclick: async () => { if (await ask("Remove " + s.name + " from this class?")) act(async () => { await api("/classes/" + cid + "/students/" + s.id, { method: "DELETE" }); back(); }); } }, "Remove")));
  page(info, recorderCard(cid, id => showSession(id, back)), sess, stu);
}

async function studentLogs() {
  page(hero("Student Logs", "Who joined your classes and when"), h("div", { class: "card" }, "Loading..."));
  try {
    const cs = await api("/classes"), rows = [];
    for (const c of cs) { const d = await api("/classes/" + c.id); for (const s of d.students) rows.push({ c, s }); }
    const box = h("div", { class: "card" });
    if (!cs.length) box.append(empty("No classes yet."));
    else if (!rows.length) box.append(empty("Nobody has joined yet. Share your class code from the Dashboard."));
    else { const t = h("table", {}, th2("Student", "Email", "Class", "Joined", ""));
      for (const { c, s } of rows) t.append(h("tr", {}, h("td", {}, h("b", {}, s.name)), h("td", { class: "mut" }, s.email), h("td", {}, c.name), h("td", { class: "mut" }, when(s.joined_at)),
        h("td", {}, h("button", { class: "small danger", onclick: async () => { if (await ask("Remove " + s.name + " from " + c.name + "?")) act(async () => { await api("/classes/" + c.id + "/students/" + s.id, { method: "DELETE" }); studentLogs(); }); } }, "Remove"))));
      box.append(t); }
    page(hero("Student Logs", rows.length + " student(s) across " + cs.length + " class(es)"), box);
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

/* ======================= STUDENT ======================= */
async function studentDash() {
  const code = h("input", { type: "text", placeholder: "Class code, e.g. 7K3M9P", maxlength: "12", style: "text-transform:uppercase;letter-spacing:3px;font-weight:600" });
  const msg = h("div", { class: "mut" });
  const join = async () => { msg.className = "mut"; msg.textContent = "";
    try { const c = await api("/classes/join", { method: "POST", json: { code: code.value } }); msg.className = "ok"; msg.textContent = "Joined " + c.name; studentDash(); }
    catch (e) { msg.className = "err"; msg.textContent = e.message; } };
  code.addEventListener("keydown", ev => { if (ev.key === "Enter") join(); });
  page(hero(greet() + ", " + user.name.split(" ")[0], "Loading..."));
  try {
    const [cs, ss] = await Promise.all([api("/classes"), api("/sessions")]);
    const week = ss.filter(s => Date.now() - new Date(s.created_at) < 7 * 864e5).length;
    const head = h("div", { class: "hero row", style: "justify-content:space-between" }, h("div", {}, h("h1", {}, greet() + ", " + user.name.split(" ")[0]),
      h("p", {}, cs.length ? cs.map(c => c.name + " · " + c.teacher_name).join(" | ") : "Join a class with the code from your teacher")),
      h("button", { class: "blue", onclick: () => go("sessions") }, "All Sessions →"));
    const recent = h("div", {}, h("h2", {}, "Recent Sessions"));
    if (!ss.length) recent.append(h("div", { class: "card" }, empty("No lessons yet. They appear here once your teacher shares them.")));
    ss.slice(0, 5).forEach((s, i) => recent.append(h("div", { class: "card" }, h("div", { class: "row" }, h("b", {}, s.title), i === 0 && Date.now() - new Date(s.created_at) < 7 * 864e5 ? h("span", { class: "badge s-completed" }, "NEW") : null),
      h("div", { class: "mut", style: "margin:2px 0 8px" }, s.class_name + " · " + when(s.created_at)),
      h("div", { class: "row" }, cfg.student_transcript ? h("button", { class: "small blue", onclick: () => openSession(s.id, "transcript") }, "Transcript →") : null,
        h("button", { class: "small blue", onclick: () => openSession(s.id, "summary") }, "Summary →"),
        h("button", { class: "small blue", disabled: !s.flashcard_count, onclick: () => openSession(s.id, "flashcards") }, "Flashcards →")))));
    page(head, h("div", { class: "stats" }, stat(ss.length, "Sessions Available", "this semester"), stat(cs.length, "Classes Joined", ""), stat(week, "New This Week", "last 7 days", "var(--coral)")),
      h("div", { class: "card" }, h("h2", {}, "Join a class"), h("div", { class: "row" }, h("div", { class: "grow" }, code), h("button", { class: "primary", onclick: join, style: "margin-bottom:10px" }, "Join")), msg), recent);
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

async function studentSessions() {
  page(hero("My Sessions", "Your classes and the lessons your teachers shared"), h("div", { class: "card" }, "Loading..."));
  try {
    const cs = await api("/classes"), ss = await api("/sessions");
    const out = [hero("My Sessions", "Your classes and the lessons your teachers shared")];
    if (!cs.length) out.push(h("div", { class: "card" }, empty("You have not joined a class yet. Enter a code on your Dashboard.")));
    for (const c of cs) {
      const mine = ss.filter(s => s.classroom_id === c.id);
      const box = h("div", { class: "card" }, h("div", { class: "row" }, h("h2", { style: "margin:0" }, c.name), h("span", { class: "grow" }),
        h("button", { class: "small danger", onclick: async () => { if (await ask("Leave " + c.name + "?")) act(async () => { await api("/classes/" + c.id + "/leave", { method: "POST" }); studentSessions(); }); } }, "Leave class")),
        h("div", { class: "mut", style: "margin-bottom:8px" }, (c.subject || "") + " Teacher: " + c.teacher_name));
      if (!mine.length) box.append(empty("No lessons are available yet."));
      else { const t = h("table", {}, th2("Lesson", "Date", "Length"));
        for (const s of mine) t.append(h("tr", { class: "click", onclick: () => openSession(s.id, "summary") }, h("td", {}, s.title), h("td", { class: "mut" }, when(s.created_at)), h("td", {}, fmt(s.duration_sec))));
        box.append(t); }
      out.push(box);
    }
    page(...out);
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

/* ======================= SETTINGS (all roles) ======================= */
function section(title, ...body) { return h("div", { class: "sect" }, h("div", { class: "secthead" }, title), ...body); }
function toggle(label, key) {
  const b = h("button", { class: "tog" + (prefs()[key] ? " on" : ""), onclick: () => { setPref(key, !prefs()[key]); b.classList.toggle("on", prefs()[key]); } }, h("span", {}));
  return h("div", { class: "togrow" }, h("span", {}, label), b);
}
function settingsPage() {
  const label = { teacher: "Teacher", student: "Student", admin: "Administrator" }[user.role];
  const name = h("input", { type: "text", value: user.name }), email = h("input", { type: "email", value: user.email, disabled: true });
  const saved = h("span", { class: "ok" }), pwmsg = h("span", {});
  const cur = h("input", { type: "password", placeholder: "Current password", autocomplete: "current-password" });
  const nw = h("input", { type: "password", placeholder: "New password (" + cfg.password_min + "+ characters)", autocomplete: "new-password" });
  const save = () => act(async () => { user = await api("/me", { method: "PATCH", json: { name: name.value } }); saved.textContent = "Saved ✓";
    document.querySelectorAll("#hdrname,#hdrname2").forEach(e => e.textContent = user.name); setTimeout(() => saved.textContent = "", 2000); });
  const chpw = async () => { pwmsg.className = ""; pwmsg.textContent = "";
    try { const r = await api("/me/password", { method: "POST", json: { current: cur.value, new: nw.value } }); if (r && r.token) { token = r.token; sessionStorage.setItem("boses_token", token); } cur.value = nw.value = ""; pwmsg.className = "ok"; pwmsg.textContent = "Password changed ✓"; }
    catch (e) { pwmsg.className = "err"; pwmsg.textContent = e.message; } };
  const dens = h("div", { class: "row" }, [["Comfortable", false], ["Compact", true]].map(([l, v]) => { const b = h("button", { class: "seg2" + (!!prefs().compact === v ? " on" : ""), onclick: () => { setPref("compact", v); dens.querySelectorAll("button").forEach(x => x.classList.remove("on")); b.classList.add("on"); } }, l); return b; }));
  const parts = [hero("Settings", label + " account"),
    section("Account", h("label", { class: "lab" }, "Full name"), name, h("label", { class: "lab" }, "Email address"), email,
      h("div", { class: "row" }, h("button", { class: "primary", onclick: save }, "Save changes"), saved)),
    section("Change password", cur, nw, h("div", { class: "row" }, h("button", { class: "primary", onclick: chpw }, "Change password"), pwmsg)),
    section("Notifications", toggle("Session finished processing" + (user.role === "student" ? " (new lesson shared)" : ""), "done"), user.role === "student" ? null : toggle("Session failed to process", "fail")),
    section("Language", h("label", { class: "lab" }, "Interface language"), langSwitch()),
    section("Display", h("label", { class: "lab" }, "Display density"), dens)];
  if (user.role === "teacher") parts.push(section("Voice profile", voiceCard()));
  if (user.role !== "admin") {
    const dpw = h("input", { type: "password", placeholder: "Your password to confirm", autocomplete: "current-password" }), dmsg = h("span", { class: "err" });
    const sure = h("input", { type: "checkbox" });
    const gone = async () => { dmsg.textContent = "";
      if (!sure.checked) { dmsg.textContent = "Tick the box to confirm first."; return; }
      try { await api("/me/delete", { method: "POST", json: { password: dpw.value } }); logout(); }
      catch (e) { dmsg.textContent = e.message; } };
    parts.push(section("Delete account",
      h("div", { class: "mut" }, user.role === "teacher"
        ? "This closes your account and removes your name, email and voice profile. Recordings and signed consent forms already uploaded stay on file for the school administrator, as explained in the Data & Privacy notice."
        : "This permanently deletes your account, your flashcard progress and your class memberships. You cannot undo it."),
      dpw, h("label", { class: "row" }, sure, h("span", {}, " I understand this cannot be undone")),
      h("div", { class: "row" }, h("button", { class: "danger", onclick: gone }, "Delete my account"), dmsg)));
  }
  parts.push(section("Session", h("div", { class: "row" }, h("div", { class: "grow" }, h("b", {}, "Sign out of your account"), h("div", { class: "mut" }, "You will need to log in again to use BOSES.")),
    h("button", { onclick: logout }, "→ Log out"))));
  page(...parts);
}

/* ======================= DATA & PRIVACY (all roles) ======================= */
function term(t, def) { return h("span", { class: "term", "data-def": def }, t); }
function clause(n, title, ...body) { return h("div", { class: "clause" }, h("div", { class: "clhead" }, h("span", {}, String(n).padStart(2, "0") + "."), h("b", {}, title)), h("p", {}, ...body)); }
const PRIV = {
  en: { title: "BOSES Data & Privacy Notice", sub: "In line with Republic Act No. 10173 — Data Privacy Act of 2012",
    intro: ["This notice explains how BOSES handles classroom speech data. Hover over the ", { t: "dotted terms", d: "Words with a dotted underline have a plain-language meaning. Hover or tap to read it." }, " for plain-language definitions."],
    clauses: st => [
      ["What we record", ["BOSES records ", { t: "classroom audio", d: "Sound captured by the microphone of the teacher's device while a recording is running, or an audio file the teacher uploads." }, " only when a teacher starts a recording or uploads a file. The microphone is used only while recording and is released when it stops. While recording, BOSES may show a noise alert; it only warns and never changes the audio."]],
      ["How long we keep it", ["The ", { t: "raw audio", d: "The original recording, before any transcription." }, " is stored on the BOSES server. When a teacher deletes a session it is only hidden from the teacher and students; the audio and transcript stay on the server until an administrator deletes them permanently. Transcripts, summaries, keywords and flashcards are kept until they are deleted. Ask the school's Data Protection Officer for the retention period the school applies."]],
      ["Who can access what", ["Access follows ", { t: "role-based access", d: "Each account (teacher, student, administrator) only sees what its role needs." }, ". Teachers see their own classes, transcripts, summaries and flashcards. Students see the lessons their teacher has shared for the classes they joined, which include summaries, keywords and published flashcards" + (st ? " and the transcript" : ". The full transcript is for teachers only") + ". Only administrators can download raw audio."]],
      ["Speaker labels and voice profile", ["To mark who is speaking, a teacher may record a short voice sample. BOSES keeps only a ", { t: "voice profile", d: "A list of numbers that describes how a voice sounds. It is not a recording and cannot be played back." }, " and deletes the sample right away. The profile is used only to label that teacher's own sessions and can be removed at any time in Settings."]],
      ["Spelling corrections", ["BOSES suggests spellings for Bisaya words it does not recognise. Nothing changes unless the teacher accepts a suggestion. The original transcript text is kept, and corrections are applied only when the transcript is shown."]],
      ["Consent and withdrawal", ["Recording requires prior written consent from the school, the teacher and, for students under 18, a parent or guardian. Signed forms can be uploaded below. Anyone may withdraw consent by telling the school's Data Protection Officer in writing, and their data will be handled under ", { t: "the right to erasure", d: "Under RA 10173 a person can ask for their personal data to be erased when it is no longer needed or when consent is withdrawn." }, "."]],
      ["Contact for data requests", ["Send access, correction or deletion requests to the school's ", { t: "Data Protection Officer", d: "The person at the school responsible for following RA 10173." }, ". For unresolved complaints, contact the National Privacy Commission at complaints@privacy.gov.ph."]]] },
  fil: { title: "Abiso sa Data at Privacy ng BOSES", sub: "Alinsunod sa Republic Act No. 10173 — Data Privacy Act of 2012",
    intro: ["Ipinapaliwanag ng abisong ito kung paano pinangangasiwaan ng BOSES ang datos ng pagsasalita sa silid-aralan. Ilagay ang cursor sa mga ", { t: "salitang may tuldok", d: "Ang mga salitang may tuldok sa ilalim ay may simpleng kahulugan. Ilagay ang cursor o pindutin para mabasa." }, " para sa simpleng kahulugan."],
    clauses: st => [
      ["Ano ang nire-record namin", ["Nire-record ng BOSES ang ", { t: "audio ng klase", d: "Tunog na nakuha ng mikropono ng device ng guro habang may recording, o audio file na ina-upload ng guro." }, " lamang kapag nagsimula ng recording o nag-upload ng file ang guro. Ginagamit lamang ang mikropono habang nagre-record at ibinibitaw ito kapag tumigil. Habang nagre-record, maaaring magpakita ang BOSES ng babala sa ingay; nagbababala lamang ito at hindi nito binabago ang audio."]],
      ["Gaano katagal itong iniimbak", ["Ang ", { t: "raw audio", d: "Ang orihinal na recording bago ang anumang transcription." }, " ay nakaimbak sa server ng BOSES. Kapag binura ng guro ang isang session, itinatago lamang ito sa guro at mga mag-aaral; nananatili sa server ang audio at transcript hanggang permanenteng burahin ng isang administrator. Iniingatan ang mga transcript, buod, keyword at flashcard hanggang mabura. Itanong sa Data Protection Officer ng paaralan ang panahon ng pag-iimbak na ipinatutupad ng paaralan."]],
      ["Sino ang may access sa ano", ["Ang access ay batay sa ", { t: "tungkulin (role)", d: "Ang bawat account (guro, mag-aaral, administrator) ay nakakakita lamang ng kailangan ng tungkulin nito." }, ". Nakikita ng mga guro ang kanilang mga klase, transcript, buod at flashcard. Nakikita ng mga mag-aaral ang mga araling ibinahagi ng kanilang guro sa mga klaseng sinalihan nila, kasama ang mga buod, keyword at nailathalang flashcard" + (st ? " at ang transcript" : ". Ang buong transcript ay para sa mga guro lamang") + ". Mga administrator lamang ang makakapag-download ng raw audio."]],
      ["Mga label ng nagsasalita at voice profile", ["Upang malaman kung sino ang nagsasalita, maaaring mag-record ang guro ng maikling voice sample. Ang iniingatan lamang ng BOSES ay ang ", { t: "voice profile", d: "Listahan ng mga numerong naglalarawan kung paano tumutunog ang isang boses. Hindi ito recording at hindi maaaring pakinggan." }, " at agad na binubura ang sample. Ginagamit lamang ang profile para lagyan ng label ang sariling mga session ng gurong iyon at maaaring alisin anumang oras sa Settings."]],
      ["Mga pagwawasto ng baybay", ["Nagmumungkahi ang BOSES ng baybay para sa mga salitang Bisaya na hindi nito nakikilala. Walang nagbabago maliban kung tanggapin ng guro ang mungkahi. Iniingatan ang orihinal na teksto ng transcript, at ipinapakita lamang ang mga pagwawasto kapag ipinakita ang transcript."]],
      ["Pahintulot at pag-withdraw", ["Kailangan ng recording ang paunang nakasulat na pahintulot mula sa paaralan, sa guro at, para sa mga mag-aaral na wala pang 18, sa magulang o tagapag-alaga. Maaaring i-upload sa ibaba ang mga nilagdaang form. Maaaring bawiin ng sinuman ang pahintulot sa pamamagitan ng nakasulat na abiso sa Data Protection Officer ng paaralan, at hahawakan ang kanilang datos alinsunod sa ", { t: "karapatan sa pagbura", d: "Sa ilalim ng RA 10173, maaaring hilingin ng isang tao na burahin ang kanyang personal na datos kapag hindi na ito kailangan o kapag binawi ang pahintulot." }, "."]],
      ["Kontak para sa mga kahilingan sa datos", ["Ipadala ang mga kahilingan sa access, pagtatama o pagbura sa ", { t: "Data Protection Officer", d: "Ang taong responsable sa paaralan sa pagsunod sa RA 10173." }, " ng paaralan. Para sa mga hindi nalutas na reklamo, makipag-ugnayan sa National Privacy Commission sa complaints@privacy.gov.ph."]]] }
};
function privacyPage() {
  const P = PRIV[lang()] || PRIV.en, mk = parts => parts.map(x => typeof x === "string" ? x : term(x.t, x.d));
  const out = [h("div", { class: "hero" }, h("h1", {}, P.title), h("p", {}, P.sub)), h("div", { class: "note lime" }, ...mk(P.intro))];
  P.clauses(cfg.student_transcript).forEach(([t, parts], i) => out.push(clause(i + 1, t, ...mk(parts))));
  page(...out);
  consentSection().then(n => main.append(n));
}

/* ======================= ADMIN ======================= */
const hrs = secs => (secs / 3600).toFixed(1) + " h";
async function adminDash() {
  page(hero("Administrator Dashboard", user.name), h("div", { class: "card" }, "Loading..."));
  try {
    const [s, ss, cs] = await Promise.all([api("/admin/stats"), api("/admin/sessions"), api("/classes")]);
    const u = s.users, se = s.sessions, total = ss.reduce((a, x) => a + (x.duration_sec || 0), 0);
    const out = [hero("Administrator Dashboard", user.name + " · all schools data on this server"),
      h("div", { class: "stats" }, stat(ss.length, "Total Sessions Logged"), stat(hrs(total), "Total Recording Hours"), stat(u.teacher || 0, "Teachers"), stat(u.student || 0, "Students"),
        stat(s.classes, "Classes"), stat(se.completed || 0, "Completed"), stat((se.failed || 0), "Failed", "", (se.failed ? "var(--coral)" : "")), stat(mb(s.raw_audio_bytes), "Raw Audio Stored"))];
    if (s.inactive_teachers) out.push(h("div", { class: "note gold row" }, h("b", { class: "grow" }, s.inactive_teachers + " teacher account(s) are waiting for your approval."), h("button", { class: "small", onclick: () => go("users") }, "Review →")));
    const log = h("div", { class: "card" }, h("h2", {}, "Session log"));
    if (!ss.length) log.append(empty("No sessions yet."));
    else { const t = h("table", {}, th2("Date", "Teacher", "Lesson", "Duration", "Status", "Audio", ""));
      for (const x of ss.slice(0, 30)) t.append(h("tr", {}, h("td", { class: "mut" }, when(x.created_at)), h("td", {}, h("b", {}, x.teacher_name)), h("td", {}, x.title, h("div", { class: "mut" }, x.class_name)),
        h("td", {}, x.duration_sec ? fmt(x.duration_sec) : "-"), h("td", {}, badge(x.status), x.hidden ? h("span", { class: "badge ph" }, "hidden") : null), h("td", {}, x.has_audio ? mb(x.raw_bytes) : "-"),
        h("td", {}, h("button", { class: "small blue", onclick: () => showSession(x.id, () => go("dash")) }, "View"))));
      log.append(t); }
    const cl = h("div", { class: "card" }, h("h2", {}, "Classes"));
    if (!cs.length) cl.append(empty("No classes yet."));
    else { const t = h("table", {}, th2("Class", "Teacher", "Code", "Students", "Sessions", ""));
      for (const c of cs) t.append(h("tr", {}, h("td", {}, c.name, h("div", { class: "mut" }, c.subject || "")), h("td", {}, c.teacher_name),
        h("td", {}, h("span", { class: "code" + (c.is_open ? "" : " off"), style: "font-size:14px;letter-spacing:2px" }, c.code)), h("td", {}, c.student_count), h("td", {}, c.session_count),
        h("td", {}, h("div", { class: "row" },
          h("button", { class: "small", onclick: () => act(async () => { await api("/classes/" + c.id, { method: "PATCH", json: { is_open: !c.is_open } }); adminDash(); }) }, c.is_open ? "Close code" : "Open code"),
          h("button", { class: "small danger", onclick: async () => { if (await ask("Delete class '" + c.name + "' with ALL its sessions and raw audio? This cannot be undone.")) act(async () => { await api("/classes/" + c.id + "?force=true", { method: "DELETE" }); adminDash(); }); } }, "Delete")))));
      cl.append(t); }
    page(...out, log, cl);
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

async function adminAudio() {
  page(hero("Raw Audio", "Original recordings kept on the server. Only administrators can download or delete them."), h("div", { class: "card" }, "Loading..."));
  try {
    const ss = (await api("/admin/sessions")), withAudio = ss.filter(s => s.has_audio), box = h("div", { class: "card" });
    if (!ss.length) box.append(empty("No sessions yet."));
    else { const t = h("table", {}, th2("Lesson", "Class / teacher", "Status", "Raw audio", ""));
      for (const s of ss) t.append(h("tr", {}, h("td", {}, h("b", {}, s.title), h("div", { class: "mut" }, when(s.created_at))), h("td", {}, s.class_name, h("div", { class: "mut" }, s.teacher_name)),
        h("td", {}, badge(s.status), s.hidden ? h("span", { class: "badge ph" }, "hidden by teacher") : null), h("td", {}, s.has_audio ? mb(s.raw_bytes) : "-"),
        h("td", {}, h("div", { class: "row" }, h("button", { class: "small blue", onclick: () => showSession(s.id, adminAudio) }, "Open"),
          s.has_audio ? h("button", { class: "small", onclick: () => act(() => downloadAudio(s)) }, "Download audio") : null,
          s.hidden ? h("button", { class: "small", onclick: () => act(async () => { await api("/sessions/" + s.id + "/restore", { method: "POST" }); adminAudio(); }) }, "Restore") : null,
          h("button", { class: "small danger", onclick: async () => { if (await ask("PERMANENTLY delete this session and its raw audio? This cannot be undone.")) act(async () => { await api("/sessions/" + s.id, { method: "DELETE" }); adminAudio(); }); } }, "Delete")))));
      box.append(t); }
    const exp = h("div", { class: "card" }, h("h2", {}, "Training data"),
      h("p", { class: "mut" }, "Cuts every processed session into short clips and pairs each with its transcript (after the teachers' spelling fixes), ready to fine-tune Whisper on Google Colab. Read the transcripts first: the model learns whatever text is in them. Contains student voices: keep the file private."),
      h("button", { class: "primary", onclick: () => act(async () => { toast("Preparing the file, this can take a minute...", "ok"); const b = await api("/admin/training-export", { blob: true });
        const l = h("a", { href: URL.createObjectURL(b), download: "boses_training_data.zip" }); document.body.append(l); l.click(); l.remove(); toast("Training data downloaded ✓", "ok"); }) }, "Export training data (ZIP)"));
    page(hero("Raw Audio", withAudio.length + " recording(s) stored · " + mb(withAudio.reduce((a, s) => a + s.raw_bytes, 0))), box, exp);
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

async function adminUsers() {
  const name = h("input", { type: "text", placeholder: "Full name" }), email = h("input", { type: "email", placeholder: "Email" });
  const pw = h("input", { type: "password", placeholder: "Password (8+ characters)" });
  const role = h("select", {}, h("option", { value: "teacher" }, "Teacher"), h("option", { value: "student" }, "Student"), h("option", { value: "admin" }, "Admin"));
  const body = h("div", { class: "card" }, "Loading...");
  async function load() {
    try {
      const us = await api("/admin/users"); clear(body);
      const t = h("table", {}, th2("Name", "Role", "Activity", "Voice profile", "Status", "Actions"));
      for (const u of us.sort((a, b) => (a.is_active === b.is_active ? 0 : a.is_active ? 1 : -1))) {
        const sel = h("select", { style: "margin:0;width:auto", onchange: () => act(async () => { let cp; if (sel.value === "admin" && u.role !== "admin") { cp = await adminPw(); if (!cp) { sel.value = u.role; return; } } await api("/admin/users/" + u.id, { method: "PATCH", json: { role: sel.value, confirm_password: cp } }); load(); }) },
          ["teacher", "student", "admin"].map(r => h("option", { value: r, selected: r === u.role }, r)));
        const waiting = !u.is_active && u.role === "teacher";
        t.append(h("tr", {}, h("td", {}, h("b", {}, u.name), h("div", { class: "mut" }, u.email)), h("td", {}, sel),
          h("td", { class: "mut" }, u.role === "teacher" ? u.sessions + " session(s)" : u.role === "student" ? u.classes + " class(es)" : "-"),
          h("td", {}, u.role === "teacher" ? h("span", { class: "badge " + (u.voice_enrolled ? "s-completed" : "") }, u.voice_enrolled ? "Enrolled ✓" : "Not enrolled") : h("span", { class: "mut" }, "—")),
          h("td", {}, u.email_verified === false ? h("span", { class: "badge s-recorded" }, "email not confirmed") : null, u.is_active ? h("span", { class: "ok" }, "active") : h("span", { class: waiting ? "badge s-recorded" : "err" }, waiting ? "waiting for approval" : "inactive")),
          h("td", {}, h("div", { class: "row" },
            u.email_verified === false ? h("button", { class: "small", onclick: () => act(async () => { await api("/admin/users/" + u.id + "/verify", { method: "POST" }); load(); }) }, "Mark verified") : null,
            h("button", { class: "small" + (waiting ? " blue" : ""), onclick: () => act(async () => { await api("/admin/users/" + u.id, { method: "PATCH", json: { is_active: !u.is_active } }); load(); }) }, u.is_active ? "Disable" : waiting ? "Approve" : "Enable"),
            h("button", { class: "small", onclick: async () => { const p = await askText("New password for " + u.name + " (8+ characters):"); if (p) act(async () => { let cp; if (u.role === "admin" && u.id !== user.id) { cp = await adminPw(); if (!cp) return; } await api("/admin/users/" + u.id, { method: "PATCH", json: { password: p, confirm_password: cp } }); toast("Password changed ✓", "ok"); }); } }, "Reset password"),
            h("button", { class: "small danger", onclick: async () => { if (await ask("Delete " + u.name + "?")) act(async () => { await api("/admin/users/" + u.id, { method: "DELETE" }); load(); }); } }, "Delete")))));
      }
      body.append(t);
    } catch (e) { clear(body); body.append(h("div", { class: "err" }, e.message)); }
  }
  page(hero("User Management", "Approve teachers, add accounts, reset passwords"),
    h("div", { class: "card" }, h("h2", {}, "Add a user"), h("div", { class: "row" }, h("div", { class: "grow" }, name), h("div", { class: "grow" }, email)),
      h("div", { class: "row" }, h("div", { class: "grow" }, pw), h("div", { class: "grow" }, role)),
      h("button", { class: "primary", onclick: () => act(async () => { let cp; if (role.value === "admin") { cp = await adminPw(); if (!cp) return; } await api("/admin/users", { method: "POST", json: { name: name.value, email: email.value, password: pw.value, role: role.value, confirm_password: cp } }); name.value = email.value = pw.value = ""; load(); }) }, "Create user")),
    body);
  load();
}


/* ---------- teacher voice profile (for Teacher/Student labels) ---------- */
/* ---------- teacher voice profile (for Teacher/Student labels) ---------- */
function voiceCard() {
  const box = h("div", { class: "card" }, "Loading...");
  let rec = null, chunks = [], stream = null, t0 = 0, tick = null;
  const READ = "Read this aloud in your normal teaching voice for about 20 seconds: introduce today's lesson, explain one idea, and ask the class a question.";
  async function load() {
    clear(box);
    let v; try { v = await api("/me/voice"); } catch (e) { box.append(h("div", { class: "err" }, e.message)); return; }
    const status = h("div", { class: "mut" }, "");
    const timer = h("span", { class: "mut" }, "");
    const start = h("button", {}, v.enrolled ? "Record again" : "Record voice sample");
    const stop = h("button", { class: "primary hidden" }, "Stop and save");
    box.append(h("div", { class: "row" }, h("h2", { style: "margin:0" }, "Your voice profile"),
      h("span", { class: "badge" + (v.enrolled ? "" : " ph") }, v.enrolled ? "set up" : "not set up")));
    box.append(h("p", { class: "mut", style: "margin:6px 0" }, "BOSES uses this to tell your voice from your students' in transcripts. Only a numeric voice profile is kept; the recording is deleted right after. You can remove it any time."));
    if (!v.service_on) { box.append(h("div", { class: "mut" }, "Speaker labeling is turned off on this server for now.")); return; }
    box.append(h("p", {}, READ), h("div", { class: "row" }, start, stop, timer));
    const up = h("details", { style: "margin:8px 0" }, h("summary", { style: "cursor:pointer" }, "Or upload a recording of the teacher's voice"));
    const f = h("input", { type: "file", accept: "audio/*,video/mp4" });
    const st = h("input", { type: "number", min: "0", value: "0", step: "1", style: "width:90px" });
    const ln = h("input", { type: "number", min: "15", max: "120", value: "40", step: "5", style: "width:90px" });
    const ok = h("input", { type: "checkbox" });
    const go = h("button", { class: "primary", onclick: async () => {
      if (!f.files[0]) { status.textContent = "Choose an audio file first."; return; }
      if (!ok.checked) { status.textContent = "Tick the consent box first."; return; }
      status.textContent = "Uploading..."; status.className = "mut";
      const fd = new FormData(); fd.append("file", f.files[0]); fd.append("start", st.value || "0"); fd.append("seconds", ln.value || "40"); fd.append("consent", "true");
      try { await api("/me/voice", { method: "POST", body: fd }); load(); } catch (e) { status.textContent = e.message; status.className = "err"; }
    } }, "Upload and use as voice profile");
    up.append(h("p", { class: "mut", style: "margin:6px 0" }, "Pick a clip where ONLY this teacher is talking (no students, no other voices), recorded with the same mic and room as the classes. Set where the clip starts and how many seconds to use (15-120). The file is deleted right after the voice profile is made."),
      h("div", { class: "row" }, f), h("div", { class: "row", style: "margin-top:6px" }, h("span", {}, "Start at (seconds)"), st, h("span", {}, "Use (seconds)"), ln),
      h("label", { class: "row", style: "margin:8px 0;gap:6px" }, ok, h("span", {}, "The teacher whose voice this is agreed to this (RA 10173).")), go);
    box.append(up);
    if (v.enrolled) box.append(h("p", {}, h("button", { class: "danger", onclick: () => act(async () => { await api("/me/voice", { method: "DELETE" }); load(); }) }, "Remove my voice profile")));
    box.append(status);
    start.onclick = async () => {
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }); }
      catch (e) { status.textContent = "Microphone blocked. Allow it in the browser."; return; }
      chunks = []; rec = new MediaRecorder(stream);
      rec.ondataavailable = e => e.data.size && chunks.push(e.data);
      rec.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        status.textContent = "Saving...";
        const fd = new FormData(); fd.append("file", new Blob(chunks, { type: rec.mimeType }), "voice.webm");
        try { await api("/me/voice", { method: "POST", body: fd }); load(); } catch (e) { status.textContent = e.message; status.className = "err"; }
      };
      rec.start(); t0 = Date.now(); start.classList.add("hidden"); stop.classList.remove("hidden");
      tick = setInterval(() => timer.textContent = fmt((Date.now() - t0) / 1000) + (Date.now() - t0 < 15000 ? "  (keep going to at least 0:15)" : ""), 500);
    };
    stop.onclick = () => { clearInterval(tick); rec.stop(); stop.classList.add("hidden"); };
  }
  load();
  return box;
}

/* ---------- noise monitoring (alert only: it never changes or cleans the audio) ---------- */
/* NOISE-START */
const NOISE_PRESETS = {
  low:    { label: "Low sensitivity",    floor: -35, snr: 10 },
  normal: { label: "Normal sensitivity", floor: -40, snr: 15 },
  high:   { label: "High sensitivity",   floor: -45, snr: 20 }
};
function noiseVerdict(levels, p) {            // levels = one dBFS value per 100 ms
  if (levels.length < 100) return null;       // wait for ~10 s of audio first
  const s = levels.slice().sort((a, b) => a - b);
  const q = f => s[Math.min(s.length - 1, Math.floor(f * (s.length - 1)))];
  const floor = q(0.1), speech = q(0.9);      // quietest 10% of moments ~ background noise, loudest 10% ~ speech
  if (speech < -50) return { noisy: false, floor, speech, quiet: true };
  return { noisy: floor > p.floor || (speech - floor) < p.snr, floor, speech };
}
class NoiseDetector {
  constructor(preset) { this.p = NOISE_PRESETS[preset] || NOISE_PRESETS.normal; this.levels = []; this.on = false; this.bad = 0; this.good = 0; this.ticks = 0; this.last = null; }
  setPreset(k) { this.p = NOISE_PRESETS[k] || this.p; }
  push(db) {                                   // call every 100 ms; judges once per second
    this.levels.push(db); if (this.levels.length > 200) this.levels.shift();
    if (++this.ticks % 10 !== 0) return null;
    const v = noiseVerdict(this.levels, this.p); this.last = v;
    if (!v) return v;
    if (v.noisy) { this.bad++; this.good = 0; } else { this.good++; this.bad = 0; }
    if (!this.on && this.bad >= 5) this.on = true;       // noisy for 5 s in a row -> alert
    else if (this.on && this.good >= 10) this.on = false; // clear for 10 s in a row -> alert off
    return v;
  }
}
/* NOISE-END */

/* ---------- recorder ---------- */
function recorderCard(classId, onSaved) {
  const title = h("input", { type: "text", placeholder: "Session title, e.g. Database normalization" });
  const status = h("div", { class: "mut" }, "Allow microphone access when your browser asks.");
  const timer = h("span", { class: "timer" }, "0:00");
  const dot = h("span", { class: "rec-dot hidden" });
  const startBtn = h("button", { class: "primary" }, "Start recording");
  const stopBtn = h("button", { disabled: true }, "Stop and save");
  const file = h("input", { type: "file", accept: "audio/*,.m4a,.mp3,.wav,.webm,.ogg" });
  const upBtn = h("button", {}, "Upload file");
  const sens = h("select", { style: "width:auto;margin:0" }, Object.entries(NOISE_PRESETS).map(([k, v]) => h("option", { value: k, selected: k === "normal" }, v.label)));
  const meterFill = h("div", { style: "height:100%;width:0%;background:#16794c;transition:width .1s" });
  const meter = h("div", { style: "height:8px;width:180px;background:#eef0f3;border-radius:4px;overflow:hidden" }, meterFill);
  const noiseTxt = h("span", { class: "mut" }, "");
  const banner = h("div", { class: "hidden", style: "margin-top:10px;padding:10px 12px;border-radius:8px;background:#fff4e5;border:1px solid #fedf89;color:#7a2e0e" },
    h("b", {}, "Background noise is high. "), "It may lower transcription accuracy. Try moving the microphone closer to the speaker or reducing classroom noise. This alert does not remove noise from the recording.");
  const noiseRow = h("div", { class: "row hidden", style: "margin-top:10px" }, h("span", { class: "mut" }, "Noise level"), meter, noiseTxt, h("span", { class: "grow" }), sens);
  let chunks = [], stream = null, t0 = 0, tick = null, actx = null, noiseTimer = null, detector = null;

  function stopNoise() {
    clearInterval(noiseTimer); noiseTimer = null; detector = null;
    if (actx) { actx.close().catch(() => {}); actx = null; }
    noiseRow.classList.add("hidden"); banner.classList.add("hidden"); meterFill.style.width = "0%";
  }
  function startNoise(st) {
    try {
      const AC = window.AudioContext || window.webkitAudioContext; if (!AC) return;
      actx = new AC(); const an = actx.createAnalyser(); an.fftSize = 2048;
      actx.createMediaStreamSource(st).connect(an);
      const buf = new Float32Array(an.fftSize); detector = new NoiseDetector(sens.value);
      noiseRow.classList.remove("hidden");
      noiseTimer = setInterval(() => {
        an.getFloatTimeDomainData(buf); let sum = 0; for (let i = 0; i < buf.length; i++) sum += buf[i] * buf[i];
        const db = 20 * Math.log10(Math.max(Math.sqrt(sum / buf.length), 1e-5));
        meterFill.style.width = Math.max(0, Math.min(100, (db + 80) * 100 / 80)) + "%";
        const v = detector.push(db);
        if (v === null) return;
        noiseTxt.textContent = detector.on ? "HIGH" : (v ? "OK" : "measuring...");
        meterFill.style.background = detector.on ? "#b54708" : "#16794c";
        banner.classList.toggle("hidden", !detector.on);
      }, 100);
    } catch (_) { /* noise monitor is optional: recording continues without it */ }
  }
  sens.onchange = () => { if (detector) detector.setPreset(sens.value); };

  async function send(blob, name) {
    const fd = new FormData();
    fd.append("classroom_id", classId); fd.append("title", title.value || "Untitled session"); fd.append("file", blob, name);
    status.className = "mut"; status.textContent = "Saving recording...";
    try { const s = await api("/sessions", { method: "POST", body: fd }); onSaved(s.id); }
    catch (e) { status.className = "err"; status.textContent = e.message; }
  }
  startBtn.onclick = async () => {
    if (!navigator.mediaDevices || !window.MediaRecorder) { status.className = "err"; status.textContent = "This browser cannot record. Use Chrome or Edge on localhost or HTTPS."; return; }
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: false } }); }
    catch (_) { status.className = "err"; status.textContent = "Microphone permission was blocked."; return; }
    chunks = []; rec = new MediaRecorder(stream);
    rec.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
    rec.onstop = () => {
      stream.getTracks().forEach(tr => tr.stop());
      const type = rec.mimeType || "audio/webm";
      const ext = type.includes("ogg") ? ".ogg" : type.includes("mp4") ? ".m4a" : ".webm";
      rec = null; send(new Blob(chunks, { type }), "recording" + ext);
    };
    rec.start(30000); t0 = Date.now(); dot.classList.remove("hidden"); startNoise(stream);
    tick = setInterval(() => { timer.textContent = fmt((Date.now() - t0) / 1000); }, 500);
    startBtn.disabled = true; stopBtn.disabled = false; status.className = "mut"; status.textContent = "Recording... keep this tab open.";
  };
  stopBtn.onclick = () => { clearInterval(tick); stopNoise(); dot.classList.add("hidden"); startBtn.disabled = false; stopBtn.disabled = true; if (rec && rec.state !== "inactive") rec.stop(); };
  upBtn.onclick = () => { if (file.files[0]) send(file.files[0], file.files[0].name); else { status.className = "err"; status.textContent = "Choose a file first."; } };
  window.onbeforeunload = () => (rec ? "Recording in progress" : undefined);

  return h("div", { class: "card" }, h("h2", {}, "Record this class"), title,
    h("div", { class: "row" }, dot, timer, startBtn, stopBtn), noiseRow, banner, status,
    h("hr", { style: "border:0;border-top:1px solid var(--line);margin:14px 0" }),
    h("div", { class: "mut" }, "For testing: upload an existing audio file instead"), h("div", { class: "row" }, file, upBtn));
}

/* ======================= SESSION DETAIL (all roles) ======================= */
/* ======================= SESSION DETAIL (all roles) ======================= */
let pendingSeek = null, sumTab = "extractive";

/* A key term inside a sentence: click it for the definition from the lesson and every time it was said. */
function kwNodes(text, ex, sid, canSeek) {
  const terms = ex && ex.terms ? Object.keys(ex.terms).filter(Boolean).sort((a, b) => b.length - a.length) : [];
  if (!terms.length) return [text];
  const re = new RegExp("(?<![\\p{L}])(" + terms.map(x => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")(?![\\p{L}])", "giu");
  const out = []; let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(text.slice(last, m.index));
    const key = terms.find(x => x.toLowerCase() === m[0].toLowerCase());
    out.push(termSpan(m[0], ex.terms[key], key, sid, canSeek));
    last = m.index + m[0].length;
  }
  if (last < text.length) out.push(text.slice(last));
  return out;
}
function termSpan(label, info, key, sid, canSeek) {
  const pop = h("span", { class: "kwpop hidden" });
  const sp = h("span", { class: "kwwrap" });
  const tag = h("span", { class: "kw", onclick: ev => { ev.stopPropagation(); document.querySelectorAll(".kwpop").forEach(x => x !== pop && x.classList.add("hidden")); pop.classList.toggle("hidden"); } }, label);
  pop.append(h("b", { class: "kwt" }, key),
    h("span", { class: "kwd" }, info && info.definition ? "From the lesson: " + info.definition : "No sentence in the lesson explains this term on its own."));
  if (info && info.secs && info.secs.length) {
    pop.append(h("span", { class: "kwm" }, "Appears at:"),
      h("span", {}, info.secs.map(s => h("button", { class: "kwts", disabled: !canSeek, onclick: ev => { ev.stopPropagation(); pendingSeek = s; openSession(sid, "transcript"); } }, fmt(s)))));
  }
  pop.append(h("span", { class: "kwx", onclick: ev => { ev.stopPropagation(); pop.classList.add("hidden"); } }, "[close]"));
  sp.append(tag, pop);
  return sp;
}
document.addEventListener("click", () => document.querySelectorAll(".kwpop,.wpop").forEach(x => x.classList.add("hidden")));

const MODE_KEY = { transcript: "transcripts", summary: "summaries", flashcards: "flashcards" };
function highlight(key) {
  current = key;
  document.querySelectorAll(".side button").forEach(b => b.classList.toggle("on", b.dataset.k === key));
}
/* Open one session on the tab that owns the job: Transcripts, Summaries or Flashcards. The sidebar follows. */
function openSession(id, mode) {
  const key = MODE_KEY[mode] || "sessions";
  highlight(key);
  showSession(id, () => navList.some(n => n[0] === key) ? go(key) : go(user.role === "admin" ? "audio" : "dash"), mode);
}

async function sessionTabs(box, id, mode) {
  try {
    const all = (await api("/sessions")).filter(x => x.status === "completed" || x.id === id);
    all.sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
    box.append(...all.slice(0, 8).map(x => h("button", { class: x.id === id ? "on" : "", onclick: () => x.id !== id && openSession(x.id, mode) },
      h("small", {}, when(x.created_at)), h("span", {}, x.title))));
  } catch (_) {}
}

async function showSession(id, back, mode) {
  const wrap = h("div", { class: "card" }, "Loading...");
  const tabs = h("div", { class: "stabs" });
  page(h("div", {}, h("button", { onclick: back }, "< Back")), tabs, wrap);
  if (mode) sessionTabs(tabs, id, mode);
  const isStaff = user.role !== "student";

  async function render() {
    let s;
    try { s = await api("/sessions/" + id); } catch (e) { clear(wrap); wrap.append(h("div", { class: "err" }, e.message)); clearInterval(pollTimer); return; }
    clear(wrap);
    wrap.append(h("h2", {}, s.title), h("div", { class: "row" }, badge(s.status),
      s.hidden ? h("span", { class: "badge ph" }, "hidden by teacher") : null,
      h("span", { class: "mut" }, s.class_name + "  -  " + when(s.created_at) + (s.duration_sec ? "  -  " + fmt(s.duration_sec) : ""))));
    if (s.error) wrap.append(h("div", { class: "err" }, "Error: " + s.error));
    if (isStaff && (s.status === "recorded" || s.status === "failed")) {
      const clean = h("select", { style: "width:auto;margin:0 0 0 10px" }, [["light", "Noise cleanup: Light (recommended)"], ["strong", "Noise cleanup: Strong (noisy room)"], ["off", "Noise cleanup: Off"]].map(([v, l]) => h("option", { value: v }, l)));
      try { clean.value = localStorage.getItem("boses_clean") || "light"; } catch (_) {}
      clean.onchange = () => { try { localStorage.setItem("boses_clean", clean.value); } catch (_) {} };
      wrap.append(h("p", { class: "row" }, h("button", { class: "primary", onclick: () => act(async () => { await api("/sessions/" + id + "/process?clean=" + clean.value, { method: "POST" }); render(); }) },
        s.status === "failed" ? "Retry processing" : "Process this recording"), clean));
    }
    if (s.status === "processing") {
      const pr = s.progress || { percent: 3, stage: "Starting" };
      wrap.append(h("div", { class: "card prog" }, h("div", { class: "row", style: "justify-content:space-between" }, h("b", {}, pr.stage), h("span", {}, pr.percent + "%")),
        h("div", { class: "bar" }, h("i", { style: "width:" + pr.percent + "%" })),
        h("div", { class: "mut" }, "This page updates by itself. Long classes can take several minutes. You can leave this page; we will notify you when it is ready."),
        isStaff ? h("div", { style: "margin-top:10px" }, h("button", { class: "small danger", onclick: async () => {
          if (!(await ask("Stop processing this recording? You can start it again later.", "Stop"))) return;
          act(async () => { await api("/sessions/" + id + "/cancel", { method: "POST" }); render(); }); } }, "Cancel processing")) : null));
      clearInterval(pollTimer); pollTimer = setInterval(render, 2500);
    } else clearInterval(pollTimer);
    if (s.status === "completed" && !mode) {
      wrap.append(h("p", { class: "mut", style: "margin-top:14px" }, "This recording is processed. Open it where you need it:"),
        h("div", { class: "row" }, (isStaff || cfg.student_transcript) ? h("button", { class: "small blue", onclick: () => openSession(id, "transcript") }, "Transcript \u2192") : null,
          h("button", { class: "small blue", onclick: () => openSession(id, "summary") }, "Summary \u2192"),
          h("button", { class: "small blue", onclick: () => openSession(id, "flashcards") }, "Flashcards \u2192")));
    }
    if (s.status === "completed" && mode === "transcript") {
      const canToggle = !s.transcript_hidden && s.segments.length > 0;
      let trOpen = true;
      try { trOpen = localStorage.getItem("boses_tr_open") !== "0"; } catch (_) {}
      const t = h("div", { style: trOpen ? "" : "display:none" });
      const tog = canToggle ? h("button", { class: "small", style: "margin-left:10px;vertical-align:middle", onclick: () => {
        trOpen = !trOpen; t.style.display = trOpen ? "" : "none"; tog.textContent = trOpen ? "\u25BE Hide" : "\u25B8 Show";
        try { localStorage.setItem("boses_tr_open", trOpen ? "1" : "0"); } catch (_) {} } }, trOpen ? "\u25BE Hide" : "\u25B8 Show") : null;
      wrap.append(h("h2", { id: "sec-transcript", style: "margin-top:16px" }, "Transcript ", tog,
        s.reviewed && !isStaff ? h("span", { class: "badge" }, "checked by teacher") : null,
        s.transcript_hidden ? null : s.segments.some(x => x.speaker !== "Unlabeled") ? null : h("span", { class: "badge ph" }, "no speaker labels (teacher voice profile needed)")));
      if (isStaff && s.segments.length) wrap.append(reviewBanner(s, render)); if (!reviewMode) wrap.append(needsReview(s, render));
      for (const x of s.segments) t.append(isStaff && reviewMode ? segEditor(x) : h("div", { class: "seg " + x.speaker, "data-start": x.start }, h("div", { class: "meta" }, fmt(x.start), h("span", { class: "who" }, x.speaker)), h("div", {}, ...(isStaff ? lineNodes(x, s, render) : [x.text])), x.langs ? h("div", { class: "lg" }, langLine(x.langs)) : null));
      wrap.append(s.transcript_hidden ? h("div", { class: "mut" }, "Your teacher shares the summary, keywords and flashcards. The full transcript is for the teacher only.") : s.segments.length ? t : h("div", { class: "mut" }, "No speech detected."));
      if (isStaff) wrap.append(h("div", { class: "row", style: "margin:6px 0 2px" }, h("button", { class: "small", onclick: async () => {
        if (!(await ask("Run this recording again? The transcript, summary, keywords and flashcards are replaced. Spelling fixes and edited flashcards for this session are lost.", "Reprocess"))) return;
        act(async () => { await api("/sessions/" + id + "/process?redo=true&clean=" + (localStorage.getItem("boses_clean") || "light"), { method: "POST" }); render(); }); } }, "↻ Reprocess this recording"),
        ));
      if (s.corrections) wrap.append(h("div", { class: "mut", style: "margin-top:6px" }, s.corrections + " word(s) corrected by the teacher."));
    }
    if (s.status === "completed" && mode === "summary") {
      if (isStaff) wrap.append(h("div", { class: "row", style: "margin-top:12px" }, h("button", { class: "small", onclick: async () => {
        if (!(await ask("Rewrite the key sentences, overview and keywords from the transcript as it is now? Flashcards are not changed.", "Rewrite"))) return;
        act(async () => { await api("/sessions/" + id + "/notes?part=summary", { method: "POST" }); render(); }); } }, "✎ Rewrite overview & keywords")));
      let ex = null;
      const wait = h("div", { class: "mut", style: "margin-top:12px" }, "Calculating SHAP importance...");
      wrap.append(wait);
      try { ex = await api("/sessions/" + id + "/explain"); } catch (_) {}
      wait.remove();
      const canSeek = isStaff || cfg.student_transcript;
      const over = s.summaries.find(x => x.type !== "extractive");
      const keyS = s.summaries.find(x => x.type === "extractive");
      const tabsRow = h("div", { class: "sumtabs" }, [["extractive", "Extractive Summary"], ["abstractive", "Abstractive Summary"]].map(([k, l]) =>
        h("button", { class: sumTab === k ? "on" : "", onclick: () => { sumTab = k; render(); } }, l)));
      wrap.append(tabsRow);
      if (s.keywords.length) wrap.append(h("div", { class: "row", style: "margin:12px 0 4px" }, s.keywords.map(k => {
        const info = ex && ex.terms && ex.terms[k.keyword];
        return info ? termSpan(k.keyword, info, k.keyword, id, canSeek) : h("span", { class: "badge" }, k.keyword); })));
      if (sumTab === "extractive") {
        wrap.append(h("p", { class: "mono-note" }, "Top sentences by SHAP importance \u00b7 highlighted terms are clickable"));
        const items = ex && ex.sentences && ex.sentences.length ? ex.sentences
          : (keyS ? keyS.content.split("\n").filter(Boolean).map(x => ({ text: x, score: null })) : []);
        if (!items.length) wrap.append(h("div", { class: "mut" }, "No key sentences yet."));
        items.forEach(x => {
          const why = x.why ? h("div", { class: "why hidden" },
            h("div", { class: "row" }, h("span", { class: "tagpill" }, "AI EXPLANATION"), h("span", { class: "mono-note", style: "margin:0" }, "SHAP \u00b7 machine-generated")),
            h("p", { style: "margin:6px 0 0" }, x.why)) : null;
          const card = h("div", { class: "scard", onclick: () => why && why.classList.toggle("hidden") },
            h("div", { class: "row", style: "align-items:flex-start;flex-wrap:nowrap;gap:12px" },
              x.score != null ? h("div", { class: "sscore" }, h("b", {}, x.score.toFixed(2)), h("small", {}, "SHAP")) : null,
              h("div", { style: "flex:1" }, h("div", { onclick: ev => { if (ev.target.closest(".kwwrap")) ev.stopPropagation(); } }, ...kwNodes(x.text, ex, id, canSeek)),
                x.score != null ? h("div", { class: "sbar" }, h("i", { style: "width:" + Math.round(x.score * 100) + "%" })) : null),
              why ? h("span", { class: "mut" }, "\u25BE") : null), why);
          wrap.append(card);
        });
        if (ex && ex.note) wrap.append(h("p", { class: "mono-note", style: "margin-top:10px" }, ex.note));
      } else {
        const lines = over ? over.content.split("\n").filter(Boolean) : [];
        wrap.append(h("div", { class: "scard", style: "cursor:default" }, over && over.placeholder ? h("span", { class: "badge ph" }, "placeholder") : null,
          h("p", { style: "margin:0;line-height:1.85" }, ...kwNodes(lines.join(" "), ex, id, canSeek))),
          h("span", { class: "chipnote" }, "\u2139 SHAP explanation not available for abstractive summaries"));
      }
    }
    if (s.status === "completed" && mode === "flashcards") {
      if (isStaff) wrap.append(h("div", { class: "row", style: "margin-top:12px" }, h("button", { class: "small", onclick: async () => {
        if (!(await ask("Rewrite the flashcards from the transcript as it is now? Edited cards for this session are replaced. The overview is not changed.", "Rewrite"))) return;
        act(async () => { await api("/sessions/" + id + "/notes?part=cards", { method: "POST" }); render(); }); } }, "✎ Rewrite flashcards")));
      wrap.append(h("div", { class: "row", style: "margin-top:18px" }, h("h2", { id: "sec-flashcards", style: "margin:0" }, "Flashcards ", isStaff ? pill(s.deck_status) : null),
        user.role === "teacher" ? h("button", { class: "small blue", onclick: () => flashcardEdit(id) }, s.deck_status === "draft" ? "Review & edit deck" : "Edit deck") : null));
      if (isStaff && s.deck_status === "draft" && s.flashcards.length) wrap.append(h("div", { class: "mut" }, "Students cannot see this deck until the teacher publishes it."));
      for (const f of s.flashcards) wrap.append(h("div", { class: "card q" }, h("b", {}, "Q: " + f.question), h("div", {}, "A: " + f.answer)));
    }
    if (isStaff && s.status !== "processing" && !mode) {
      const row = h("div", { class: "row", style: "margin-top:20px" });
      if (user.role === "admin") {
        if (s.has_audio) row.append(h("button", { onclick: () => act(() => downloadAudio(s)) }, "Download raw audio (" + mb(s.raw_bytes) + ")"));
        if (s.hidden) row.append(h("button", { onclick: () => act(async () => { await api("/sessions/" + id + "/restore", { method: "POST" }); render(); }) }, "Restore for teacher"));
        row.append(h("button", { class: "danger", onclick: async () => { if (await ask("PERMANENTLY delete this session and its raw audio? This cannot be undone.")) act(async () => { await api("/sessions/" + id, { method: "DELETE" }); back(); }); } }, "Delete permanently"));
      } else {
        row.append(h("button", { class: "danger", onclick: async () => { if (await ask("Delete this session? It will disappear for you and your students.")) act(async () => { await api("/sessions/" + id, { method: "DELETE" }); back(); }); } }, "Delete session"));
      }
      wrap.append(row);
    }
  }
  render().then(() => {
    if (pendingSeek == null || mode !== "transcript") return;
    const segs = [...document.querySelectorAll(".seg[data-start]")];
    let hit = null; for (const e of segs) if (+e.dataset.start <= pendingSeek) hit = e;
    pendingSeek = null;
    if (hit) { hit.scrollIntoView({ block: "center" }); hit.classList.add("flash"); setTimeout(() => hit.classList.remove("flash"), 2500); }
  });
}

/* ---------- Bisaya spelling: fixed automatically, every change can be undone ---------- */
let reviewMode = false;
const CONF_LEVELS = { strict: [0.8, "Strict"], normal: [0.6, "Normal"], relaxed: [0.4, "Relaxed"] };
let confLevel = "normal";
try { confLevel = localStorage.getItem("boses_conf") || "normal"; } catch (_) {}
const confMin = () => (CONF_LEVELS[confLevel] || CONF_LEVELS.normal)[0];
const normW = w => (w || "").toLowerCase().replace(/[^a-z\u00f1]/g, "");
const flaggedIn = x => (x.words || []).filter(([w, c]) => c < confMin());

/* A transcript line where unsure words are highlighted. Click one to see what it might be. */
function lineNodes(x, s, render) {
  const fl = new Map(flaggedIn(x).map(([w, c]) => [normW(w), c]));
  if (!fl.size) return [x.text];
  const out = []; const re = /[A-Za-z\u00f1\u00d1]+(?:['\-][A-Za-z\u00f1\u00d1]+)*/g; let last = 0, m;
  while ((m = re.exec(x.text))) {
    const c = fl.get(normW(m[0]));
    if (c === undefined) continue;
    if (m.index > last) out.push(x.text.slice(last, m.index));
    out.push(wordSpan(m[0], c, x, s, render));
    last = m.index + m[0].length;
  }
  if (last < x.text.length) out.push(x.text.slice(last));
  return out;
}

function wordSpan(word, conf, x, s, render) {
  const pop = h("span", { class: "wpop hidden" });
  const tag = h("span", { class: "lowc", title: "Not sure about this word (" + Math.round(conf * 100) + "% sure)" }, word);
  let loaded = false;
  const lines = s.segments.filter(q => new RegExp("(^|[^A-Za-z\u00f1])" + word.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "($|[^A-Za-z\u00f1])", "i").test(q.text)).length;
  const every = h("input", { type: "checkbox" });
  const done = (action, rep) => act(async () => {
    await api("/segments/" + x.id + "/word", { method: "POST", json: { word, action, replacement: rep || null, everywhere: every.checked } });
    render();
  });
  const list = h("div", { class: "wopts" }, h("span", { class: "mut" }, "Looking..."));
  const own = h("input", { type: "text", placeholder: "or type the right word", style: "width:100%;margin:6px 0" });
  const aiBtn = h("button", { class: "small", onclick: async () => {
    aiBtn.disabled = true; aiBtn.textContent = "Thinking...";
    try { const r = await api("/segments/" + x.id + "/suggest?ai=true&word=" + encodeURIComponent(word)); fill(r); } catch (_) { list.append(h("div", { class: "mut" }, "The AI is not available.")); }
    aiBtn.textContent = "Ask the AI again"; aiBtn.disabled = false; } }, "Ask the AI (uses the sentences around it)");
  function fill(r) {
    list.replaceChildren();
    if (!r.options.length) list.append(h("div", { class: "mut" }, "No suggestions found."));
    for (const o of r.options) list.append(h("button", { class: "wopt", onclick: () => done("accept", o.text) }, h("b", {}, o.text), h("small", {}, o.source)));
    if (r.note) list.append(h("div", { class: "mut" }, r.note));
  }
  const load = async () => { if (loaded) return; loaded = true; try { fill(await api("/segments/" + x.id + "/suggest?word=" + encodeURIComponent(word))); } catch (_) { list.textContent = "Could not load suggestions."; } };
  pop.append(h("b", { class: "kwt" }, "\u201c" + word + "\u201d"),
    h("span", { class: "kwd" }, "The speech engine was " + Math.round(conf * 100) + "% sure of this word. Check what was said."),
    list, aiBtn, own,
    h("div", { class: "row", style: "gap:6px" },
      h("button", { class: "small primary", onclick: () => own.value.trim() ? done("accept", own.value.trim()) : own.focus() }, "Use my word"),
      h("button", { class: "small", onclick: () => done("keep") }, "It is correct")),
    lines > 1 ? h("label", { class: "mut", style: "display:block;margin-top:8px" }, every, " Apply to all " + lines + " lines") : null,
    h("span", { class: "kwx", onclick: ev => { ev.stopPropagation(); pop.classList.add("hidden"); } }, "[close]"));
  pop.addEventListener("click", ev => ev.stopPropagation());
  const sp = h("span", { class: "kwwrap" }, tag, pop);
  tag.addEventListener("click", ev => {
    ev.stopPropagation();
    document.querySelectorAll(".wpop,.kwpop").forEach(e => e !== pop && e.classList.add("hidden"));
    pop.classList.toggle("hidden"); if (!pop.classList.contains("hidden")) load(); });
  return sp;
}

/* "14 words to check" with Previous / Next, and how strict the flagging is. */
function needsReview(s, render) {
  const n = s.segments.reduce((a, x) => a + flaggedIn(x).length, 0);
  const sel = h("select", { onchange: () => { confLevel = sel.value; try { localStorage.setItem("boses_conf", confLevel); } catch (_) {} render(); } },
    ...Object.entries(CONF_LEVELS).map(([k, v]) => h("option", { value: k, selected: k === confLevel }, v[1])));
  let at = -1;
  const go = d => {
    const all = [...document.querySelectorAll(".lowc")]; if (!all.length) return;
    at = (at + d + all.length) % all.length; const e = all[at];
    e.scrollIntoView({ block: "center" }); e.classList.add("flash"); setTimeout(() => e.classList.remove("flash"), 1500); setTimeout(() => e.click(), 0);   // after this click has finished bubbling
  };
  const hasData = s.segments.some(x => x.words && x.words.length);
  const box = h("div", { class: "card", style: "margin-top:10px;padding:10px 14px;background:#fffbea" });
  if (!hasData) {
    box.append(h("div", { class: "mut" }, "Needs review: this recording was made before word checking existed. Reprocess it to see which words the speech engine was unsure of."));
    return box;
  }
  box.append(h("div", { class: "row" },
    h("b", {}, n ? "\u26A0 " + n + " word" + (n === 1 ? "" : "s") + " to check" : "\u2713 No unsure words left"),
    h("span", { class: "mut" }, "Highlighted in yellow. The AI only suggests; you decide."),
    h("span", { class: "grow" }),
    n ? h("button", { class: "small", onclick: () => go(-1) }, "\u25C0 Previous") : null,
    n ? h("button", { class: "small primary", onclick: () => go(1) }, "Next \u25B6") : null,
    h("span", { class: "mut" }, "Sensitivity"), sel));
  return box;
}

function reviewBanner(s, render) {
  const box = h("div", { class: "card", style: "margin-top:14px;padding:10px 14px;" + (s.reviewed ? "background:#eefbf0" : "background:#fff8e6") });
  if (s.reviewed) {
    box.append(h("div", { class: "row" }, h("b", {}, "\u2713 Transcript confirmed"), h("span", { class: "mut" }, "The overview, keywords and flashcards were made from the checked text."), h("span", { class: "grow" }),
      h("button", { class: "small", onclick: () => { reviewMode = !reviewMode; render(); } }, reviewMode ? "Done editing" : "Edit again")));
  } else {
    box.append(h("b", {}, "Check the transcript before you share it"),
      h("div", { class: "mut", style: "margin:4px 0 8px" }, "Automatic transcription is not perfect, especially for Bisaya and Filipino. Fix wrong words and wrong speakers, then confirm. The overview, keywords and flashcards are rewritten from your checked text."),
      h("div", { class: "row" },
        h("button", { class: "small", onclick: () => { reviewMode = !reviewMode; render(); } }, reviewMode ? "Done editing" : "Review & edit transcript"),
        h("button", { class: "small primary", onclick: async () => {
          const left = s.segments.reduce((a, x) => a + flaggedIn(x).length, 0);
          if (!(await ask((left ? left + " unsure word" + (left === 1 ? " is" : "s are") + " not checked yet. " : "") + "Confirm the transcript? The overview, keywords and flashcards are rewritten from it. Edited flashcards are replaced and the deck goes back to draft.", "Confirm"))) return;
          reviewMode = false;
          act(async () => { await api("/sessions/" + s.id + "/confirm", { method: "POST" }); render(); }); } }, "Confirm transcript & rewrite notes")));
  }
  return box;
}

function segEditor(x) {
  const note = h("span", { class: "mut", style: "margin-left:8px" }, "");
  const save = async (body) => { try { const r = await api("/segments/" + x.id, { method: "PATCH", json: body }); if (body.speaker) x.speaker = r.speaker; if (body.text !== undefined) x.text = r.text; note.textContent = "saved"; } catch (e) { note.textContent = "not saved"; } };
  const sel = h("select", { onchange: () => save({ speaker: sel.value }) }, ...["Teacher", "Student"].map(v => h("option", { value: v, selected: x.speaker === v }, v)));
  const ta = h("textarea", { rows: 2, style: "width:100%;margin-top:4px", onchange: () => save({ text: ta.value }) }, x.text);
  return h("div", { class: "seg " + x.speaker }, h("div", { class: "meta" }, fmt(x.start), sel, note), ta);
}

function whyPanel(s) {
  const box = h("details", { class: "card", style: "margin-top:14px;background:#fafbfc;padding:10px 14px" });
  const body = h("div", { class: "mut", style: "margin-top:8px" }, "Loading...");
  box.append(h("summary", { style: "cursor:pointer" }, h("b", {}, "Why these results?")), body);
  let loaded = false;
  box.addEventListener("toggle", async () => {
    if (!box.open || loaded) return;
    loaded = true;
    try {
      const x = await api("/sessions/" + s.id + "/explain");
      body.replaceChildren(h("div", { class: "mut" }, x.note));
      body.append(h("h3", { style: "margin:12px 0 4px" }, "Keywords"));
      const t = h("table", {}, h("tr", {}, ...["Keyword", "Said", "Parts", "First", "Why"].map(c => h("th", {}, c))));
      for (const k of x.keywords) t.append(h("tr", {}, h("td", {}, k.keyword), h("td", {}, k.times + "x"), h("td", {}, String(k.parts)), h("td", {}, k.first || "-"), h("td", {}, k.why)));
      body.append(t, h("h3", { style: "margin:12px 0 4px" }, "Key sentences"));
      for (const q of x.sentences) body.append(h("div", {}, "- " + q.text, h("div", { class: "mut" }, (q.at ? "at " + q.at + " - " : "") + q.why)));
      body.append(h("h3", { style: "margin:12px 0 4px" }, "Flashcards"));
      for (const c of x.cards) body.append(h("div", { style: "margin-bottom:6px" }, h("b", {}, c.question), " ", c.answer,
        h("div", { class: "mut" }, c.source ? "From" + (c.at ? " " + c.at : "") + ": \u201c" + c.source + "\u201d" : c.why)));
    } catch (e) { body.textContent = "Could not load the explanation."; loaded = false; }
  });
  return box;
}

function spellingPanel(s, rerender) {
  const box = h("div", { class: "card", style: "margin-top:14px;background:#fafbfc;padding:10px 14px" });
  const fixed = s.fixes.filter(f => f.status === "accepted");
  const upd = (f, status, rep) => act(async () => { await api("/fixes/" + f.id, { method: "PATCH", json: { status, replacement: rep || null } }); rerender(); });
  box.append(h("div", { class: "row" }, h("b", {}, "Spelling"), h("span", { class: "mut" }, fixed.length ? fixed.length + " word" + (fixed.length === 1 ? "" : "s") + " fixed automatically" : "Fixed automatically after processing"),
    h("span", { class: "grow" }),
    h("button", { class: "small", onclick: () => act(async () => { await api("/sessions/" + s.id + "/spellcheck", { method: "POST" }); rerender(); }) }, "Fix spelling again")));
  if (fixed.length) {
    const d = h("details", { style: "margin-top:6px" }, h("summary", { class: "mut", style: "cursor:pointer" }, "See what changed"));
    const list = h("div", { style: "max-height:160px;overflow:auto;margin-top:6px" });
    for (const f of fixed) list.append(h("div", { class: "row", style: "padding:2px 0" },
      h("span", {}, f.word + "  \u2192  "), h("b", {}, f.replacement), h("span", { class: "grow" }),
      h("button", { class: "small", onclick: () => upd(f, "ignored") }, "Undo")));
    d.append(list);
    box.append(d);
  }
  return box;
}

async function downloadAudio(s) {
  const blob = await api("/sessions/" + s.id + "/audio", { blob: true });
  const a = h("a", { href: URL.createObjectURL(blob), download: "session_" + s.id + "_" + s.title.replace(/[^\w-]+/g, "_") });
  document.body.append(a); a.click(); a.remove();
}

token = sessionStorage.getItem("boses_token");
if (token) start(); else showLogin();
