// Bisaya word -> root lookup. Reads a JSON array of words on stdin, prints JSON {word: {known, roots}}.
//   echo ["nagkaon","balay"] | node tools/stem_words.js      (PowerShell: '["nagkaon","balay"]' | node tools/stem_words.js)
const path = require("path"), os = require("os");
let m;
try { m = require("cebuano-stemmer"); } catch (e) { m = require(path.join(os.homedir(), "node_modules", "cebuano-stemmer")); }

const rootSet = new Set();
for (const r of m.roots) {
  const w = String(r).toLowerCase();
  if (/^[a-zñ]+$/.test(w)) { rootSet.add(w); rootSet.add(m.normalize(w)); }   // plain single words only
}
const provider = { isRootWord: w => rootSet.has(w) || rootSet.has(m.normalize(w)), isRootWordWithType: () => true };

function analyse(word) {
  const w = word.toLowerCase();
  const out = { known: provider.isRootWord(w), roots: [] };
  if (out.known) { out.roots = [w]; return out; }
  try {
    const found = new Set();
    for (const d of m.findDerivations(provider, m.stemmer, m.normalize(w)) || []) {
      const r = d && (d.root || d.word || (typeof d === "string" ? d : null));
      if (r) found.add(String(r));
    }
    out.roots = [...found];
  } catch (e) { out.error = String(e.message).slice(0, 80); }
  return out;
}

let buf = "";
process.stdin.on("data", c => buf += c).on("end", () => {
  const words = JSON.parse(buf || "[]"), res = {};
  for (const w of words) res[w] = analyse(w);
  console.log(JSON.stringify(res));
});
