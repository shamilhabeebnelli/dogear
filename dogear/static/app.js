const STOP = new Set(["the", "a", "an", "and", "or", "of", "to", "in", "is", "it", "for", "on", "that", "with"]);
const K1 = 1.2;
const B = 0.75;
const TITLE_WEIGHT = 3;

let library = [];
let stats = { averageLength: 1, documentFrequency: new Map(), documents: 0 };

function tokens(text) {
  return (text || "").toLowerCase().match(/[a-z0-9']+/g) || [];
}

function indexRows(rows) {
  const documentFrequency = new Map();
  let totalLength = 0;
  library = rows.map((row) => {
    const body = tokens(row.text);
    const title = tokens(row.title);
    const counts = new Map();
    const titleCounts = new Map();
    body.forEach((word) => counts.set(word, (counts.get(word) || 0) + 1));
    title.forEach((word) => titleCounts.set(word, (titleCounts.get(word) || 0) + 1));
    totalLength += body.length;
    const seen = new Set([...counts.keys(), ...titleCounts.keys()]);
    seen.forEach((word) => documentFrequency.set(word, (documentFrequency.get(word) || 0) + 1));
    return { row, counts, titleCounts, length: body.length };
  });
  stats = {
    averageLength: totalLength / Math.max(library.length, 1),
    documentFrequency,
    documents: library.length,
  };
  return library;
}

function inverseDocumentFrequency(term) {
  const seen = stats.documentFrequency.get(term) || 0;
  return Math.log(1 + (stats.documents - seen + 0.5) / (seen + 0.5));
}

function saturation(count, length) {
  if (!count) return 0;
  const normal = 1 - B + B * (length / stats.averageLength);
  return (count * (K1 + 1)) / (count + K1 * normal);
}

function scoreEntry(entry, words) {
  let total = 0;
  for (const word of words) {
    const inBody = entry.counts.get(word) || 0;
    const inTitle = entry.titleCounts.get(word) || 0;
    if (!inBody && !inTitle) return 0;
    total += inverseDocumentFrequency(word) *
      (saturation(inBody, entry.length) + TITLE_WEIGHT * saturation(inTitle, entry.length));
  }
  return total;
}

function search(words, limit = 20) {
  const seen = new Set();
  return library
    .map((entry) => ({ entry, value: scoreEntry(entry, words) }))
    .filter((hit) => hit.value > 0)
    .sort((left, right) => right.value - left.value)
    .filter((hit) => {
      if (seen.has(hit.entry.row.href)) return false;
      seen.add(hit.entry.row.href);
      return true;
    })
    .slice(0, limit);
}

function readableLines(text) {
  const lines = (text || "").split("\n").filter((line) => {
    const words = line.match(/[A-Za-z][A-Za-z'-]+/g) || [];
    return words.length >= 6;
  });
  const joined = lines.length ? lines.join(" ") : (text || "").replace(/\s+/g, " ");
  return joined.replace(/(\s*\|\s*)+/g, " ").replace(/\s+/g, " ").trim();
}

function snippet(text, words) {
  const flat = readableLines(text);
  const low = flat.toLowerCase();
  let at = -1;
  for (const word of words) {
    const found = low.indexOf(word);
    if (found >= 0 && (at < 0 || found < at)) at = found;
  }
  if (at < 0) return flat.slice(0, 200);
  const start = Math.max(0, at - 70);
  return (start > 0 ? "… " : "") + flat.slice(start, start + 220) + " …";
}

function escape(text) {
  return text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function runSearch(event) {
  if (event) event.preventDefault();
  const box = document.getElementById("q");
  const target = document.getElementById("results");
  const recent = document.getElementById("recent");
  const heading = document.getElementById("recent-head");
  if (!box || !target) return false;
  const words = tokens(box.value).filter((word) => !STOP.has(word));
  const searching = words.length > 0;
  if (recent) recent.style.display = searching ? "none" : "";
  if (heading) heading.textContent = searching ? "matches" : "recently kept";
  if (!searching) {
    target.innerHTML = "";
    return false;
  }
  const hits = search(words);
  if (!hits.length) {
    target.innerHTML = '<p class="empty">Nothing saved mentions that.</p>';
    return false;
  }
  target.innerHTML = hits.map(({ entry }) => {
    const row = entry.row;
    return '<li class="row"><a class="title" href="' + row.href + '">' + escape(row.title) + "</a>" +
      '<p class="snip">' + escape(snippet(row.text, words)) + "</p>" +
      '<p class="meta">' + escape(row.site) + " · " + row.words + " words · " +
      row.confidence + " confidence</p></li>";
  }).join("");
  return false;
}

function load() {
  const stamp = (typeof window !== "undefined" && window.DOGEAR_STAMP) || "";
  return fetch(stamp ? "data.json?v=" + stamp : "data.json")
    .then((response) => response.json())
    .then((rows) => indexRows(rows));
}

if (typeof document !== "undefined") {
  load().then(() => {
    const box = document.getElementById("q");
    if (box) box.addEventListener("input", () => runSearch(null));
  });
}

if (typeof module !== "undefined" && module.exports) {
  module.exports = { tokens, indexRows, search, scoreEntry, snippet, runSearch };
}
