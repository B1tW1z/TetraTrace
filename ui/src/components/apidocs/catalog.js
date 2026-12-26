// TetraTrace — b1tw1z:3
// "Endpoints by category": GET /api/v1/endpoints (public) returns every
// endpoint grouped and ordered, with the access each needs. Older servers do
// not have it, so the same shape is built from openapi.json as a fallback.
import axios from "axios";
import { isWrite, parseOperations, tagLabel } from "./openapi";
import { apiBaseUrl, openApiUrl } from "./session";

const V1 = "/api/v1";

// Mirrors server/src/lib/endpoint_catalog.py for the fallback.
const CATEGORY_TEXT = {
  folders: ["Cases and folders", "Case folders, subfolders, sharing with users and groups."],
  files: ["Evidence and files", "Upload, download, rename, previews, hashes, summaries, chat and SQL on files."],
  workflows: ["Workflows and templates", "Build, copy, run and inspect workflows; templates; PDF reports."],
  cases: ["Case tools", "Timeline, chain of custody, evidence verification, case export ZIP."],
  dashboard: ["Dashboard", "Home page summary: cases, flagged findings, recent activity, worker health."],
  assistant: ["Assistant", "Built-in FAQ and the local-model case assistant."],
  users: ["Users and API keys", "Your profile, user search, your API keys."],
  groups: ["Groups", "Groups used for sharing cases."],
  admin: ["Administration", "Accounts, roles, approval, password resets, audit log."],
  taskqueue: ["Workers and task queue", "Registered tasks, worker status, active/scheduled/reserved tasks."],
  metrics: ["Metrics", "Prometheus-backed task metrics."],
  configs: ["Configuration", "Server configuration the UI needs (active models, previews)."],
};
const CATEGORY_ORDER = Object.keys(CATEGORY_TEXT);

// How each access value is drawn: a short label and a style.
const ACCESS = {
  public: { kind: "public", label: "Public" },
  "signed in": { kind: "signed", label: "Signed in" },
  "signed in (case access)": { kind: "signed", label: "Case access" },
  "write: admin, lead, analyst": { kind: "write", label: "Write" },
  admin: { kind: "admin", label: "Admin" },
  "admin, lead, auditor": { kind: "audit", label: "Audit readers" },
};

export function accessKind(access) {
  const known = ACCESS[String(access || "").trim().toLowerCase()];
  return known ? { ...known, title: access } : { kind: "other", label: String(access || "—"), title: String(access || "") };
}

function fallbackAccess(op) {
  if (op.public) return "public";
  const path = op.path.replace(/\/$/, "");
  if (path.startsWith("/admin/audit") && op.method === "GET") return "admin, lead, auditor";
  if (path.startsWith("/admin/")) return "admin";
  if (op.method === "GET" || !isWrite(op)) {
    return /\{(folder_id|file_id)\}/.test(op.path) ? "signed in (case access)" : "signed in";
  }
  return "write: admin, lead, analyst";
}

// The catalog shape from parsed OpenAPI operations.
export function catalogFromOps(ops) {
  const byTag = new Map();
  for (const op of ops) {
    if (!byTag.has(op.tag)) byTag.set(op.tag, []);
    byTag.get(op.tag).push({ method: op.method, path: `${V1}${op.path}`, summary: op.summary, access: fallbackAccess(op) });
  }
  const tags = [...byTag.keys()].sort((a, b) => {
    const ia = CATEGORY_ORDER.indexOf(a);
    const ib = CATEGORY_ORDER.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || a.localeCompare(b);
  });
  return tags.map((tag) => ({
    tag,
    name: CATEGORY_TEXT[tag]?.[0] || tagLabel(tag),
    description: CATEGORY_TEXT[tag]?.[1] || "",
    endpoints: byTag.get(tag),
  }));
}

// Keep only well-formed categories and rows; everything becomes a string.
export function normalizeCatalog(data) {
  if (!Array.isArray(data)) return [];
  return data
    .filter((c) => c && Array.isArray(c.endpoints))
    .map((c) => ({
      tag: String(c.tag || c.name || "other"),
      name: String(c.name || c.tag || "Other"),
      description: String(c.description || ""),
      endpoints: c.endpoints
        .filter((e) => e && e.method && e.path)
        .map((e) => ({
          method: String(e.method).toUpperCase(),
          path: String(e.path),
          summary: String(e.summary || ""),
          access: String(e.access || ""),
        })),
    }))
    .filter((c) => c.endpoints.length);
}

// The server's list, or one built from openapi.json (pass `spec` if you have it).
export async function loadCatalog({ spec } = {}) {
  try {
    const response = await axios.get(`${apiBaseUrl()}/endpoints`);
    const categories = normalizeCatalog(response?.data);
    if (categories.length) return { categories, source: "server" };
  } catch {
    // An older server: fall through to openapi.json.
  }
  const doc = spec || (await axios.get(openApiUrl())).data;
  return { categories: catalogFromOps(parseOperations(doc)), source: "openapi" };
}

export function catalogTotal(categories) {
  return categories.reduce((n, c) => n + c.endpoints.length, 0);
}

// The OpenAPI operation id for a catalog row, so a click can open its details.
export function operationIdFor(row, ops) {
  if (!row.path.startsWith(`${V1}/`)) return "";
  const path = row.path.slice(V1.length);
  const op = ops.find((o) => o.method === row.method && (o.path === path || o.path.replace(/\/$/, "") === path.replace(/\/$/, "")));
  return op ? op.id : "";
}

export function matchesRow(row, category, query) {
  const words = String(query || "")
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  if (!words.length) return true;
  // The access label ("Write", "Admin"), so "admin" does not match every write.
  const hay = [row.method, row.path, row.summary, accessKind(row.access).label, category.name].join(" ").toLowerCase();
  return words.every((w) => hay.includes(w));
}
