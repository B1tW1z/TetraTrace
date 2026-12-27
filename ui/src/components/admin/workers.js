// TetraTrace — b1tw1z:3
// Admin > Workers: merge the celery inspection answers (ping, stats, active /
// reserved / scheduled tasks, active queues) into one row per worker.

/** "tetratrace-worker-disk.tasks.analyze" -> "disk · analyze" style short task name. */
export function shortTaskName(name = "") {
  const [queue, , fn] = String(name).split(".");
  const worker = (queue || "").replace(/^(tetratrace|openrelik)-worker-/, "");
  return fn ? `${worker} · ${fn}` : worker || name;
}

/** The worker's readable name: its queue(s) without the common prefix, else the host. */
export function workerLabel(queues, host) {
  const names = (queues || []).filter((q) => q && q !== "celery");
  return names.length ? names.join(", ") : host;
}

function pingedHosts(ping) {
  // ping is a list of {"celery@host": {"ok": "pong"}} (or one merged object).
  const list = Array.isArray(ping) ? ping : ping ? [ping] : [];
  const hosts = new Set();
  for (const entry of list) {
    for (const [host, reply] of Object.entries(entry || {})) {
      if (reply && (reply.ok === "pong" || reply.ok)) hosts.add(host);
    }
  }
  return hosts;
}

function tasksOf(map, host) {
  const tasks = map && Array.isArray(map[host]) ? map[host] : [];
  return tasks;
}

/**
 * One row per worker host:
 * { host, label, queues, answers, busy, active: [{id, name, short, started}], reserved, scheduled,
 *   processed, concurrency, uptime }
 * Sorted: busy first, then by label. `answers` is false for a worker that shows up in some
 * answer but did not reply to the ping.
 */
export function mergeWorkers({ ping, stats, active, reserved, scheduled, queues } = {}) {
  const answered = pingedHosts(ping);
  const hosts = new Set([
    ...answered,
    ...Object.keys(stats || {}),
    ...Object.keys(active || {}),
    ...Object.keys(queues || {}),
  ]);
  const rows = [...hosts].map((host) => {
    const queueNames = tasksOf(queues, host).map((q) => q && q.name).filter(Boolean);
    const stat = (stats || {})[host] || {};
    const processed = Object.values(stat.total || {}).reduce((sum, n) => sum + (Number(n) || 0), 0);
    const activeTasks = tasksOf(active, host).map((t) => ({
      id: t.id,
      name: t.name,
      short: shortTaskName(t.name),
      started: t.time_start ? new Date(t.time_start * 1000).toISOString() : null,
    }));
    return {
      host,
      label: workerLabel(queueNames, host),
      queues: queueNames,
      answers: answered.has(host),
      busy: activeTasks.length > 0,
      active: activeTasks,
      reserved: tasksOf(reserved, host).length,
      scheduled: tasksOf(scheduled, host).length,
      processed,
      concurrency: stat.pool ? stat.pool["max-concurrency"] ?? null : null,
      uptime: typeof stat.uptime === "number" ? stat.uptime : null,
    };
  });
  rows.sort((a, b) => Number(b.busy) - Number(a.busy) || a.label.localeCompare(b.label));
  return rows;
}

/** 986 -> "16 min", 7200 -> "2 h", 200000 -> "2 d". */
export function formatUptime(seconds) {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 60) return `${Math.round(seconds)} s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} h`;
  return `${Math.floor(seconds / 86400)} d`;
}

export function summarize(rows) {
  return {
    total: rows.length,
    answering: rows.filter((r) => r.answers).length,
    busy: rows.filter((r) => r.busy).length,
    activeTasks: rows.reduce((n, r) => n + r.active.length, 0),
    waiting: rows.reduce((n, r) => n + r.reserved + r.scheduled, 0),
  };
}
