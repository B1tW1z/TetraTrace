// TetraTrace — b1tw1z:3
// Pure helpers shared by the case views (dashboard, timeline, custody) and the
// case assistant: severity levels, digest parsing, source names, histogram buckets.
import dayjs from "dayjs";
import { zoneName, shortLabel } from "@/utils/timeZone";

export const LEVELS = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"];
const RANK = { CRITICAL: 4, HIGH: 3, MEDIUM: 2, LOW: 1, INFO: 0 };

/** Task priority (5..80) to its level name; same thresholds as the server. */
export function priorityLevel(priority) {
  const p = Number(priority) || 0;
  if (p >= 80) return "CRITICAL";
  if (p >= 40) return "HIGH";
  if (p >= 20) return "MEDIUM";
  if (p >= 10) return "LOW";
  return "INFO";
}

export function severityRank(level) {
  return RANK[String(level || "").toUpperCase()] ?? 0;
}

/** "qwen2.5:0.5b" -> "Qwen2.5 0.5B". */
export function modelLabel(model) {
  if (!model) return "";
  const [name, tag] = String(model).split(":");
  const nice = name.charAt(0).toUpperCase() + name.slice(1);
  return tag ? `${nice} ${tag.toUpperCase()}` : nice;
}

/** The active model of the system config, or "" when none is configured. */
export function activeModel(systemConfig) {
  const llm = systemConfig?.active_llms?.[0];
  return llm?.config?.model || llm?.display_name || "";
}

function escapeHtml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

/** Escape everything, then turn **bold** into <b>. Safe for v-html. */
export function renderBold(text) {
  return escapeHtml(text).replace(/\*\*([^*\n]+?)\*\*/g, "<b>$1</b>");
}

/** "TetraTrace Log Analysis: Log rules" -> "Log Analysis". */
export function shortTask(name) {
  return String(name || "").replace(/^TetraTrace\s+/, "").trim() || "TetraTrace";
}

export function shortSource(source) {
  const short = shortTask(source);
  const head = short.split(":")[0].trim();
  return head || short;
}

const SOURCE_ICONS = [
  [/suricata|ids\b/i, "mdi-shield-alert-outline"],
  [/log/i, "mdi-text-box-outline"],
  [/disk|partition|filesystem/i, "mdi-harddisk"],
  [/extract/i, "mdi-folder-zip-outline"],
  [/network|pcap|capture/i, "mdi-lan"],
  [/email|mail/i, "mdi-email-outline"],
  [/document|office|pdf/i, "mdi-file-document-outline"],
  [/clamav|malware|yara/i, "mdi-bug-outline"],
  [/metadata|exif/i, "mdi-tag-outline"],
  [/ioc/i, "mdi-crosshairs-gps"],
  [/memory/i, "mdi-memory"],
  [/assistant|ollama|llm/i, "mdi-message-text-outline"],
];

export function sourceIcon(source) {
  const hit = SOURCE_ICONS.find(([re]) => re.test(source || ""));
  return hit ? hit[1] : "mdi-cog-outline";
}

/**
 * Parse the grounded digest the assistant returns in `details`:
 *   Overall: CRITICAL across 7 workflow(s) and 42 task(s); 0 failed, 0 still running.
 *   - [CRITICAL] <task> in <workflow>: <summary>
 *   - ... and 9 more finding(s) at MEDIUM or above.
 *   - Failed: <task> (<workflow>)
 *   - Nothing at MEDIUM or above: ...
 */
export function parseDigest(details) {
  const out = { overall: "", findings: [], more: 0, notes: [] };
  for (const raw of String(details || "").split("\n")) {
    const line = raw.trim();
    if (!line) continue;
    if (line.startsWith("Overall:")) {
      out.overall = line;
      continue;
    }
    const body = line.replace(/^-\s*/, "");
    let m = body.match(/^\[([A-Z]+)\]\s+(.*)$/);
    if (m) {
      const rest = m[2];
      const at = rest.indexOf(" in ");
      let task = rest;
      let workflow = "";
      let summary = "";
      if (at > 0) {
        task = rest.slice(0, at);
        const tail = rest.slice(at + 4);
        const cut = tail.lastIndexOf(": ");
        if (cut > 0) {
          workflow = tail.slice(0, cut);
          summary = tail.slice(cut + 2);
        } else {
          workflow = tail;
        }
      }
      out.findings.push({ level: m[1], task: shortTask(task), workflow, summary, text: rest });
      continue;
    }
    m = body.match(/^\.\.\. and (\d+) more finding/);
    if (m) {
      out.more = Number(m[1]);
      continue;
    }
    m = body.match(/^Failed:\s*(.*)$/);
    if (m) {
      out.findings.push({ level: "FAILED", task: shortTask(m[1]), workflow: "", summary: "task failed", text: m[1] });
      continue;
    }
    out.notes.push(body);
  }
  return out;
}

/** True if the text looks like a digest (the server falls back to it without a model). */
export function looksLikeDigest(text) {
  return /^Overall:/.test(String(text || "").trim()) && /\n- /.test(String(text || ""));
}

/** Filter timeline events by sources (short names), levels and a text query. */
export function filterEvents(events, { sources = null, levels = null, query = "", window = null } = {}) {
  const q = String(query || "").trim().toLowerCase();
  return (events || []).filter((e) => {
    if (sources && sources.size && !sources.has(shortSource(e.source))) return false;
    if (levels && !levels.has(e.severity)) return false;
    if (window) {
      const t = Date.parse(e.time);
      if (t < window[0] || t >= window[1]) return false;
    }
    if (q) {
      const hay = `${e.text} ${e.file || ""} ${e.source || ""} ${e.workflow || ""}`.toLowerCase();
      if (!hay.includes(q)) return false;
    }
    return true;
  });
}

/** Counts per key, e.g. countBy(events, e => e.severity). */
export function countBy(items, key) {
  const out = {};
  for (const item of items || []) {
    const k = key(item);
    out[k] = (out[k] || 0) + 1;
  }
  return out;
}

const UNITS = ["hour", "day", "week", "month", "year"];

/**
 * Bucket events by the finest unit (hour, day, week, month, year) that keeps
 * at most `maxBuckets` non-empty buckets. Empty stretches are skipped, and a
 * bucket after a gap is marked with `gap: true` so the chart can show a break.
 * Bucket boundaries follow the user's time zone.
 */
export function bucketEvents(events, zone, maxBuckets = 64) {
  if (!events || !events.length) return { unit: "hour", buckets: [] };
  const tz = zoneName(zone);
  const local = events.map((e) => ({ e, d: dayjs.utc(e.time).tz(tz) }));
  for (const unit of UNITS) {
    const map = new Map();
    for (const { e, d } of local) {
      const start = d.startOf(unit);
      const key = start.valueOf();
      let b = map.get(key);
      if (!b) {
        b = { start: key, end: start.add(1, unit).valueOf(), label: start, total: 0, CRITICAL: 0, HIGH: 0, MEDIUM: 0, LOW: 0, INFO: 0, events: [] };
        map.set(key, b);
      }
      b.total += 1;
      b.events.push(e);
      b[e.severity] = (b[e.severity] || 0) + 1;
    }
    if (map.size <= maxBuckets || unit === "year") {
      const buckets = [...map.values()].sort((a, b) => a.start - b.start);
      buckets.forEach((b, i) => {
        b.gap = i > 0 && buckets[i - 1].end !== b.start;
        b.top = LEVELS.find((l) => b[l] > 0) || "INFO";
      });
      return { unit, buckets };
    }
  }
  return { unit: "year", buckets: [] };
}

/** Axis label of a bucket for its unit. */
export function bucketLabel(bucket, unit, withYear = false) {
  const d = bucket.label;
  // Hour buckets skip empty stretches, so the axis can jump years: name the year then.
  if (unit === "hour") return d.format(withYear ? "D MMM YYYY HH:00" : "D MMM HH:00");
  if (unit === "day" || unit === "week") return d.format("D MMM YYYY");
  if (unit === "month") return d.format("MMM YYYY");
  return d.format("YYYY");
}

export function inZone(value, zone) {
  return dayjs.utc(value).tz(zoneName(zone));
}

/** "21:45 IST" today, else "26 Dec 21:45". */
export function shortWhen(value, zone, now = Date.now()) {
  if (!value) return "";
  const d = inZone(value, zone);
  const today = dayjs(now).tz(zoneName(zone)).format("YYYY-MM-DD");
  if (d.format("YYYY-MM-DD") === today) return `${d.format("HH:mm")} ${shortLabel(zone)}`;
  return d.format("D MMM HH:mm");
}

/** Verdict for a dashboard case row, in VerdictStamp props. */
export function caseVerdict(row) {
  if (!row) return null;
  if (row.running > 0) return null;
  if (!row.workflows || !row.tasks) return { status: "SUCCESS", hasOutputFiles: false };
  if (row.top_priority >= 40) return { status: "SUCCESS", flagged: true };
  if (row.failed > 0) return { status: "FAILURE" };
  return { status: "SUCCESS" };
}

/** Trigger a browser download of a URL (cookies go with it). */
export function downloadUrl(url) {
  const a = document.createElement("a");
  a.href = url;
  a.rel = "noopener";
  a.download = "";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

/** Stamp label and tone for a custody verification status. */
export function verifyStamp(status) {
  switch (status) {
    case "verified":
      return { label: "Verified", tone: "success" };
    case "MISMATCH":
      return { label: "Mismatch", tone: "error" };
    case "missing":
      return { label: "Missing", tone: "error" };
    case "no recorded hash":
      return { label: "No hash", tone: "warning" };
    default:
      return { label: "Not checked", tone: "muted" };
  }
}

export function formatBytes(bytes) {
  const n = Number(bytes) || 0;
  if (n < 1000) return `${n} B`;
  const units = ["kB", "MB", "GB", "TB"];
  let v = n;
  let i = -1;
  do {
    v /= 1000;
    i += 1;
  } while (v >= 1000 && i < units.length - 1);
  return `${Number(v.toFixed(2))} ${units[i]}`;
}

/**
 * Swimlanes: one lane per source (short name). Each lane holds a cell per
 * histogram bucket that has events from that source, with its count and top level.
 */
export function buildLanes(buckets) {
  const lanes = new Map();
  (buckets || []).forEach((b, i) => {
    for (const e of b.events || []) {
      const name = shortSource(e.source);
      let lane = lanes.get(name);
      if (!lane) {
        lane = { name, icon: sourceIcon(name), count: 0, cells: new Map() };
        lanes.set(name, lane);
      }
      lane.count += 1;
      let cell = lane.cells.get(i);
      if (!cell) {
        cell = { i, count: 0, top: "INFO", events: [] };
        lane.cells.set(i, cell);
      }
      cell.count += 1;
      cell.events.push(e);
      if (severityRank(e.severity) > severityRank(cell.top)) cell.top = e.severity;
    }
  });
  return [...lanes.values()]
    .map((lane) => ({ ...lane, cells: [...lane.cells.values()] }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name));
}
