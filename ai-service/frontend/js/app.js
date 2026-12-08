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
async function act(fn) { try { await fn(); } catch (e) { alert(e.message); } }

function logout() {
  token = null; user = null; sessionStorage.removeItem("boses_token");
  clearInterval(pollTimer); showLogin();
}
function topbar(label) {
  return h("header", { class: "top" }, h("b", {}, "BOSES"), h("span", { class: "role-pill " + label.toLowerCase() }, label),
    h("span", { class: "grow" }), h("span", { class: "mut" }, user.name), h("button", { onclick: logout }, "Log out"));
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
    } catch (e) { msg.textContent = e.message; }
  };
  pw.addEventListener("keydown", ev => { if (ev.key === "Enter") go(); });
  root.append(h("div", { style: "max-width:400px;margin:70px auto;padding:0 16px" },
    h("div", { style: "font:30px var(--disp);background:var(--sky);border:3px solid var(--ink);box-shadow:4px 4px 0 var(--ink);display:inline-block;padding:4px 18px;transform:rotate(-3deg);margin:0 0 22px 8px" }, "BOSES"),
    h("div", { class: "card" }, h("h2", {}, "Log in"), email, pw, h("button", { class: "primary", onclick: go }, "Log in"), msg,
      h("p", { class: "mut", style: "margin:14px 0 0" }, "New here? ", h("a", { href: "#", onclick: ev => { ev.preventDefault(); showSignup(); } }, "Create an account"))),
    h("p", { class: "mut", style: "margin-top:18px" }, "Classroom speech transcription for Bisaya, Tagalog and English lessons.")));
}

/* ---------- sign up ---------- */
async function showSignup() {
  clear(root);
  let opt = { student: true, teacher: true, teacher_needs_approval: true, password_min: 6 };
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
      if (d.pending) { ok.textContent = d.message; return; }
      token = d.token; user = d.user; sessionStorage.setItem("boses_token", token); start();
    } catch (e) { msg.textContent = e.message; }
  };
  root.append(h("div", { style: "max-width:430px;margin:50px auto;padding:0 16px" },
    h("div", { style: "font:30px var(--disp);background:var(--sky);border:3px solid var(--ink);box-shadow:4px 4px 0 var(--ink);display:inline-block;padding:4px 18px;transform:rotate(-3deg);margin:0 0 22px 8px" }, "BOSES"),
    h("div", { class: "card" }, h("h2", {}, "Create an account"),
      h("label", { class: "mut" }, "I am a"), role, name, email, pw, pw2, note,
      h("label", { style: "display:flex;align-items:flex-start;font-size:14px;margin:6px 0 12px" }, agree,
        h("span", {}, "I agree that my name, email and class recordings and transcripts are processed by BOSES for classroom use under the Data Privacy Act of 2012 (RA 10173).")),
      h("button", { class: "primary", onclick: go }, "Create account"), msg, ok,
      h("p", { class: "mut", style: "margin:14px 0 0" }, "Already have an account? ", h("a", { href: "#", onclick: ev => { ev.preventDefault(); showLogin(); } }, "Log in")))));
}

async function start() {
  if (!user) { try { user = await api("/me"); } catch (_) { return showLogin(); } }
  clear(root);
  if (user.role === "admin") adminApp();
  else {
    main = h("main", {});
    root.append(topbar(user.role === "teacher" ? "Teacher" : "Student"), main);
    user.role === "teacher" ? teacherHome() : studentHome();
  }
}

/* ======================= TEACHER ======================= */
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

async function teacherHome() {
  const name = h("input", { type: "text", placeholder: "Class name, e.g. Database Management - 11 STEM A" });
  const subj = h("input", { type: "text", placeholder: "Subject (optional)" });
  const list = h("div", { class: "grid" }, "Loading...");
  const create = async () => act(async () => {
    await api("/classes", { method: "POST", json: { name: name.value, subject: subj.value } });
    name.value = ""; subj.value = ""; load();
  });
  async function load() {
    try {
      const cs = await api("/classes"); clear(list);
      if (!cs.length) list.append(h("div", { class: "mut" }, "No classes yet. Create your first class above."));
      for (const c of cs) list.append(h("div", { class: "card class-card", onclick: () => teacherClass(c.id) },
        h("h3", {}, c.name), h("div", { class: "mut" }, c.subject || "No subject"),
        h("div", { class: "row", style: "margin-top:8px" }, h("span", { class: "code" + (c.is_open ? "" : " off"), style: "font-size:16px;letter-spacing:3px" }, c.code),
          h("span", { class: "mut" }, c.student_count + " students, " + c.session_count + " sessions"))));
    } catch (e) { clear(list); list.append(h("div", { class: "err" }, e.message)); }
  }
  page(hero("Hello, " + user.name.split(" ")[0], "Teacher home - your classes and recordings"), voiceCard(),
    h("div", { class: "card" }, h("h2", {}, "Create a class"),
      h("div", { class: "row" }, h("div", { class: "grow" }, name), h("div", { class: "grow" }, subj)),
      h("button", { class: "primary", onclick: create }, "Create class and get join code")),
    h("div", {}, h("h2", {}, "Your classes"), list));
  load();
}

async function teacherClass(cid) {
  let c;
  try { c = await api("/classes/" + cid); } catch (e) { alert(e.message); return teacherHome(); }
  const back = () => teacherClass(cid);
  const codeBox = h("span", { class: "code" + (c.is_open ? "" : " off") }, c.code);
  const info = h("div", { class: "card" },
    h("div", { class: "row" }, h("button", { onclick: teacherHome }, "< All classes")),
    h("h2", { style: "margin-top:12px" }, c.name), h("div", { class: "mut" }, c.subject || ""),
    h("p", { class: "mut", style: "margin:12px 0 6px" }, "Students enter this code to join your class:"),
    h("div", { class: "row" }, codeBox,
      h("button", { class: "small", onclick: () => navigator.clipboard && navigator.clipboard.writeText(c.code) }, "Copy"),
      h("button", { class: "small", onclick: () => act(async () => { await api("/classes/" + cid, { method: "PATCH", json: { is_open: !c.is_open } }); back(); }) }, c.is_open ? "Close joining" : "Open joining"),
      h("button", { class: "small", onclick: () => { if (confirm("Make a new code? The old code will stop working.")) act(async () => { await api("/classes/" + cid, { method: "PATCH", json: { regenerate_code: true } }); back(); }); } }, "New code")));

  const sess = h("div", { class: "card" }, h("h2", {}, "Sessions"));
  if (!c.sessions.length) sess.append(h("div", { class: "mut" }, "No recordings yet."));
  else {
    const t = h("table", {}, h("tr", {}, h("th", {}, "Title"), h("th", {}, "Date"), h("th", {}, "Length"), h("th", {}, "Status")));
    for (const s of c.sessions) t.append(h("tr", { class: "click", onclick: () => showSession(s.id, back) },
      h("td", {}, s.title), h("td", { class: "mut" }, when(s.created_at)), h("td", {}, s.duration_sec ? fmt(s.duration_sec) : "-"), h("td", {}, badge(s.status))));
    sess.append(t);
  }
  const stu = h("div", { class: "card" }, h("h2", {}, "Students (" + c.students.length + ")"));
  if (!c.students.length) stu.append(h("div", { class: "mut" }, "Nobody has joined yet. Share the code above."));
  for (const s of c.students) stu.append(h("div", { class: "row", style: "padding:4px 0" }, h("span", { class: "grow" }, s.name, " ", h("span", { class: "mut" }, s.email)),
    h("button", { class: "small danger", onclick: () => { if (confirm("Remove " + s.name + " from this class?")) act(async () => { await api("/classes/" + cid + "/students/" + s.id, { method: "DELETE" }); back(); }); } }, "Remove")));
  page(info, recorderCard(cid, id => showSession(id, back)), sess, stu);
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

/* ======================= STUDENT ======================= */
async function studentHome() {
  const code = h("input", { type: "text", placeholder: "Class code, e.g. 7K3M9P", maxlength: "12", style: "text-transform:uppercase;letter-spacing:3px;font-weight:600" });
  const msg = h("div", { class: "mut" });
  const list = h("div", { class: "grid" }, "Loading...");
  const join = async () => {
    msg.className = "mut"; msg.textContent = "";
    try { const c = await api("/classes/join", { method: "POST", json: { code: code.value } }); code.value = ""; msg.className = "ok"; msg.textContent = "Joined " + c.name; load(); }
    catch (e) { msg.className = "err"; msg.textContent = e.message; }
  };
  code.addEventListener("keydown", ev => { if (ev.key === "Enter") join(); });
  async function load() {
    try {
      const cs = await api("/classes"); clear(list);
      if (!cs.length) list.append(h("div", { class: "mut" }, "You have not joined a class yet. Ask your teacher for the class code."));
      for (const c of cs) list.append(h("div", { class: "card class-card", onclick: () => studentClass(c.id) },
        h("h3", {}, c.name), h("div", { class: "mut" }, c.subject || ""), h("div", { class: "mut" }, "Teacher: " + c.teacher_name),
        h("div", { style: "margin-top:6px" }, c.session_count + " lesson(s) available")));
    } catch (e) { clear(list); list.append(h("div", { class: "err" }, e.message)); }
  }
  page(hero("Hello, " + user.name.split(" ")[0], "Student home - join a class with the code from your teacher"), h("div", { class: "card" }, h("h2", {}, "Join a class"), h("div", { class: "row" }, h("div", { class: "grow" }, code), h("button", { class: "primary", onclick: join, style: "margin-bottom:10px" }, "Join")), msg),
    h("div", {}, h("h2", {}, "My classes"), list));
  load();
}

async function studentClass(cid) {
  let c;
  try { c = await api("/classes/" + cid); } catch (e) { alert(e.message); return studentHome(); }
  const back = () => studentClass(cid);
  const box = h("div", { class: "card" }, h("div", { class: "row" }, h("button", { onclick: studentHome }, "< My classes"),
      h("span", { class: "grow" }), h("button", { class: "small danger", onclick: () => { if (confirm("Leave this class?")) act(async () => { await api("/classes/" + cid + "/leave", { method: "POST" }); studentHome(); }); } }, "Leave class")),
    h("h2", { style: "margin-top:12px" }, c.name), h("div", { class: "mut" }, (c.subject || "") + " - Teacher: " + c.teacher_name));
  if (!c.sessions.length) box.append(h("p", { class: "mut" }, "No lessons are available yet."));
  else {
    const t = h("table", {}, h("tr", {}, h("th", {}, "Lesson"), h("th", {}, "Date"), h("th", {}, "Length")));
    for (const s of c.sessions) t.append(h("tr", { class: "click", onclick: () => showSession(s.id, back) }, h("td", {}, s.title), h("td", { class: "mut" }, when(s.created_at)), h("td", {}, fmt(s.duration_sec))));
    box.append(t);
  }
  page(box);
}

/* ======================= SESSION DETAIL (all roles) ======================= */
async function showSession(id, back) {
  const wrap = h("div", { class: "card" }, "Loading...");
  page(h("div", {}, h("button", { onclick: back }, "< Back")), wrap);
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
      wrap.append(h("p", {}, h("button", { class: "primary", onclick: () => act(async () => { await api("/sessions/" + id + "/process", { method: "POST" }); render(); }) },
        s.status === "failed" ? "Retry processing" : "Process this recording")));
    }
    if (s.status === "processing") {
      wrap.append(h("p", { class: "mut" }, "Processing... this page updates by itself. Long classes can take several minutes."));
      clearInterval(pollTimer); pollTimer = setInterval(render, 4000);
    } else clearInterval(pollTimer);
    if (s.status === "completed") {
      wrap.append(h("h2", { style: "margin-top:16px" }, "Transcript ", s.transcript_hidden ? null : s.segments.some(x => x.speaker !== "Unlabeled") ? null : h("span", { class: "badge ph" }, "no speaker labels (teacher voice profile needed)")));
      const t = h("div", {});
      for (const x of s.segments) t.append(h("div", { class: "seg " + x.speaker }, h("div", { class: "meta" }, fmt(x.start), h("span", { class: "who" }, x.speaker)), h("div", {}, x.text)));
      wrap.append(s.transcript_hidden ? h("div", { class: "mut" }, "Your teacher shares the summary, keywords and flashcards. The full transcript is for the teacher only.") : s.segments.length ? t : h("div", { class: "mut" }, "No speech detected."));
      if (s.corrections) wrap.append(h("div", { class: "mut", style: "margin-top:6px" }, s.corrections + " word(s) corrected by the teacher."));
      if (isStaff) wrap.append(spellingPanel(s, render));
      for (const sm of s.summaries) {
        wrap.append(h("h2", { style: "margin-top:18px" }, (sm.type === "extractive" ? "Key sentences" : "Overview"), sm.placeholder ? h("span", { class: "badge ph" }, "placeholder") : null));
        for (const line of sm.content.split("\n").filter(Boolean)) wrap.append(h("div", {}, "- " + line));
      }
      wrap.append(h("h2", { style: "margin-top:18px" }, "Keywords ", s.keywords.some(k => k.placeholder) ? h("span", { class: "badge ph" }, "placeholder") : null),
        h("div", { class: "row" }, s.keywords.map(k => h("span", { class: "badge" }, k.keyword))));
      wrap.append(h("h2", { style: "margin-top:18px" }, "Flashcards ", h("span", { class: "badge ph" }, "placeholder")));
      for (const f of s.flashcards) wrap.append(h("div", { class: "card q" }, h("b", {}, "Q: " + f.question), h("div", {}, "A: " + f.answer)));
    }
    if (isStaff && s.status !== "processing") {
      const row = h("div", { class: "row", style: "margin-top:20px" });
      if (user.role === "admin") {
        if (s.has_audio) row.append(h("button", { onclick: () => act(() => downloadAudio(s)) }, "Download raw audio (" + mb(s.raw_bytes) + ")"));
        if (s.hidden) row.append(h("button", { onclick: () => act(async () => { await api("/sessions/" + id + "/restore", { method: "POST" }); render(); }) }, "Restore for teacher"));
        row.append(h("button", { class: "danger", onclick: () => { if (confirm("PERMANENTLY delete this session and its raw audio? This cannot be undone.")) act(async () => { await api("/sessions/" + id, { method: "DELETE" }); back(); }); } }, "Delete permanently"));
      } else {
        row.append(h("button", { class: "danger", onclick: () => { if (confirm("Delete this session? It will disappear for you and your students.")) act(async () => { await api("/sessions/" + id, { method: "DELETE" }); back(); }); } }, "Delete session"));
      }
      wrap.append(row);
    }
  }
  render();
}

/* ---------- Bisaya spelling suggestions (teacher approves each change) ---------- */
function spellingPanel(s, rerender) {
  const box = h("div", { class: "card", style: "margin-top:14px;background:#fafbfc" });
  box.append(h("div", { class: "row" }, h("b", {}, "Bisaya spelling check"), h("span", { class: "grow" }),
    h("button", { onclick: () => act(async () => { await api("/sessions/" + s.id + "/spellcheck", { method: "POST" }); rerender(); }) }, s.fixes.length ? "Check again" : "Check spelling")));
  box.append(h("p", { class: "mut", style: "margin:6px 0" }, "Words not found in the Cebuano dictionary. English, Tagalog and names are often flagged too: ignore those. Nothing changes unless you accept it."));
  const upd = (f, status, rep) => act(async () => { await api("/fixes/" + f.id, { method: "PATCH", json: { status, replacement: rep || null } }); rerender(); });
  const pending = s.fixes.filter(f => f.status === "pending"), done = s.fixes.filter(f => f.status !== "pending");
  if (!s.fixes.length) box.append(h("div", { class: "mut" }, "Not checked yet."));
  for (const f of pending) {
    const input = h("input", { placeholder: "type a replacement", style: "width:160px;margin:0" });
    box.append(h("div", { class: "row", style: "padding:6px 0;border-top:1px solid #eef0f3" },
      h("b", { style: "min-width:110px" }, f.word), h("span", { class: "mut" }, "use:"),
      f.suggestions.map(x => h("button", { onclick: () => upd(f, "accepted", x) }, x)),
      input, h("button", { onclick: () => upd(f, "accepted", input.value) }, "Accept"),
      h("button", { onclick: () => upd(f, "ignored") }, "Ignore")));
  }
  if (done.length) {
    box.append(h("div", { class: "mut", style: "margin-top:8px" }, "Reviewed"));
    for (const f of done) box.append(h("div", { class: "row", style: "padding:3px 0" },
      h("span", {}, f.status === "accepted" ? f.word + "  ->  " + f.replacement : f.word + "  (ignored)"),
      h("button", { onclick: () => upd(f, "pending") }, "Undo")));
  }
  return box;
}

async function downloadAudio(s) {
  const blob = await api("/sessions/" + s.id + "/audio", { blob: true });
  const a = h("a", { href: URL.createObjectURL(blob), download: "session_" + s.id + "_" + s.title.replace(/[^\w-]+/g, "_") });
  document.body.append(a); a.click(); a.remove();
}

/* ======================= ADMIN (own layout) ======================= */
function adminApp() {
  const nav = h("div", { class: "sidebar" }, h("div", { class: "brand" }, "BOSES"), h("div", { class: "sub" }, "Administrator console"));
  main = h("div", { class: "admin-main" });
  const pages = [["Overview", adminOverview], ["Users", adminUsers], ["Classes", adminClasses], ["Sessions and audio", adminSessions]];
  const btns = [];
  pages.forEach(([label, fn]) => {
    const b = h("button", { onclick: () => { btns.forEach(x => x.classList.remove("on")); b.classList.add("on"); fn(); } }, label);
    btns.push(b); nav.append(b);
  });
  nav.append(h("div", { class: "foot" }, user.name, h("br"), h("button", { class: "small", style: "margin-top:8px", onclick: logout }, "Log out")));
  root.append(h("div", { class: "admin" }, nav, main));
  btns[0].classList.add("on"); adminOverview();
}

async function adminOverview() {
  page(h("h2", {}, "Overview"), h("div", { class: "mut" }, "Loading..."));
  try {
    const s = await api("/admin/stats");
    const st = (label, v) => h("div", { class: "stat" }, h("b", {}, v), h("span", { class: "mut" }, label));
    const u = s.users, se = s.sessions;
    page(h("h2", {}, "Overview"),
      h("div", { class: "stats" }, st("Teachers", u.teacher || 0), st("Teachers waiting for approval", s.inactive_teachers || 0), st("Students", u.student || 0), st("Admins", u.admin || 0), st("Classes", s.classes), st("Enrollments", s.enrollments)),
      h("div", { class: "stats" }, st("Recorded (waiting)", se.recorded || 0), st("Processing", se.processing || 0), st("Completed", se.completed || 0), st("Failed", se.failed || 0), st("Hidden by teachers", s.hidden_sessions)),
      h("div", { class: "card" }, h("h3", {}, "Raw audio kept on the server"), h("div", {}, mb(s.raw_audio_bytes)),
        h("div", { class: "mut" }, "Only administrators can download raw audio. When a teacher deletes a session it is only hidden and the audio stays here until you delete it permanently.")));
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

async function adminUsers() {
  const name = h("input", { type: "text", placeholder: "Full name" });
  const email = h("input", { type: "email", placeholder: "Email" });
  const pw = h("input", { type: "password", placeholder: "Password (6+ characters)" });
  const role = h("select", {}, h("option", { value: "teacher" }, "Teacher"), h("option", { value: "student" }, "Student"), h("option", { value: "admin" }, "Admin"));
  const body = h("div", { class: "card" }, "Loading...");
  async function load() {
    try {
      const us = await api("/admin/users"); clear(body);
      const t = h("table", {}, h("tr", {}, h("th", {}, "Name"), h("th", {}, "Email"), h("th", {}, "Role"), h("th", {}, "Status"), h("th", {}, "Actions")));
      for (const u of us) {
        const sel = h("select", { style: "margin:0;width:auto", onchange: () => act(async () => { await api("/admin/users/" + u.id, { method: "PATCH", json: { role: sel.value } }); load(); }) },
          ["teacher", "student", "admin"].map(r => h("option", { value: r, selected: r === u.role }, r)));
        t.append(h("tr", {}, h("td", {}, u.name), h("td", { class: "mut" }, u.email), h("td", {}, sel),
          h("td", {}, u.is_active ? h("span", { class: "ok" }, "active") : h("span", { class: "err" }, "inactive")),
          h("td", {}, h("div", { class: "row" },
            h("button", { class: "small", onclick: () => act(async () => { await api("/admin/users/" + u.id, { method: "PATCH", json: { is_active: !u.is_active } }); load(); }) }, u.is_active ? "Disable" : "Enable"),
            h("button", { class: "small", onclick: () => { const p = prompt("New password for " + u.name + " (6+ characters):"); if (p) act(async () => { await api("/admin/users/" + u.id, { method: "PATCH", json: { password: p } }); alert("Password changed."); }); } }, "Reset password"),
            h("button", { class: "small danger", onclick: () => { if (confirm("Delete " + u.name + "?")) act(async () => { await api("/admin/users/" + u.id, { method: "DELETE" }); load(); }); } }, "Delete")))));
      }
      body.append(t);
    } catch (e) { clear(body); body.append(h("div", { class: "err" }, e.message)); }
  }
  page(h("h2", {}, "Users"),
    h("div", { class: "card" }, h("h3", {}, "Add a user"), h("div", { class: "row" }, h("div", { class: "grow" }, name), h("div", { class: "grow" }, email)),
      h("div", { class: "row" }, h("div", { class: "grow" }, pw), h("div", { class: "grow" }, role)),
      h("button", { class: "primary", onclick: () => act(async () => { await api("/admin/users", { method: "POST", json: { name: name.value, email: email.value, password: pw.value, role: role.value } }); name.value = email.value = pw.value = ""; load(); }) }, "Create user")),
    body);
  load();
}

async function adminClasses() {
  const body = h("div", { class: "card" }, "Loading...");
  async function load() {
    try {
      const cs = await api("/classes"); clear(body);
      if (!cs.length) { body.append(h("div", { class: "mut" }, "No classes yet.")); return; }
      const t = h("table", {}, h("tr", {}, h("th", {}, "Class"), h("th", {}, "Teacher"), h("th", {}, "Code"), h("th", {}, "Students"), h("th", {}, "Sessions"), h("th", {}, "")));
      for (const c of cs) t.append(h("tr", {}, h("td", {}, c.name, h("div", { class: "mut" }, c.subject || "")), h("td", {}, c.teacher_name),
        h("td", {}, h("span", { class: "code" + (c.is_open ? "" : " off"), style: "font-size:14px;letter-spacing:2px" }, c.code)), h("td", {}, c.student_count), h("td", {}, c.session_count),
        h("td", {}, h("div", { class: "row" },
          h("button", { class: "small", onclick: () => act(async () => { await api("/classes/" + c.id, { method: "PATCH", json: { is_open: !c.is_open } }); load(); }) }, c.is_open ? "Close code" : "Open code"),
          h("button", { class: "small danger", onclick: () => { if (confirm("Delete class '" + c.name + "' with ALL its sessions and raw audio? This cannot be undone.")) act(async () => { await api("/classes/" + c.id + "?force=true", { method: "DELETE" }); load(); }); } }, "Delete")))));
      body.append(t);
    } catch (e) { clear(body); body.append(h("div", { class: "err" }, e.message)); }
  }
  page(h("h2", {}, "Classes"), body); load();
}

async function adminSessions() {
  const body = h("div", { class: "card" }, "Loading...");
  const back = adminSessions;
  async function load() {
    try {
      const ss = await api("/admin/sessions"); clear(body);
      if (!ss.length) { body.append(h("div", { class: "mut" }, "No sessions yet.")); return; }
      const t = h("table", {}, h("tr", {}, h("th", {}, "Session"), h("th", {}, "Class / teacher"), h("th", {}, "Status"), h("th", {}, "Raw audio"), h("th", {}, "")));
      for (const s of ss) t.append(h("tr", {}, h("td", {}, s.title, h("div", { class: "mut" }, when(s.created_at))),
        h("td", {}, s.class_name, h("div", { class: "mut" }, s.teacher_name)),
        h("td", {}, badge(s.status), s.hidden ? h("span", { class: "badge ph" }, "hidden") : null),
        h("td", {}, s.has_audio ? mb(s.raw_bytes) : "-"),
        h("td", {}, h("div", { class: "row" }, h("button", { class: "small", onclick: () => showSession(s.id, back) }, "Open"),
          s.has_audio ? h("button", { class: "small", onclick: () => act(() => downloadAudio(s)) }, "Download audio") : null))));
      body.append(t);
    } catch (e) { clear(body); body.append(h("div", { class: "err" }, e.message)); }
  }
  page(h("h2", {}, "Sessions and raw audio"), body); load();
}

token = sessionStorage.getItem("boses_token");
if (token) start(); else showLogin();
