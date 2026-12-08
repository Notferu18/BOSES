// Exports the cebuano-stemmer root-word list to dictionary/cebuano_roots.txt
// and prints what the stemmer object offers. Run from C:\BOSES\ai-service\backend:
//   node tools/export_roots.js
const fs = require("fs"), path = require("path"), os = require("os");
let m;
try { m = require("cebuano-stemmer"); }
catch (e) { m = require(path.join(os.homedir(), "node_modules", "cebuano-stemmer")); }

const list = [...m.roots].map(w => String(w).toLowerCase()).filter(Boolean).sort();
fs.mkdirSync("dictionary", { recursive: true });
fs.writeFileSync("dictionary/cebuano_roots.txt", list.join("\n") + "\n", "utf8");
console.log("roots exported:", list.length, "-> dictionary/cebuano_roots.txt");
console.log("sample:", list.slice(0, 10).join(", "));

const s = m.stemmer;
const names = new Set();
for (let o = s; o && o !== Object.prototype; o = Object.getPrototypeOf(o))
  Object.getOwnPropertyNames(o).forEach(n => names.add(n));
console.log("stemmer members:", [...names].join(", "));
