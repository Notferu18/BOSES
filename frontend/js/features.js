"use strict";
/* Flashcards (teacher overview/edit, student review), signed consent PDFs, Language Analytics.
   Loaded after app.js: it uses the helpers defined there (h, api, page, act, user, go, ...). */

const PCT_COLORS = { ceb: "var(--navy)", fil: "var(--gold)", eng: "var(--sky)" };
const PCT_NAMES = { ceb: "Bisaya", fil: "Filipino", eng: "English" };
const dshort = iso => new Date(iso).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
function pill(status) { return h("span", { class: "pill " + status }, status === "published" ? "Published" : "Draft — pending review"); }

/* ---------------- leaderboard (shared by teacher overview and student review) ---------------- */
function leaderboardBox(classes, initialId, onClass) {
  let period = "all", cid = initialId || (classes[0] && classes[0].id);
  const box = h("div", { class: "lb" }), body = h("div", {});
  let token = 0;
  async function draw() {
    const my = ++token;
    if (!cid) { clear(body); body.append(h("div", { class: "lbrow mut" }, "No class yet.")); return; }
    let d; try { d = await api("/flashcards/leaderboard?classroom_id=" + cid + "&period=" + period); } catch (e) { clear(body); body.append(h("div", { class: "lbrow err" }, e.message)); return; }
    if (my !== token) return;            // a newer request is already drawing
    clear(body);
    if (!d.rows.length) body.append(h("div", { class: "lbrow mut" }, "No students have joined this class yet."));
    for (const r of d.rows) {
      const pct = r.total ? Math.round(100 * r.completed / r.total) : 0, medal = ["🥇", "🥈", "🥉"][r.rank - 1];
      body.append(h("div", { class: "lbrow" + (r.is_me ? " me" : "") },
        h("div", { class: "lbtop" }, h("span", { class: "rank" }, medal || "#" + r.rank),
          h("div", { class: "grow" }, h("b", {}, r.name), r.is_me ? h("span", { class: "you" }, "YOU") : null,
            h("div", { class: "mut" }, r.streak > 0 ? r.streak + "-day streak 🔥" : "No active streak")),
          h("b", { class: "cnt" }, r.completed)),
        h("div", { class: "bar" }, h("i", { style: "width:" + pct + "%" })),
        h("div", { class: "mut right" }, r.completed + "/" + r.total + " cards · " + pct + "%")));
    }
    body.append(h("div", { class: "lbfoot" }, d.rows.length + " student(s) enrolled · " + d.total_cards + " published card(s)"));
  }
  const tabs = h("div", { class: "lbtabs" }, [["7d", "7 days"], ["30d", "30 days"], ["all", "All time"]].map(([k, l]) =>
    h("button", { class: k === period ? "on" : "", onclick: ev => { period = k; tabs.querySelectorAll("button").forEach(b => b.classList.remove("on")); ev.target.classList.add("on"); draw(); } }, l)));
  const sel = classes.length > 1 ? h("select", { onchange: ev => { cid = +ev.target.value; if (onClass) onClass(cid); draw(); } }, classes.map(c => h("option", { value: c.id, selected: c.id === cid }, c.name))) : null;
  box.append(...[h("div", { class: "lbhead" }, h("b", {}, "Flashcard Leaderboard"), h("div", { class: "lbsub" }, "Cards opened · ranked")), sel ? h("div", { class: "lbsel" }, sel) : null, tabs, body].filter(Boolean));
  draw();
  return { node: box, setClass: id => { cid = id; draw(); } };
}

/* ---------------- teacher: deck list ---------------- */
async function flashcardsTeacher() {
  page(hero("Flashcard Decks", "Check each deck, then publish it so students can study"), h("div", { class: "card" }, "Loading..."));
  try {
    const [decks, classes] = await Promise.all([api("/flashcards/decks"), api("/classes")]);
    const list = h("div", { class: "decks" });
    if (!decks.length) list.append(h("div", { class: "card" }, empty("No processed sessions yet. Record and process a class first.")));
    for (const d of decks) list.append(h("div", { class: "deck" },
      h("div", { class: "grow" }, h("b", {}, d.title), h("div", { class: "mut up" }, d.class_name + " · Generated " + dshort(d.created_at))),
      h("div", { class: "cc" }, h("b", {}, d.card_count), h("span", {}, "cards")), pill(d.status),
      h("button", { class: d.status === "draft" ? "gold" : "", onclick: () => flashcardEdit(d.session_id) }, d.status === "draft" ? "Review & Edit" : "Edit")));
    const legend = h("div", { class: "row legend" }, pill("published"), h("span", { class: "mut" }, "= visible to students"), pill("draft"), h("span", { class: "mut" }, "= pending review"));
    page(hero("Flashcard Decks", classes.map(c => c.name).join(" · ") || "No class yet"), legend,
      h("div", { class: "fcgrid" }, list, leaderboardBox(classes).node));
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

/* ---------------- teacher: edit one deck ---------------- */
async function flashcardEdit(sid) {
  page(h("div", { class: "card" }, "Loading..."));
  let d; try { d = await api("/sessions/" + sid + "/flashcards"); } catch (e) { page(h("div", { class: "err" }, e.message)); return; }
  let cards = d.cards.map(c => ({ id: c.id, question: c.question, answer: c.answer, placeholder: c.placeholder })), status = d.status, dirty = false;
  const msg = h("span", {}), rows = h("div", {}), chip = h("span", {}), pubBtn = h("button", { class: "primary" }, "");
  const setDirty = v => { dirty = v; save.disabled = !v; };
  const save = h("button", { class: "gold", disabled: true, onclick: () => commit(status) }, "Save changes");
  function paint() {
    clear(chip); chip.append(pill(status)); pubBtn.textContent = status === "published" ? "Unpublish (back to draft)" : "Publish to students";
    clear(rows);
    cards.forEach((c, i) => {
      const q = h("textarea", { rows: "2", maxlength: "400", oninput: ev => { c.question = ev.target.value; setDirty(true); } }), a = h("textarea", { rows: "3", maxlength: "1500", oninput: ev => { c.answer = ev.target.value; setDirty(true); } });
      q.value = c.question; a.value = c.answer;
      rows.append(h("div", { class: "ecard" },
        h("div", { class: "ehead" }, h("b", {}, "Card " + (i + 1)), c.placeholder ? h("span", { class: "badge ph" }, "auto-generated") : null, h("span", { class: "grow" }),
          c.id ? h("button", { class: "small", title: "Pick another sentence from the transcript", onclick: () => act(async () => {
            if (dirty) { toast("Save your changes first, then regenerate.", "err"); return; }
            await api("/flashcards/" + c.id + "/regen", { method: "POST" }); flashcardEdit(sid); }) }, "↺ Regen") : null,
          h("button", { class: "small danger", onclick: () => { cards.splice(i, 1); setDirty(true); paint(); } }, "✕ Delete")),
        h("label", { class: "lab" }, "Question"), q, h("label", { class: "lab" }, "Answer"), a));
    });
    rows.append(h("button", { class: "addcard", onclick: () => { cards.push({ id: null, question: "", answer: "" }); setDirty(true); paint(); rows.querySelectorAll("textarea")[cards.length * 2 - 2].focus(); } }, "+ Add card"));
  }
  async function commit(next) {
    msg.className = ""; msg.textContent = "";
    try {
      const r = await api("/sessions/" + sid + "/flashcards", { method: "PUT", json: { cards: cards.map(c => ({ id: c.id, question: c.question, answer: c.answer })), status: next } });
      cards = r.cards.map(c => ({ id: c.id, question: c.question, answer: c.answer, placeholder: c.placeholder })); status = r.status; setDirty(false); paint();
      msg.className = "ok"; msg.textContent = status === "published" ? "Saved. Students can now study this deck ✓" : "Saved ✓";
    } catch (e) { msg.className = "err"; msg.textContent = e.message; }
  }
  pubBtn.onclick = async () => { if (status === "draft" && cards.some(c => c.placeholder) && !(await ask("Some cards were auto-generated by a placeholder tool and may be low quality. Publish anyway?", "Publish"))) return; commit(status === "published" ? "draft" : "published"); };
  page(h("div", {}, h("button", { onclick: async () => { if (!dirty || await ask("Leave without saving your changes?", "Leave")) go("flashcards"); } }, "< All decks")),
    h("div", { class: "hero row", style: "justify-content:space-between" }, h("div", {}, h("h1", {}, d.title), h("p", {}, d.class_name + " · " + cards.length + " cards · " + dshort(d.created_at))), chip),
    h("div", { class: "row" }, save, pubBtn, msg), rows);
  paint();
}

/* ---------------- student: study ---------------- */
async function flashcardsStudent() {
  page(hero("Flashcards", "Flip the card to see the answer"), h("div", { class: "card" }, "Loading..."));
  try {
    const [decks, classes] = await Promise.all([api("/flashcards/decks"), api("/classes")]);
    if (!decks.length) { page(hero("Flashcards", "Study cards from your lessons"), h("div", { class: "card" }, empty("No flashcards have been published yet. Your teacher checks each deck before sharing it."))); return; }
    let active = decks[0], order = [], idx = 0, flipped = false;
    const folders = h("div", { class: "folders" }), panel = h("div", { class: "fcpanel" });
    const lb = leaderboardBox(classes.filter(c => decks.some(d => d.classroom_id === c.id)), active.classroom_id, null);
    function pick(d) { active = d; order = d.cards.map((_, i) => i); idx = 0; flipped = false; lb.setClass(d.classroom_id); draw(); }
    function draw() {
      clear(folders);
      for (const d of decks) folders.append(h("button", { class: "folder" + (d === active ? " on" : ""), onclick: () => pick(d) },
        h("span", { class: "mut" }, "⬡ " + dshort(d.created_at)), h("b", {}, d.title), h("span", { class: "mut" }, d.cards.length + " cards")));
      clear(panel);
      const card = active.cards[order[idx]], n = order.length;
      const inner = h("div", { class: "card-inner" + (flipped ? " flipped" : "") },
        h("div", { class: "card-face front" }, h("span", { class: "tag" }, "Question"), h("p", {}, card.question), h("span", { class: "tap" }, "TAP TO FLIP")),
        h("div", { class: "card-face card-back" }, h("span", { class: "tag" }, "Answer"), h("p", {}, card.answer)));
      const scene = h("div", { class: "card-scene", onclick: () => {
        flipped = !flipped; inner.classList.toggle("flipped", flipped);
        if (flipped && !card.seen) { card.seen = true; api("/flashcards/" + card.id + "/seen", { method: "POST" }).then(() => lb.setClass(active.classroom_id)).catch(() => {}); drawSquares(); }
      } }, inner);
      const squares = h("div", { class: "squares" });
      function drawSquares() { clear(squares); order.forEach((ci, i) => squares.append(h("i", { class: (active.cards[ci].seen ? "seen " : "") + (i === idx ? "cur" : ""), title: "Card " + (i + 1), onclick: () => { idx = i; flipped = false; draw(); } }))); }
      drawSquares();
      const go2 = k => { idx = Math.max(0, Math.min(n - 1, idx + k)); flipped = false; draw(); };
      panel.append(h("div", { class: "row", style: "justify-content:space-between" }, h("div", {}, h("h2", { style: "margin:0" }, active.title), h("div", { class: "mut up" }, active.class_name + " · " + dshort(active.created_at))),
        h("b", { class: "navy" }, "Card " + (idx + 1) + " of " + n)), scene, squares,
        h("div", { class: "row nav" }, h("button", { class: "grow", disabled: idx === 0, onclick: () => go2(-1) }, "‹ Previous"),
          h("button", { class: "lime", onclick: () => { for (let i = order.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [order[i], order[j]] = [order[j], order[i]]; } idx = 0; flipped = false; draw(); } }, "⇄ Shuffle"),
          h("button", { class: "grow primary", disabled: idx === n - 1, onclick: () => go2(1) }, "Next ›")));
    }
    page(h("div", { class: "fcstudent" }, h("div", { class: "grow" }, folders, panel), lb.node));
    pick(decks[0]);
  } catch (e) { page(h("div", { class: "err" }, e.message)); }
}

/* ---------------- consent forms (shown on the Data & Privacy page) ---------------- */
const CONSENT_INFO = {
  principal: ["School Principal Consent", "Institutional authorization from the school principal permitting BOSES deployment within the school premises. Required before any recording session can commence."],
  teacher: ["Teacher Consent", "Individual teacher authorization agreeing to have classroom sessions captured, processed, and stored under the terms of the BOSES Data Privacy Agreement."],
  parent: ["Parent / Guardian Consent (Minors)", "Written consent from parents or guardians of student participants under 18 years of age. Mandatory under RA 10173 and the DepEd Child Protection Policy."],
  student: ["Student Data Acknowledgment", "Acknowledgment form signed by the student confirming they understand that their speech may be captured and used for learning analytics."]
};
async function viewPdf(f) { const b = await api("/consents/" + f.id + "/file", { blob: true }); window.open(URL.createObjectURL(new Blob([b], { type: "application/pdf" })), "_blank"); }
function uploadControl(kind, extra, done) {
  const file = h("input", { type: "file", accept: "application/pdf,.pdf", class: "hidden" });
  const btn = (txt, cls) => h("button", { class: cls || "blue", onclick: () => file.click() }, txt);
  file.onchange = () => act(async () => {
    if (!file.files[0]) return;
    const fd = new FormData(); fd.append("kind", kind); fd.append("file", file.files[0]);
    for (const [k, v] of Object.entries(extra ? extra() : {})) fd.append(k, v);
    await api("/consents", { method: "POST", body: fd }); file.value = ""; done();
  });
  return { file, btn };
}
async function consentSection() {
  const box = h("div", { class: "consent" }, h("h2", { style: "margin:24px 0 4px" }, "Signed Consent Documentation"), h("div", { class: "mut" }, "Loading..."));
  async function load() {
    let d; try { d = await api("/consents"); } catch (e) { clear(box); box.append(h("div", { class: "err" }, e.message)); return; }
    clear(box);
    box.append(h("h2", { style: "margin:24px 0 4px" }, "Signed Consent Documentation"),
      h("p", { class: "mut", style: "margin:0 0 12px" }, "Upload scanned or exported signed forms as PDF (max 10 MB). Files stay on the BOSES server and are visible only to you and administrators."));
    const mine = k => d.forms.filter(f => f.kind === k);
    for (const kind of d.can_upload) {
      const [title, desc] = CONSENT_INFO[kind], list = mine(kind);
      const slot = h("div", { class: "slot" }, h("div", { class: "row" }, h("b", {}, title), h("span", { class: "pill " + (list.length ? "published" : "draft") }, list.length ? "On file" : "Missing")), h("p", { class: "mut", style: "margin:6px 0 10px" }, desc));
      if (kind === "parent") {
        let classes = []; try { classes = await api("/classes"); } catch (_) {}
        const sel = h("select", {}, classes.map(c => h("option", { value: c.id }, c.name))), label = h("input", { type: "text", placeholder: "Whose form is this? e.g. student name" });
        const up = uploadControl("parent", () => ({ classroom_id: sel.value, label: label.value }), load);
        if (!classes.length) slot.append(h("div", { class: "mut" }, "Create a class first."));
        else slot.append(h("div", { class: "row" }, h("div", { class: "grow" }, sel), h("div", { class: "grow" }, label)), h("div", { class: "drop" }, h("span", { class: "mut" }, "Upload signed form (PDF)"), up.btn("⬆ Upload"), up.file));
      } else {
        const up = uploadControl(kind, null, load);
        slot.append(h("div", { class: "drop" + (list.length ? " ok" : "") }, list.length ? h("span", {}, h("span", { class: "tagpdf" }, "PDF ✓"), " ", list[0].file_name, " ", h("span", { class: "mut" }, "(" + mb(list[0].size) + ", " + dshort(list[0].uploaded_at) + ")")) : h("span", { class: "mut" }, "Upload signed form (PDF)"),
          h("span", { class: "row" }, list.length ? h("button", { class: "small", onclick: () => act(() => viewPdf(list[0])) }, "View") : null, up.btn(list.length ? "Replace" : "⬆ Upload", list.length ? "small" : "blue"), up.file)));
      }
      if (kind === "parent") for (const f of mine("parent")) slot.append(h("div", { class: "drop ok" }, h("span", {}, h("span", { class: "tagpdf" }, "PDF ✓"), " ", f.label, h("span", { class: "mut" }, " · " + (f.class_name || "") + " · " + dshort(f.uploaded_at))),
        h("span", { class: "row" }, h("button", { class: "small", onclick: () => act(() => viewPdf(f)) }, "View"), h("button", { class: "small danger", onclick: async () => { if (await ask("Remove this form?")) act(async () => { await api("/consents/" + f.id, { method: "DELETE" }); load(); }); } }, "Remove"))));
      else if (list.length) slot.append(h("div", { style: "margin-top:6px" }, h("button", { class: "small danger", onclick: async () => { if (await ask("Remove this form?")) act(async () => { await api("/consents/" + list[0].id, { method: "DELETE" }); load(); }); } }, "Remove")));
      box.append(slot);
    }
    if (user.role === "admin") {
      const c = d.counts, t = h("table", {}, th2("Type", "Uploaded by", "Class / for", "Date", ""));
      for (const f of d.forms) t.append(h("tr", {}, h("td", {}, h("b", {}, CONSENT_INFO[f.kind][0])), h("td", {}, f.uploader), h("td", { class: "mut" }, f.label || f.class_name || "-"), h("td", { class: "mut" }, dshort(f.uploaded_at)),
        h("td", {}, h("div", { class: "row" }, h("button", { class: "small", onclick: () => act(() => viewPdf(f)) }, "View"), h("button", { class: "small danger", onclick: async () => { if (await ask("Remove this form?")) act(async () => { await api("/consents/" + f.id, { method: "DELETE" }); load(); }); } }, "Remove")))));
      box.append(h("div", { class: "stats" }, stat(c.principal, "Principal forms"), stat(c.teacher, "Teacher forms"), stat(c.parent, "Parent / guardian forms"), stat(c.student, "Student acknowledgments")),
        h("div", { class: "card", style: "margin-top:14px" }, h("h2", {}, "All consent forms on file"), d.forms.length ? t : empty("Nothing uploaded yet.")));
    }
  }
  load();
  return box;
}

/* ---------------- Language Analytics (admin) ---------------- */
function stackBar(p, h2) { return h("div", { class: "stackbar", style: h2 ? "height:" + h2 + "px" : "" }, ["ceb", "fil", "eng"].map(l => p[l] > 0 ? h("i", { style: "width:" + p[l] + "%;background:" + PCT_COLORS[l], title: PCT_NAMES[l] + " " + p[l] + "%" }, p[l] >= 9 ? Math.round(p[l]) + "%" : "") : null)); }
function legendRow() { return h("div", { class: "row legend2" }, ["ceb", "fil", "eng"].map(l => h("span", {}, h("i", { style: "background:" + PCT_COLORS[l] }), PCT_NAMES[l]))); }

async function languagePage() {
  page(hero("Language Analytics", "Bisaya, Filipino and English words across all processed classes"), h("div", { class: "card" }, "Loading..."));
  let d; try { d = await api("/admin/language/analytics"); } catch (e) { page(h("div", { class: "err" }, e.message)); return; }
  const o = d.overall, ev = d.evaluation, held = ev && ev.sets.find(s => s.key === "own") || ev && ev.sets.find(s => s.key === "final");
  const out = [hero("Language Analytics", o.sessions + " session(s) · " + o.words.toLocaleString() + " words analysed · " + o.coverage + "% of words labelled")];
  if (!d.engine.wordfreq || !d.engine.cebuano_roots) out.push(h("div", { class: "note gold" }, "Accuracy is reduced: " + (!d.engine.wordfreq ? "the wordfreq library is not installed (pip install -r backend\\requirements.txt). " : "") + (!d.engine.cebuano_roots ? "The Bisaya root dictionary is missing (node tools/export_roots.js)." : "")));
  out.push(h("div", { class: "pcts" }, ["ceb", "fil", "eng"].map(l => h("div", { class: "pct", style: "border-top:8px solid " + PCT_COLORS[l] }, h("b", {}, o.percent[l] + "%"), h("span", {}, PCT_NAMES[l]), h("small", {}, o.counts[l].toLocaleString() + " words")))),
    h("div", { class: "card" }, h("h2", {}, "Overall mix"), stackBar(o.percent, 34), legendRow(),
      h("div", { class: "mut", style: "margin-top:8px" }, o.unclassified + " word(s) had no language evidence (names, numbers, fillers) and are left out of the percentages. " + o.guessed + " word(s) were guessed from spelling patterns.")));
  /* accuracy card */
  const acc = h("div", { class: "card" }, h("div", { class: "row" }, h("h2", { style: "margin:0" }, "How accurate are these percentages?"), h("span", { class: "grow" }),
    h("button", { class: "small", onclick: () => act(async () => { await api("/admin/language/evaluate", { method: "POST" }); languagePage(); }) }, "Re-run evaluation")));
  if (!held) acc.append(empty("No evaluation yet. Press “Re-run evaluation”."));
  else {
    const m = held;
    acc.append(h("div", { class: "accbig" }, h("b", {}, m.accuracy + "%"), h("span", {}, "of words labelled with the correct language (95% interval " + m.accuracy_ci95[0] + "–" + m.accuracy_ci95[1] + "%, " + m.words + " words, " + m.segments + " segments)")),
      h("div", { class: "mut" }, m.key === "own" ? "Measured on recordings tagged by the research team." : "Measured on a held-out set written after the system was frozen — a development check, not classroom speech. Add your own tagged recordings below to get the number to defend."));
    const t = h("table", {}, th2("Language", "Words", "Precision", "Recall", "F1"));
    for (const l of ["ceb", "fil", "eng"]) { const r = m.labels[l]; t.append(h("tr", {}, h("td", {}, h("b", {}, PCT_NAMES[l])), h("td", {}, r.words), h("td", {}, r.precision + "%"), h("td", {}, r.recall + "%"), h("td", {}, r.f1 + "%"))); }
    acc.append(t, h("div", { class: "mut", style: "margin:8px 0" }, "Average error of the per-segment percentages: " + m.percent_error_per_segment + " percentage points."));
    const t2 = h("table", {}, th2("Test set", "Words", "Accuracy", "Status"));
    for (const s of ev.sets) t2.append(h("tr", {}, h("td", {}, h("b", {}, s.key)), h("td", {}, s.words), h("td", {}, s.accuracy + "%"), h("td", { class: "mut" }, s.note)));
    acc.append(t2);
    if (ev.ablation) acc.append(h("div", { class: "mut", style: "margin-top:8px" }, "What each layer adds (held-out set): full system " + ev.ablation.full + "% · without context smoothing " + ev.ablation.no_context + "% · without the spelling-pattern model " + ev.ablation.no_char_model + "%."));
    acc.append(h("div", { class: "mut" }, "Last run: " + ev.generated_at));
  }
  out.push(acc);
  out.push(h("div", { class: "card" }, h("h2", {}, "How the percentages are computed"), h("ol", { class: "how" },
    h("li", {}, h("b", {}, "Every word gets a label. "), "Whisper cannot identify Bisaya and sentence-level detectors miss code-switching, so BOSES labels each word instead of each sentence."),
    h("li", {}, h("b", {}, "Evidence per word. "), "Marker words that belong to one language (kaayo, nga / ngayon, yung / the, is), English and Filipino word frequencies (wordfreq), and the Bisaya root dictionary with affix stripping (mag-, nag-, gi-, -on, -an)."),
    h("li", {}, h("b", {}, "Context. "), "Words shared by Bisaya and Filipino (ang, sa, na, ako) take the language of the nearby words. Code-mixed verbs such as “nag-submit” count by their English stem."),
    h("li", {}, h("b", {}, "Percentage = "), "labelled words of a language ÷ all labelled words. Names, numbers and unknown words are excluded and reported as coverage."))));
  out.push(h("div", { class: "card" }, h("h2", {}, "By class"), d.by_class.length ? (() => { const t = h("table", {}, th2("Class", "Words", "Mix")); d.by_class.forEach(c => t.append(h("tr", {}, h("td", {}, h("b", {}, c.name), h("div", { class: "mut" }, c.subject)), h("td", {}, c.words), h("td", { style: "min-width:260px" }, stackBar(c.percent))))); return t; })() : empty("No processed classes yet.")));
  if (d.by_week.length) out.push(h("div", { class: "card" }, h("h2", {}, "Week by week"), legendRow(), h("div", { class: "weeks" }, d.by_week.map(w => h("div", { class: "wk" }, h("div", { class: "wkbar", title: w.words + " words" }, ["eng", "fil", "ceb"].map(l => h("i", { style: "height:" + w.percent[l] + "%;background:" + PCT_COLORS[l] }))), h("small", {}, w.week.slice(5)))))));
  if (d.by_speaker.length > 1 || (d.by_speaker[0] && d.by_speaker[0].speaker !== "Unlabeled")) out.push(h("div", { class: "card" }, h("h2", {}, "By speaker"), (() => { const t = h("table", {}, th2("Speaker", "Words", "Mix")); d.by_speaker.forEach(s => t.append(h("tr", {}, h("td", {}, h("b", {}, s.speaker)), h("td", {}, s.words), h("td", { style: "min-width:260px" }, stackBar(s.percent))))); return t; })()));
  out.push(h("div", { class: "card" }, h("h2", {}, "Most frequent words per language"), h("div", { class: "tw" }, ["ceb", "fil", "eng"].map(l => h("div", {}, h("b", { style: "border-bottom:4px solid " + PCT_COLORS[l] }, PCT_NAMES[l]), h("p", { class: "mut" }, d.top_words[l].join(", ") || "-")))),
    h("div", { class: "mut" }, "Use this as a quick sanity check: obvious function words should land in the right column.")));
  const insp = h("div", {});
  const sess = h("div", { class: "card" }, h("h2", {}, "Inspect a session"));
  if (!d.sessions.length) sess.append(empty("No processed sessions yet."));
  else { const t = h("table", {}, th2("Lesson", "Words", "Mix", ""));
    for (const s of d.sessions.slice(0, 30)) t.append(h("tr", {}, h("td", {}, h("b", {}, s.title), h("div", { class: "mut" }, s.class_name + " · " + s.date)), h("td", {}, s.words), h("td", { style: "min-width:200px" }, stackBar(s.percent)),
      h("td", {}, h("button", { class: "small blue", onclick: () => inspectSession(s.id, insp) }, "Inspect words"))));
    sess.append(t); }
  out.push(sess, insp);
  out.push(h("div", { class: "card" }, h("h2", {}, "Measure accuracy on your own recordings"), h("ol", { class: "how" },
    h("li", {}, "Inspect a real session above and press “Download tagging template”."),
    h("li", {}, "Two people correct the tags (c = Bisaya, f = Filipino, e = English, o = ignore). Aim for 1,000+ words from at least 3 classes."),
    h("li", {}, "Save the file as ", h("code", {}, "backend\\eval\\gold_own_1.txt"), " and press “Re-run evaluation”. That result replaces the headline figure above."),
    h("li", {}, "Report the accuracy, the per-language table and the agreement between the two taggers in the manuscript."))));
  page(...out);
}
async function inspectSession(id, host) {
  clear(host); host.append(h("div", { class: "card" }, "Loading..."));
  try {
    const d = await api("/admin/language/session/" + id);
    clear(host);
    const words = h("div", { class: "words" }, d.words.map(w => h("span", { class: "w " + (w.l || "none") + (w.k === "guess" ? " guess" : ""), title: (w.l ? PCT_NAMES[w.l] : "unclassified") + (w.k === "guess" ? " (guessed)" : "") }, w.w, " ")));
    host.append(h("div", { class: "card" }, h("div", { class: "row" }, h("h2", { style: "margin:0" }, d.title), h("span", { class: "grow" }),
      h("button", { class: "small", onclick: () => act(async () => { const b = await api("/admin/language/session/" + id + "/gold-template", { blob: true }); const a = document.createElement("a"); a.href = URL.createObjectURL(b); a.download = "gold_own_session" + id + ".txt"; a.click(); }) }, "Download tagging template")),
      stackBar(d.summary.percent, 26), legendRow(), h("div", { class: "mut", style: "margin:6px 0" }, d.summary.classified + " of " + d.summary.total + " words labelled · dotted underline = guessed from spelling · grey = no evidence"), words,
      d.truncated ? h("div", { class: "mut" }, "Showing the first 3,000 words.") : null));
  } catch (e) { clear(host); host.append(h("div", { class: "err" }, e.message)); }
}

/* "ceb:62,eng:30,fil:8" -> "Bisaya 62% · English 30% · Filipino 8%" */
function langLine(tags) { return tags.split(",").map(t => { const [k, v] = t.split(":"); return (PCT_NAMES[k] || k) + " " + v + "%"; }).join(" · "); }

/* ---------- in-page dialogs and toasts (replace the browser's alert / confirm / prompt) ---------- */
function toast(msg, kind) {
  let box = document.getElementById("toasts");
  if (!box) { box = h("div", { id: "toasts" }); document.body.append(box); }
  const t = h("div", { class: "toast " + (kind || "") }, h("span", {}, msg), h("button", { onclick: () => t.remove() }, "✕"));
  box.append(t); setTimeout(() => t.remove(), kind === "err" ? 7000 : 3500);
}
function dialog(msg, build, okText, danger) {
  return new Promise(resolve => {
    const done = v => { ov.remove(); document.removeEventListener("keydown", key); resolve(v); };
    const key = e => { if (e.key === "Escape") done(null); };
    const body = build ? build(done) : null;
    const ov = h("div", { class: "overlay", onclick: e => { if (e.target === ov) done(null); } },
      h("div", { class: "dlg", role: "dialog" }, h("p", {}, msg), body && body.node,
        h("div", { class: "row", style: "justify-content:flex-end;margin-top:14px" }, h("button", { onclick: () => done(null) }, "Cancel"),
          h("button", { class: danger ? "danger" : "primary", onclick: () => done(body ? body.value() : true) }, okText))));
    document.addEventListener("keydown", key); document.body.append(ov);
    const f = ov.querySelector("input"); if (f) f.focus(); else ov.querySelector(".primary,.danger").focus();
  });
}
async function ask(msg, okText) {
  const danger = /delete|remove|leave|permanent/i.test(msg + " " + (okText || ""));
  return (await dialog(msg, null, okText || (danger ? (/delete|permanent/i.test(msg) ? "Delete" : "Remove") : "Confirm"), danger)) === true;
}
async function askText(msg, type) {
  const v = await dialog(msg, done => { const i = h("input", { type: type || "password", onkeydown: e => { if (e.key === "Enter") done(i.value); } }); return { node: i, value: () => i.value }; }, "Save");
  return v || null;
}

function adminPw() { return askText("Administrator accounts are sensitive. Type YOUR password to confirm:"); }


/* ======================= EMAIL CODE, FORGOT PASSWORD, ACTIVITY LOG ======================= */
function authShell(card) {
  clear(root);
  root.append(h("div", { style: "max-width:410px;margin:70px auto;padding:0 16px" },
    h("div", { class: "row", style: "justify-content:space-between;margin:0 0 22px 8px" }, h("div", { style: "font:30px var(--disp);background:var(--sky);border:3px solid var(--ink);box-shadow:4px 4px 0 var(--ink);display:inline-block;padding:4px 18px;transform:rotate(-3deg)" }, "BOSES"), langSwitch()),
    card));
}
function codeInput() { return h("input", { type: "text", inputmode: "numeric", maxlength: 6, placeholder: "6-digit code", autocomplete: "one-time-code", style: "font-size:22px;letter-spacing:6px;text-align:center" }); }
function resendLink(fn) {
  let wait = 0, t = null; const a = h("a", { href: "#" }, "Send a new code");
  const paint = () => { a.textContent = wait > 0 ? "Send a new code (" + wait + "s)" : "Send a new code"; };
  a.onclick = async ev => { ev.preventDefault(); if (wait > 0) return; try { await fn(); toast("A new code was sent", "ok"); } catch (e) { toast(e.message, "err"); return; }
    wait = 60; paint(); clearInterval(t); t = setInterval(() => { wait--; paint(); if (wait <= 0) clearInterval(t); }, 1000); };
  return a;
}
function showVerify(email, resend) {
  const msg = h("div", { class: "err" }), code = codeInput();
  const go = async () => {
    msg.textContent = "";
    try {
      const d = await api("/verify-email", { method: "POST", json: { email, code: code.value.trim() } });
      if (d.pending) { toast(d.message, "ok"); return showLogin(); }
      token = d.token; user = d.user; sessionStorage.setItem("boses_token", token); start();
    } catch (e) { msg.textContent = e.message; }
  };
  code.addEventListener("keydown", ev => { if (ev.key === "Enter") go(); });
  authShell(h("div", { class: "card" }, h("h2", {}, "Check your email"),
    h("p", { class: "mut" }, "We sent a 6-digit code to ", h("b", {}, email), ". Enter it below to confirm this is your mailbox. It works for 15 minutes."),
    code, h("button", { class: "primary", onclick: go }, "Confirm email"), msg,
    h("p", { class: "mut", style: "margin:14px 0 0" }, resendLink(() => api("/resend-code", { method: "POST", json: { email } })), "  ·  ", h("a", { href: "#", onclick: ev => { ev.preventDefault(); showLogin(); } }, "Back to log in"))));
  if (resend) api("/resend-code", { method: "POST", json: { email } }).catch(() => {});
}
function showForgot(prefill) {
  const msg = h("div", { class: "err" }), email = h("input", { type: "email", placeholder: "Your account email", value: prefill || "" });
  const go = async () => {
    msg.textContent = "";
    try { await api("/forgot", { method: "POST", json: { email: email.value.trim() } }); showReset(email.value.trim().toLowerCase()); }
    catch (e) { msg.textContent = e.message; }
  };
  email.addEventListener("keydown", ev => { if (ev.key === "Enter") go(); });
  authShell(h("div", { class: "card" }, h("h2", {}, "Reset your password"), h("p", { class: "mut" }, "Enter your email and we will send you a 6-digit code."),
    email, h("button", { class: "primary", onclick: go }, "Send code"), msg,
    h("p", { class: "mut", style: "margin:14px 0 0" }, h("a", { href: "#", onclick: ev => { ev.preventDefault(); showLogin(); } }, "Back to log in"))));
}
function showReset(email) {
  const msg = h("div", { class: "err" }), code = codeInput();
  const pw = h("input", { type: "password", placeholder: "New password (" + cfg.password_min + "+ characters)", autocomplete: "new-password" });
  const go = async () => {
    msg.textContent = "";
    try { await api("/reset", { method: "POST", json: { email, code: code.value.trim(), new: pw.value } }); toast("Password changed. Log in with the new one.", "ok"); showLogin(); }
    catch (e) { msg.textContent = e.message; }
  };
  authShell(h("div", { class: "card" }, h("h2", {}, "Enter the code"), h("p", { class: "mut" }, "If ", h("b", {}, email), " has an account, a code is on its way."),
    code, pw, h("button", { class: "primary", onclick: go }, "Change password"), msg,
    h("p", { class: "mut", style: "margin:14px 0 0" }, resendLink(() => api("/forgot", { method: "POST", json: { email } })), "  ·  ", h("a", { href: "#", onclick: ev => { ev.preventDefault(); showLogin(); } }, "Back to log in"))));
}

const AUDIT_LABEL = { login: "Logged in", signup: "Signed up", email_verified: "Confirmed email", password_reset: "Reset password (email)", password_reset_by_admin: "Password reset by admin",
  user_created: "User created", user_deleted: "User deleted", role_changed: "Role changed", account_enabled: "Account enabled", account_disabled: "Account disabled",
  email_marked_verified: "Email marked verified", session_processed: "Processed a recording", session_hidden: "Hid a session", session_deleted: "Deleted a session",
  raw_audio_downloaded: "Downloaded raw audio", deck_published: "Published flashcards" };
async function auditPage() {
  const body = h("div", { class: "card" }, "Loading..."), sel = h("select", { style: "width:auto;margin:0" });
  async function load() {
    try {
      const d = await api("/admin/audit?limit=300" + (sel.value ? "&action=" + sel.value : "")); clear(body);
      if (!sel.options.length) { sel.append(h("option", { value: "" }, "All actions"), ...d.actions.map(x => h("option", { value: x }, AUDIT_LABEL[x] || x))); }
      if (!d.items.length) return body.append(empty("Nothing recorded yet."));
      const t = h("table", {}, th2("When", "Who", "Action", "Details"));
      for (const r of d.items) t.append(h("tr", {}, h("td", { class: "mut", style: "white-space:nowrap" }, new Date(r.at).toLocaleString()), h("td", {}, r.who), h("td", {}, h("span", { class: "badge" }, AUDIT_LABEL[r.action] || r.action)), h("td", { class: "mut" }, r.detail)));
      body.append(t);
    } catch (e) { clear(body); body.append(h("div", { class: "err" }, e.message)); }
  }
  sel.onchange = load;
  page(hero("Activity Log", "Who did what: sign-ins, account changes, recordings and raw-audio access (RA 10173 accountability)"), h("div", { class: "row", style: "margin-bottom:10px" }, sel), body);
  load();
}
