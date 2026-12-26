// TetraTrace — b1tw1z:3
// Turns the server's OpenAPI document (GET /api/v1/openapi.json) into what the
// API page shows: operations grouped by tag, readable types, request body
// fields with $ref resolved, and a curl example for each endpoint.

export const METHODS = ["get", "post", "put", "patch", "delete"];

// Parameters every browser request may carry; API clients never need them.
const HIDDEN_PARAMS = new Set(["header:x-csrf-token", "cookie:csrf_token"]);

const TAG_LABELS = {
  users: "Users & API keys",
  groups: "Groups",
  configs: "Configuration",
  files: "Files",
  folders: "Cases & folders",
  workflows: "Workflows",
  taskqueue: "Task queue",
  metrics: "Metrics",
  admin: "Admin",
  assistant: "Assistant",
  cases: "Case tools",
  dashboard: "Dashboard",
  reference: "API reference",
};

export function tagLabel(tag) {
  if (TAG_LABELS[tag]) return TAG_LABELS[tag];
  const text = String(tag || "other").replace(/[-_]+/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// "#/components/schemas/Workflow" -> the schema object (or {} when missing).
export function resolveRef(spec, ref) {
  if (typeof ref !== "string" || !ref.startsWith("#/")) return {};
  let node = spec;
  for (const part of ref.slice(2).split("/")) {
    node = node?.[part.replace(/~1/g, "/").replace(/~0/g, "~")];
    if (node === undefined) return {};
  }
  return node;
}

export function refName(ref) {
  return String(ref || "").split("/").pop();
}

// Follow $ref chains (with a guard against loops).
export function deref(spec, schema, seen = new Set()) {
  let node = schema || {};
  while (node.$ref && !seen.has(node.$ref)) {
    seen.add(node.$ref);
    node = resolveRef(spec, node.$ref);
  }
  return node;
}

// The non-null branches of anyOf/oneOf, and whether null is allowed.
function variants(schema) {
  const list = schema.anyOf || schema.oneOf;
  if (!Array.isArray(list)) return { list: null, nullable: false };
  return { list: list.filter((s) => s?.type !== "null"), nullable: list.some((s) => s?.type === "null") };
}

// A short, readable type: "integer", "string | null", "array<integer>", "WorkflowResponse".
export function typeLabel(spec, schema, depth = 0) {
  if (!schema || depth > 6) return "any";
  if (schema.$ref) return refName(schema.$ref);
  const { list, nullable } = variants(schema);
  if (list) {
    const inner = list.length ? list.map((s) => typeLabel(spec, s, depth + 1)).join(" | ") : "any";
    return nullable ? `${inner} | null` : inner;
  }
  if (schema.allOf?.length === 1) return typeLabel(spec, schema.allOf[0], depth + 1);
  if (schema.enum) return schema.enum.map((v) => JSON.stringify(v)).join(" | ");
  if (schema.type === "array") return `array<${typeLabel(spec, schema.items, depth + 1)}>`;
  if (schema.type === "string" && schema.format === "binary") return "file";
  if (schema.type === "string" && schema.format) return `string (${schema.format})`;
  if (schema.type) return schema.type;
  if (schema.properties) return "object";
  return "any";
}

// Fields of an object schema, one level deep.
export function schemaFields(spec, schema) {
  const node = deref(spec, schema);
  const props = node.properties || {};
  const required = new Set(node.required || []);
  return Object.entries(props).map(([name, prop]) => ({
    name,
    type: typeLabel(spec, prop),
    required: required.has(name),
    description: prop.description || "",
    default: prop.default === undefined ? undefined : JSON.stringify(prop.default),
  }));
}

// A JSON skeleton for a schema: placeholders typed like the fields.
export function exampleFor(spec, schema, depth = 0, seen = new Set()) {
  if (!schema || depth > 4) return null;
  if (schema.$ref) {
    if (seen.has(schema.$ref)) return {};
    const next = new Set(seen).add(schema.$ref);
    return exampleFor(spec, resolveRef(spec, schema.$ref), depth, next);
  }
  if (schema.example !== undefined) return schema.example;
  if (schema.default !== undefined && schema.default !== null) return schema.default;
  const { list } = variants(schema);
  if (list) return list.length ? exampleFor(spec, list[0], depth, seen) : null;
  if (schema.allOf?.length) return exampleFor(spec, schema.allOf[0], depth, seen);
  if (schema.enum) return schema.enum[0];
  switch (schema.type) {
    case "integer":
    case "number":
      return 0;
    case "boolean":
      return false;
    case "string":
      return schema.format === "date-time" ? "2026-01-01T00:00:00Z" : "string";
    case "array":
      return schema.items ? [exampleFor(spec, schema.items, depth + 1, seen)] : [];
    default: {
      if (!schema.properties) return {};
      const out = {};
      for (const [name, prop] of Object.entries(schema.properties)) {
        out[name] = exampleFor(spec, prop, depth + 1, seen);
      }
      return out;
    }
  }
}

function slug(text) {
  return String(text)
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

function parseParameters(spec, op, pathItem) {
  const merged = new Map();
  for (const raw of [...(pathItem.parameters || []), ...(op.parameters || [])]) {
    const p = deref(spec, raw);
    if (!p.name || HIDDEN_PARAMS.has(`${p.in}:${p.name.toLowerCase()}`)) continue;
    merged.set(`${p.in}:${p.name}`, {
      name: p.name,
      in: p.in,
      required: !!p.required || p.in === "path",
      type: typeLabel(spec, p.schema),
      description: p.description || "",
      default: p.schema?.default === undefined ? undefined : JSON.stringify(p.schema.default),
    });
  }
  const order = { path: 0, query: 1, header: 2, cookie: 3 };
  return [...merged.values()].sort((a, b) => order[a.in] - order[b.in]);
}

function parseBody(spec, op) {
  const content = deref(spec, op.requestBody).content;
  if (!content) return null;
  const contentType = Object.keys(content)[0];
  const schema = content[contentType]?.schema || {};
  return {
    contentType,
    required: !!op.requestBody.required,
    schemaName: schema.$ref ? refName(schema.$ref) : "",
    fields: schemaFields(spec, schema),
    example: exampleFor(spec, schema),
  };
}

function parseResponses(spec, op) {
  return Object.entries(op.responses || {}).map(([code, raw]) => {
    const res = deref(spec, raw);
    const content = res.content || {};
    const contentType = Object.keys(content)[0] || "";
    const schema = contentType ? content[contentType].schema : null;
    const hasSchema = schema && Object.keys(schema).length > 0;
    return {
      code,
      description: res.description || "",
      contentType,
      type: hasSchema ? typeLabel(spec, schema) : "",
    };
  });
}

// Every operation, in document order.
export function parseOperations(spec) {
  const ops = [];
  const globalSecurity = spec?.security;
  for (const [path, pathItem] of Object.entries(spec?.paths || {})) {
    for (const method of METHODS) {
      const op = pathItem[method];
      if (!op) continue;
      const security = op.security ?? globalSecurity;
      const tag = op.tags?.[0] || "other";
      ops.push({
        id: `op-${slug(op.operationId || `${method}-${path}`)}`,
        method: method.toUpperCase(),
        path,
        tag,
        summary: op.summary || "",
        description: op.description || "",
        deprecated: !!op.deprecated,
        public: !security || security.length === 0,
        parameters: parseParameters(spec, op, pathItem),
        body: parseBody(spec, op),
        responses: parseResponses(spec, op),
      });
    }
  }
  return ops;
}

// Operations grouped by tag, groups in the order their first operation appears.
export function groupByTag(ops) {
  const groups = new Map();
  for (const op of ops) {
    if (!groups.has(op.tag)) groups.set(op.tag, { tag: op.tag, label: tagLabel(op.tag), id: `tag-${slug(op.tag)}`, ops: [] });
    groups.get(op.tag).ops.push(op);
  }
  return [...groups.values()];
}

// Case-insensitive match on method, path, summary, description and tag.
export function matchesOperation(op, query) {
  const words = String(query || "")
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  if (!words.length) return true;
  const hay = [op.method, op.path, op.summary, op.description, op.tag, tagLabel(op.tag)].join(" ").toLowerCase();
  return words.every((w) => hay.includes(w));
}

// "folder_id" -> "FOLDER_ID", "resumableChunkNumber" -> "RESUMABLE_CHUNK_NUMBER"
export function shellVar(name) {
  return String(name)
    .replace(/([a-z0-9])([A-Z])/g, "$1_$2")
    .replace(/[^A-Za-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .toUpperCase();
}

function shellQuote(text) {
  return `'${String(text).replace(/'/g, `'\\''`)}'`;
}

// A curl command for an operation. Path and required query parameters become
// shell variables ($FOLDER_ID); it expects $API and $TOKEN from the quick start.
export function curlFor(op) {
  const path = op.path.replace(/\{([^}]+)\}/g, (_, name) => `$${shellVar(name)}`);
  const query = op.parameters
    .filter((p) => p.in === "query" && p.required)
    .map((p) => `${p.name}=$${shellVar(p.name)}`)
    .join("&");
  const url = `"$API${path}${query ? `?${query}` : ""}"`;
  const lines = [op.method === "GET" ? `curl -s ${url}` : `curl -s -X ${op.method} ${url}`];
  if (!op.public) lines.push(`-H "x-openrelik-access-token: $TOKEN"`);
  const body = op.body;
  if (body?.contentType === "application/json") {
    lines.push(`-H 'Content-Type: application/json'`);
    lines.push(`-d ${shellQuote(JSON.stringify(body.example ?? {}))}`);
  } else if (body?.contentType === "multipart/form-data") {
    for (const field of body.fields) {
      lines.push(field.type === "file" ? `-F "${field.name}=@./evidence.bin"` : `-F "${field.name}=…"`);
    }
  }
  const file = op.path.match(/\/([\w-]+\.(pdf|zip|json|csv))$/);
  if (file) lines.push(`-o ${file[1]}`);
  else if (/\/download(_stream)?$/.test(op.path)) lines.push("-OJ");
  return lines.join(" \\\n  ");
}

// FastAPI docstrings end in Python sections ("Args:", "Returns:",
// "WorkflowCreateRequest (request_body):"). Keep the prose before them, as paragraphs.
export function describe(text) {
  const lines = String(text || "").split("\n");
  const cut = lines.findIndex((line) => /^\s*[A-Z]\w*( \([^)]*\))?:\s*$/.test(line));
  return (cut >= 0 ? lines.slice(0, cut) : lines)
    .join("\n")
    .split(/\n\s*\n/)
    .map((p) => p.replace(/\s+/g, " ").trim())
    .filter(Boolean);
}

// Mirrors server/src/main.py and lib/platform_roles.py: the routers that refuse
// changes from read-only roles, and the POSTs there that only read.
const ROLE_CHECKED_PREFIXES = ["/groups", "/files", "/folders", "/workflows"];
const READ_ONLY_POST_SUFFIXES = ["/search", "/sql/query", "/sql/generate", "/assistant/chat", "/assistant/chat/stream", "/custody/verify"];

// Whether a read-only role (auditor, viewer) gets 403 for this call.
export function isWrite(op) {
  if (["GET", "HEAD", "OPTIONS"].includes(op.method)) return false;
  const path = op.path.replace(/\/$/, "");
  if (!ROLE_CHECKED_PREFIXES.some((p) => path === p || path.startsWith(`${p}/`))) return false;
  return !(op.method === "POST" && READ_ONLY_POST_SUFFIXES.some((s) => path.endsWith(s)));
}

// Who may call it, beyond being signed in.
export function accessNote(op) {
  const path = op.path.replace(/\/$/, "");
  if (op.public) return "";
  if (path.startsWith("/admin/audit")) return "Admins, leads and auditors only.";
  if (path.startsWith("/admin/")) return "Admins only; everyone else gets 403.";
  if (isWrite(op)) return "Read-only roles (auditor, viewer) get 403.";
  return "";
}
