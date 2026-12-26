// TetraTrace — b1tw1z:3
// Safe inline rendering for FAQ and Terms text: escape everything first, then
// add only our own tags (<mark> for search hits, <strong> for **bold**,
// <code> for `code`). Nothing from the source text can become markup.

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function escapeHtml(text) {
  return String(text ?? "").replace(/[&<>"']/g, (c) => ESCAPES[c]);
}

function escapeRegExp(text) {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// Escaped text with every case-insensitive hit of `query` wrapped in <mark>.
export function highlight(text, query) {
  const raw = String(text ?? "");
  const q = (query || "").trim();
  if (!q) return escapeHtml(raw);
  const parts = raw.split(new RegExp(`(${escapeRegExp(q)})`, "gi"));
  return parts
    .map((part, i) => (i % 2 ? `<mark>${escapeHtml(part)}</mark>` : escapeHtml(part)))
    .join("");
}

// Highlighted text plus **bold** and `code`.
export function renderInline(text, query) {
  return highlight(text, query)
    .replace(/\*\*([^*]+?)\*\*/g, "<strong>$1</strong>")
    .replace(/`([^`]+?)`/g, "<code>$1</code>");
}

// Text without the markdown markers, for searching.
export function plainText(text) {
  return String(text ?? "").replace(/\*\*|`/g, "");
}

export function matches(text, query) {
  const q = (query || "").trim().toLowerCase();
  return !q || plainText(text).toLowerCase().includes(q);
}

// "How do I upload evidence?" -> "how-do-i-upload-evidence"
export function slugify(text) {
  return String(text ?? "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60);
}
