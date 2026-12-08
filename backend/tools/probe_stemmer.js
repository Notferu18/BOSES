// Run from C:\BOSES\ai-service\backend:  node tools/probe_stemmer.js
const path = require("path"), os = require("os");
let m;
try { m = require("cebuano-stemmer"); } catch (e) { m = require(path.join(os.homedir(), "node_modules", "cebuano-stemmer")); }
const s = m.stemmer;
for (const n of ["findDerivations", "rootCandidates", "isRootWord", "normalize"])
  console.log("\n== " + n + " ==\n" + String(m[n]).slice(0, 600));

const words = ["nagkaon", "kaonon", "gikaon", "mokaon", "balay", "balayan", "nagpatay", "gisulat", "maayo", "computer"];
const tries = {
  "findDerivations(s,w)": w => m.findDerivations(s, w),
  "findDerivations(w,s)": w => m.findDerivations(w, s),
  "rootCandidates(s,w)": w => m.rootCandidates(s, w),
  "rootCandidates(w)": w => m.rootCandidates(w),
};
for (const [label, f] of Object.entries(tries)) {
  console.log("\n--- " + label);
  for (const w of words) {
    try {
      const r = f(w);
      console.log(w, "=>", JSON.stringify(r, (k, v) => v instanceof Set ? [...v] : v).slice(0, 300));
    } catch (e) { console.log(w, "ERROR", String(e.message).slice(0, 80)); break; }
  }
}
