"use strict";
/* Interface language: English / Filipino. Menus, headings, buttons, labels and notices are translated here;
   transcripts, names and anything a user typed are never touched. Words that the system does not know stay in English. */
const LKEY = "boses_lang";
function lang() { try { return localStorage.getItem(LKEY) || "en"; } catch (_) { return "en"; } }

const FIL = {
  "Noise cleanup: Light (recommended)": "Paglilinis ng ingay: Magaan (inirerekomenda)", "Noise cleanup: Strong (noisy room)": "Paglilinis ng ingay: Malakas (maingay na kuwarto)", "Noise cleanup: Off": "Paglilinis ng ingay: Naka-off",
  "↻ Reprocess this recording": "↻ Iproseso muli ang recording", "Reprocess": "Iproseso muli",
  "✎ Rewrite overview & keywords": "✎ Isulat muli ang overview at keywords", "✎ Rewrite flashcards": "✎ Isulat muli ang flashcards", "Rewrite": "Isulat muli",
  "Rewrite the key sentences, overview and keywords from the transcript as it is now? Flashcards are not changed.": "Isulat muli ang mga pangunahing pangungusap, overview at keywords base sa transcript ngayon? Hindi mababago ang mga flashcard.",
  "Rewrite the flashcards from the transcript as it is now? Edited cards for this session are replaced. The overview is not changed.": "Isulat muli ang mga flashcard base sa transcript ngayon? Papalitan ang mga na-edit na card ng session na ito. Hindi mababago ang overview.",
  "Training data": "Datos para sa pagsasanay", "Export training data (ZIP)": "I-export ang training data (ZIP)",
  "Forgot password?": "Nakalimutan ang password?", "Check your email": "Tingnan ang iyong email", "Confirm email": "Kumpirmahin ang email", "Send a new code": "Magpadala ng bagong code",
  "Back to log in": "Bumalik sa pag-log in", "Reset your password": "I-reset ang iyong password", "Send code": "Ipadala ang code", "Enter the code": "Ilagay ang code", "Change password": "Palitan ang password",
  "Notifications": "Mga abiso", "Mark all read": "Markahan lahat bilang nabasa", "Nothing new.": "Walang bago.", "Activity Log": "Talaan ng Aktibidad", "All actions": "Lahat ng aksyon",
  "Mark verified": "Markahang beripikado", "email not confirmed": "hindi pa kumpirmado ang email", "Who": "Sino", "When": "Kailan", "Details": "Detalye", "Action": "Aksyon",
  "Log in": "Mag-log in", "Please log in again": "Mag-log in muli", "Email": "Email", "Password": "Password", "New here?": "Bago ka rito?",
  "Create an account": "Gumawa ng account", "Create account": "Gumawa ng account", "Already have an account?": "May account ka na?",
  "Classroom speech transcription for Bisaya, Tagalog and English lessons.": "Transcription ng pagsasalita sa klase para sa mga aralin sa Bisaya, Tagalog at Ingles.",
  "Student": "Mag-aaral", "Teacher": "Guro", "Administrator": "Administrator", "Admin": "Admin", "I am a": "Ako ay isang", "Full name": "Buong pangalan", "Type the password again": "I-type muli ang password",
  "Teacher accounts must be approved by an administrator before you can log in.": "Kailangang aprubahan ng administrator ang account ng guro bago ka makapag-log in.",
  "After signing up, use the code from your teacher to join a class.": "Pagkatapos mag-sign up, gamitin ang code mula sa guro mo para sumali sa klase.",
  "I agree that my name, email and class recordings and transcripts are processed by BOSES for classroom use under the Data Privacy Act of 2012 (RA 10173).": "Sumasang-ayon akong ang aking pangalan, email, at mga recording at transcript ng klase ay pinoproseso ng BOSES para sa gamit sa silid-aralan alinsunod sa Data Privacy Act of 2012 (RA 10173).",
  "Good morning": "Magandang umaga", "Good afternoon": "Magandang hapon", "Good evening": "Magandang gabi",
  "Dashboard": "Dashboard", "Sessions": "Mga Session", "Transcripts": "Mga Transcript", "Summaries": "Mga Buod", "Flashcards": "Mga Flashcard", "Student Logs": "Talaan ng Mag-aaral",
  "My Sessions": "Aking mga Session", "Settings": "Mga Setting", "Data & Privacy": "Data at Privacy", "Admin Dashboard": "Dashboard ng Admin", "Language Analytics": "Pagsusuri ng Wika",
  "Raw Audio": "Raw Audio", "User Management": "Pamamahala ng User", "Notifications": "Mga Abiso", "Log out": "Mag-log out", "→ Log out": "→ Mag-log out", "Nothing new.": "Wala pang bago.",
  "New lesson available:": "May bagong aralin:", "Davao de Oro, PH": "Davao de Oro, PH",
  "Full text of each class, with Teacher and Student labels": "Buong teksto ng bawat klase, may label na Guro at Mag-aaral",
  "Key sentences, keywords and overview of each class": "Mahahalagang pangungusap, keyword at buod ng bawat klase", "Study cards made from each class": "Mga card sa pag-aaral mula sa bawat klase",
  "No lessons are available yet. Join a class on your Dashboard.": "Wala pang aralin. Sumali sa klase sa iyong Dashboard.",
  "No sessions yet. Record a class on the Sessions page.": "Wala pang session. Mag-record ng klase sa pahina ng Mga Session.",
  "Lesson": "Aralin", "Class": "Klase", "Date": "Petsa", "Length": "Haba", "Status": "Katayuan", "Open flashcards": "Buksan ang flashcard", "Open summary": "Buksan ang buod", "Open transcript": "Buksan ang transcript",
  "Loading...": "Naglo-load...", "Loading your classes...": "Nilo-load ang iyong mga klase...", "Create your first class to begin": "Gumawa ng unang klase para magsimula",
  "● Start New Recording Session": "● Magsimula ng Bagong Recording", "Class Code": "Code ng Klase", "Copied ✓": "Nakopya ✓", "Copy code": "Kopyahin ang code", "Copy": "Kopyahin",
  "Share this code with students to let them join your class.": "Ibahagi ang code na ito sa mga mag-aaral para makasali sa klase mo.", "Joining is closed for this class.": "Sarado ang pagsali sa klase na ito.",
  "Recent Sessions": "Mga Kamakailang Session", "No recordings yet.": "Wala pang recording.", "View →": "Tingnan →", "Sessions This Week": "Mga Session Ngayong Linggo", "last 7 days": "nakaraang 7 araw",
  "Avg. Session Length": "Karaniwang Haba ng Session", "across all sessions": "sa lahat ng session", "Waiting To Process": "Naghihintay ma-proseso", "need your attention": "kailangan ng iyong pansin",
  "Subject, e.g. Creative Writing": "Asignatura, hal. Creative Writing", "Record a class, then open it to process and review": "Mag-record ng klase, saka buksan para iproseso at suriin",
  "Create a class": "Gumawa ng klase", "Create class and get join code": "Gumawa ng klase at kunin ang code", "Your classes": "Iyong mga klase", "All sessions": "Lahat ng session",
  "No classes yet. Create your first class above.": "Wala pang klase. Gumawa ng una sa itaas.", "No subject": "Walang asignatura", "Record for class:": "Mag-record para sa klase:", "Record a class": "Mag-record ng klase",
  "Create a class first, then you can record here.": "Gumawa muna ng klase, saka makakapag-record dito.", "Title": "Pamagat", "< All classes": "< Lahat ng klase",
  "Students enter this code to join your class:": "Inilalagay ng mga mag-aaral ang code na ito para sumali sa klase:", "Close joining": "Isara ang pagsali", "Open joining": "Buksan ang pagsali", "New code": "Bagong code",
  "Nobody has joined yet. Share the code above.": "Wala pang sumali. Ibahagi ang code sa itaas.", "Remove": "Alisin", "Who joined your classes and when": "Sino ang sumali sa iyong mga klase at kailan",
  "No classes yet.": "Wala pang klase.", "Nobody has joined yet. Share your class code from the Dashboard.": "Wala pang sumali. Ibahagi ang code ng klase mula sa Dashboard.", "Joined": "Sumali", "Name": "Pangalan",
  "Join a class with the code from your teacher": "Sumali sa klase gamit ang code mula sa guro", "All Sessions →": "Lahat ng Session →", "No lessons yet. They appear here once your teacher shares them.": "Wala pang aralin. Lalabas dito kapag ibinahagi ng guro.",
  "NEW": "BAGO", "Transcript →": "Transcript →", "Summary →": "Buod →", "Flashcards →": "Flashcard →", "Sessions Available": "Mga Session na Available", "Classes Joined": "Mga Klaseng Sinalihan", "New This Week": "Bago Ngayong Linggo",
  "Join a class": "Sumali sa klase", "Join": "Sumali", "Your classes and the lessons your teachers shared": "Iyong mga klase at ang mga araling ibinahagi ng mga guro", "You have not joined a class yet. Enter a code on your Dashboard.": "Wala ka pang sinalihang klase. Ilagay ang code sa iyong Dashboard.",
  "Leave class": "Umalis sa klase", "No lessons are available yet.": "Wala pang available na aralin.",
  "Current password": "Kasalukuyang password", "Saved ✓": "Nai-save ✓", "Password changed ✓": "Napalitan ang password ✓", "Comfortable": "Maluwag", "Compact": "Siksik", "Account": "Account", "Email address": "Email address",
  "Save changes": "I-save ang mga pagbabago", "Change password": "Palitan ang password", "Session finished processing": "Natapos iproseso ang session", "Session failed to process": "Nabigo ang pagproseso ng session",
  "Language": "Wika", "Interface language": "Wika ng interface", "Changes the menus, buttons and notices. Transcripts stay in the language that was spoken.": "Binabago ang mga menu, button at abiso. Ang mga transcript ay mananatili sa wikang binigkas.",
  "Display": "Hitsura", "Display density": "Densidad ng display", "Voice profile": "Voice profile", "Session": "Session", "Sign out of your account": "Mag-sign out sa iyong account", "You will need to log in again to use BOSES.": "Kailangan mong mag-log in muli para magamit ang BOSES.",
  "Administrator Dashboard": "Dashboard ng Administrator", "Total Sessions Logged": "Kabuuang Session", "Total Recording Hours": "Kabuuang Oras ng Recording", "Teachers": "Mga Guro", "Students": "Mga Mag-aaral", "Classes": "Mga Klase",
  "Completed": "Tapos", "Failed": "Nabigo", "Raw Audio Stored": "Naka-imbak na Raw Audio", "Review →": "Suriin →", "Session log": "Talaan ng session", "No sessions yet.": "Wala pang session.", "Duration": "Tagal", "Audio": "Audio", "View": "Tingnan",
  "Code": "Code", "Close code": "Isara ang code", "Open code": "Buksan ang code", "Delete": "Burahin", "Original recordings kept on the server. Only administrators can download or delete them.": "Ang mga orihinal na recording ay nasa server. Administrator lamang ang maaaring mag-download o magbura.",
  "Class / teacher": "Klase / guro", "Raw audio": "Raw audio", "Open": "Buksan", "Download audio": "I-download ang audio", "Restore": "Ibalik", "Role": "Tungkulin", "Activity": "Aktibidad", "Actions": "Mga aksyon",
  "Enrolled ✓": "Naka-enroll ✓", "Not enrolled": "Hindi naka-enroll", "Disable": "I-disable", "Approve": "Aprubahan", "Enable": "I-enable", "Reset password": "I-reset ang password", "Approve teachers, add accounts, reset passwords": "Aprubahan ang mga guro, magdagdag ng account, mag-reset ng password",
  "Add a user": "Magdagdag ng user", "Create user": "Gumawa ng user", "Your voice profile": "Iyong voice profile", "Record again": "Mag-record muli", "Record voice sample": "Mag-record ng voice sample", "Stop and save": "Ihinto at i-save", "Remove my voice profile": "Alisin ang aking voice profile",
  "Start recording": "Simulan ang recording", "Upload file": "Mag-upload ng file", "Recording in progress": "Nagre-record", "Record this class": "I-record ang klase", "< Back": "< Bumalik", "Retry processing": "Subukang muli", "Process this recording": "Iproseso ang recording",
  "Key sentences": "Mahahalagang pangungusap", "Overview": "Pangkalahatang-ideya", "Keywords": "Mga keyword", "Transcript": "Transcript", "Review & edit deck": "Suriin at i-edit ang deck", "Edit deck": "I-edit ang deck",
  "Students cannot see this deck until the teacher publishes it.": "Hindi ito makikita ng mga mag-aaral hangga't hindi ito inilalathala ng guro.", "Delete session": "Burahin ang session", "Delete permanently": "Burahin nang tuluyan",
  "\u25BE Hide": "\u25BE Itago", "\u25B8 Show": "\u25B8 Ipakita", "Cancel processing": "Ihinto ang pagproseso", "Stop": "Ihinto", "Stop processing this recording? You can start it again later.": "Ihinto ang pagproseso ng recording na ito? Maaari mo itong simulan muli mamaya.", "Spelling": "Baybay", "Why these results?": "Bakit ito ang mga resulta?", "Review & edit transcript": "Suriin at i-edit ang transcript", "Done editing": "Tapos na mag-edit", "Edit again": "I-edit muli", "Confirm transcript & rewrite notes": "Kumpirmahin ang transcript at isulat muli ang notes", "Check the transcript before you share it": "Suriin ang transcript bago ibahagi", "checked by teacher": "sinuri ng guro", "Fixed automatically after processing": "Awtomatikong inaayos pagkatapos iproseso", "Fix spelling again": "Ayusin muli ang baybay", "See what changed": "Tingnan ang mga nabago", " word fixed automatically": " salita ang awtomatikong naayos", " words fixed automatically": " na salita ang awtomatikong naayos",
  "Bisaya spelling check": "Pagsusuri ng baybay sa Bisaya", "Check again": "Suriin muli", "Check spelling": "Suriin ang baybay", "Accept": "Tanggapin", "Ignore": "Balewalain", "Reviewed": "Nasuri", "Undo": "I-undo",
  "Published": "Nailathala", "Draft — pending review": "Draft — hinihintay ang pagsusuri", "No students have joined this class yet.": "Wala pang sumali sa klase na ito.", "YOU": "IKAW", "No active streak": "Walang aktibong streak",
  "7 days": "7 araw", "30 days": "30 araw", "All time": "Lahat ng panahon", "Flashcard Leaderboard": "Leaderboard ng Flashcard", "Cards opened · ranked": "Mga card na binuksan · ranggo", "Flashcard Decks": "Mga Deck ng Flashcard",
  "Check each deck, then publish it so students can study": "Suriin ang bawat deck, saka ilathala para makapag-aral ang mga mag-aaral", "No processed sessions yet. Record and process a class first.": "Wala pang naprosesong session. Mag-record at magproseso muna ng klase.",
  "Review & Edit": "Suriin at I-edit", "Edit": "I-edit", "= visible to students": "= nakikita ng mga mag-aaral", "= pending review": "= hinihintay ang pagsusuri", "No class yet": "Wala pang klase",
  "Unpublish (back to draft)": "Bawiin ang paglalathala (balik sa draft)", "Publish to students": "Ilathala sa mga mag-aaral", "↺ Regen": "↺ Gumawa muli", "✕ Delete": "✕ Burahin", "Question": "Tanong", "Answer": "Sagot", "+ Add card": "+ Magdagdag ng card",
  "Save your changes first, then regenerate.": "I-save muna ang mga pagbabago, saka gumawa muli.", "Saved. Students can now study this deck ✓": "Nai-save. Maaari nang pag-aralan ng mga mag-aaral ang deck na ito ✓",
  "Some cards were auto-generated by a placeholder tool and may be low quality. Publish anyway?": "Ang ilang card ay awtomatikong ginawa ng placeholder na tool at maaaring mababa ang kalidad. Ilathala pa rin?", "Leave without saving your changes?": "Aalis nang hindi sine-save ang mga pagbabago?", "< All decks": "< Lahat ng deck",
  "Flip the card to see the answer": "I-flip ang card para makita ang sagot", "Study cards from your lessons": "Mga card sa pag-aaral mula sa iyong mga aralin", "No flashcards have been published yet. Your teacher checks each deck before sharing it.": "Wala pang nailathalang flashcard. Sinusuri ng guro ang bawat deck bago ibahagi.",
  "TAP TO FLIP": "PINDUTIN PARA I-FLIP", "‹ Previous": "‹ Nakaraan", "⇄ Shuffle": "⇄ Haluin", "Next ›": "Susunod ›", "auto-generated": "awtomatikong ginawa",
  "School Principal Consent": "Pahintulot ng Punong-guro", "Institutional authorization from the school principal permitting BOSES deployment within the school premises. Required before any recording session can commence.": "Pahintulot ng institusyon mula sa punong-guro para magamit ang BOSES sa paaralan. Kinakailangan bago magsimula ang anumang recording.",
  "Teacher Consent": "Pahintulot ng Guro", "Individual teacher authorization agreeing to have classroom sessions captured, processed, and stored under the terms of the BOSES Data Privacy Agreement.": "Pahintulot ng guro na ang mga session sa klase ay makuha, maproseso at maiimbak ayon sa BOSES Data Privacy Agreement.",
  "Parent / Guardian Consent (Minors)": "Pahintulot ng Magulang / Tagapag-alaga (mga menor de edad)", "Written consent from parents or guardians of student participants under 18 years of age. Mandatory under RA 10173 and the DepEd Child Protection Policy.": "Nakasulat na pahintulot mula sa magulang o tagapag-alaga ng mga mag-aaral na wala pang 18 taong gulang. Sapilitan sa ilalim ng RA 10173 at DepEd Child Protection Policy.",
  "Student Data Acknowledgment": "Pagkilala ng Mag-aaral sa Paggamit ng Datos", "Acknowledgment form signed by the student confirming they understand that their speech may be captured and used for learning analytics.": "Form na nilagdaan ng mag-aaral na nagpapatunay na nauunawaan niyang maaaring makuha ang kanyang pagsasalita at magamit sa learning analytics.",
  "Signed Consent Documentation": "Mga Nilagdaang Form ng Pahintulot", "Upload scanned or exported signed forms as PDF (max 10 MB). Files stay on the BOSES server and are visible only to you and administrators.": "Mag-upload ng na-scan o na-export na nilagdaang form bilang PDF (hanggang 10 MB). Nananatili ang mga file sa server ng BOSES at ikaw at ang mga administrator lamang ang nakakakita.",
  "On file": "Nasa file", "Missing": "Kulang", "Whose form is this? e.g. student name": "Kanino ang form? hal. pangalan ng mag-aaral", "Create a class first.": "Gumawa muna ng klase.", "Upload signed form (PDF)": "Mag-upload ng nilagdaang form (PDF)", "⬆ Upload": "⬆ I-upload", "Replace": "Palitan", "Remove this form?": "Alisin ang form na ito?",
  "Type": "Uri", "Uploaded by": "In-upload ni", "Class / for": "Klase / para kay", "Principal forms": "Form ng punong-guro", "Teacher forms": "Form ng guro", "Parent / guardian forms": "Form ng magulang / tagapag-alaga", "Student acknowledgments": "Pagkilala ng mag-aaral", "All consent forms on file": "Lahat ng form ng pahintulot", "Nothing uploaded yet.": "Wala pang na-upload.",
  "Overall mix": "Kabuuang halo", "How accurate are these percentages?": "Gaano katumpak ang mga porsyentong ito?", "Re-run evaluation": "Patakbuhin muli ang pagsusuri", "By class": "Ayon sa klase", "Mix": "Halo", "Words": "Mga salita", "Week by week": "Linggo-linggo", "By speaker": "Ayon sa nagsasalita",
  "Inspect a session": "Suriin ang isang session", "Inspect words": "Suriin ang mga salita", "Download tagging template": "I-download ang tagging template", "Most frequent words per language": "Pinakamadalas na salita sa bawat wika", "How the percentages are computed": "Paano kinukuwenta ang mga porsyento",
  "Student home": "Home ng Mag-aaral", "Teacher home": "Home ng Guro"
};
const FIL_PATTERNS = [
  [/^Good (morning|afternoon|evening), (.+)$/, (m) => ({ morning: "Magandang umaga", afternoon: "Magandang hapon", evening: "Magandang gabi" }[m[1]]) + ", " + m[2]],
  [/^(\d+) student\(s\) joined\.?$/, m => m[1] + " mag-aaral ang sumali."], [/^Students \((\d+)\)$/, m => "Mga Mag-aaral (" + m[1] + ")"],
  [/^Card (\d+) of (\d+)$/, m => "Card " + m[1] + " ng " + m[2]], [/^(\d+) cards?$/, m => m[1] + " card"],
  [/^just now$/, () => "ngayon lang"], [/^(\d+) min ago$/, m => m[1] + " min ang nakalipas"], [/^(\d+) h ago$/, m => m[1] + " oras ang nakalipas"], [/^(\d+) d ago$/, m => m[1] + " araw ang nakalipas"],
  [/^(\d+) teacher account\(s\) waiting for approval$/, m => m[1] + " account ng guro ang naghihintay ng pag-apruba"],
  [/^(\d+) students?, (\d+) sessions?$/, m => m[1] + " mag-aaral, " + m[2] + " session"], [/^(\d+) student\(s\) across (\d+) class\(es\)$/, m => m[1] + " mag-aaral sa " + m[2] + " klase"],
  [/^Generated (.+)$/, m => "Ginawa noong " + m[1]], [/^(\d+) recording\(s\) stored · (.+)$/, m => m[1] + " recording ang naka-imbak · " + m[2]]
];
const _orig = new WeakMap();   // text node -> { src, out }
function trText(s) {
  const t = s.trim(); if (!t) return s;
  let out = FIL[t];
  if (out === undefined) for (const [re, fn] of FIL_PATTERNS) { const m = t.match(re); if (m) { out = fn(m); break; } }
  return out === undefined ? s : s.replace(t, out);
}
function translateTree(node) {
  if (!node || !document.body) return;
  const fil = lang() === "fil";
  const skip = n => { const p = n.parentElement; return !p || /^(SCRIPT|STYLE|TEXTAREA|INPUT|SELECT|OPTION)$/.test(p.tagName) || p.closest("[data-notr],.words,.seg,.deck-title"); };
  const doText = n => {
    if (skip(n)) return;
    let r = _orig.get(n);
    if (r && n.nodeValue !== r.out) r = null;                  // the app changed it: treat the new value as the source
    const src = r ? r.src : n.nodeValue, want = fil ? trText(src) : src;
    if (want !== n.nodeValue) n.nodeValue = want;
    _orig.set(n, { src, out: want });
  };
  const doAttrs = e => { for (const a of ["placeholder", "title"]) if (e.hasAttribute && e.hasAttribute(a)) {
    const key = "data-src-" + a; if (!e.hasAttribute(key)) e.setAttribute(key, e.getAttribute(a));
    const src = e.getAttribute(key), want = fil ? trText(src) : src; if (want !== e.getAttribute(a)) e.setAttribute(a, want); } };
  if (node.nodeType === 3) return doText(node);
  if (node.nodeType !== 1) return;
  doAttrs(node);
  const w = document.createTreeWalker(node, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT);
  for (let n = w.nextNode(); n; n = w.nextNode()) n.nodeType === 3 ? doText(n) : doAttrs(n);
}
function setLang(l) {
  try { localStorage.setItem(LKEY, l); } catch (_) {}
  document.documentElement.lang = l === "fil" ? "fil" : "en";
  if (typeof user !== "undefined" && user && typeof current !== "undefined" && current === "privacy") go("privacy"); else translateTree(document.body);
  document.querySelectorAll(".lang-sw button").forEach(b => b.classList.toggle("on", b.dataset.l === l));
}
function langSwitch() {
  return h("div", { class: "lang-sw", "data-notr": "1" }, [["en", "English"], ["fil", "Filipino"]].map(([k, t]) => h("button", { "data-l": k, class: lang() === k ? "on" : "", onclick: () => setLang(k) }, t)));
}
new MutationObserver(ms => {
  if (lang() !== "fil" && !document.querySelector("[data-src-placeholder],[data-src-title]") && !ms.some(m => m.type === "characterData")) return;
  for (const m of ms) { if (m.type === "characterData") translateTree(m.target); else m.addedNodes.forEach(translateTree); }
}).observe(document.documentElement, { childList: true, subtree: true, characterData: true });
document.documentElement.lang = lang() === "fil" ? "fil" : "en";
