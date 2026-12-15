const stop = new Set(["the", "a", "an", "and", "or", "of", "to", "in", "is", "it", "for", "on", "that"]);
let library = [];

function tokens(text) {
  return (text || "").toLowerCase().match(/[a-z0-9']+/g) || [];
}

function load() {
  return fetch("data.json").then((r) => r.json()).then((rows) => {
    library = rows.map((row) => {
      const counts = new Map();
      tokens(row.text).forEach((word) => counts.set(word, (counts.get(word) || 0) + 1));
      const titleCounts = new Map();
      tokens(row.title).forEach((word) => titleCounts.set(word, (titleCounts.get(word) || 0) + 1));
      return { row, counts, titleCounts };
    });
  });
}

function score(entry, words) {
  let total = 0;
  for (const word of words) {
    const inTitle = entry.titleCounts.get(word) || 0;
    const inText = entry.counts.get(word) || 0;
    if (!inTitle && !inText) return 0;
    total += inTitle * 6 + Math.min(inText, 40);
  }
  return total;
}

function snippet(text, words) {
  const flat = text.replace(/\s+/g, " ");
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

function runSearch(event) {
  if (event) event.preventDefault();
  const box = document.getElementById("q");
  const words = tokens(box.value).filter((word) => !stop.has(word));
  const target = document.getElementById("results");
  const recent = document.getElementById("recent");
  const heading = document.getElementById("recent-head");
  if (!target) return false;
  const searching = words.length > 0;
  if (recent) recent.style.display = searching ? "none" : "";
  if (heading) heading.textContent = searching ? "matches" : "recently kept";
  if (!searching) { target.innerHTML = ""; return false; }
  const hits = library
    .map((entry) => ({ entry, value: score(entry, words) }))
    .filter((hit) => hit.value > 0)
    .sort((a, b) => b.value - a.value)
    .slice(0, 20);
  if (!hits.length) {
    target.innerHTML = '<p class="empty">Nothing saved mentions that.</p>';
    return false;
  }
  target.innerHTML = hits.map(({ entry }) => {
    const row = entry.row;
    return '<li class="row"><a class="title" href="' + row.href + '">' + row.title + "</a>" +
      '<p class="snip">' + snippet(row.text, words).replace(/</g, "&lt;") + "</p>" +
      '<p class="meta">' + row.site + " · " + row.words + " words · " + row.confidence + " confidence</p></li>";
  }).join("");
  return false;
}

load().then(() => {
  const box = document.getElementById("q");
  if (box) box.addEventListener("input", () => runSearch(null));
});
