// TetraTrace — b1tw1z:3
// Task states for Cancel / Retry and for honest counts: a cancelled task is not
// "running", a step that got no file it can read is "not applicable" (not a broken
// tool), and attempts a retry replaced no longer count. Mirrors server/src/lib/
// case_tools.py (task_outcome) and lib/task_control.py.

export const TERMINAL_STATES = ["SUCCESS", "FAILURE", "REVOKED", "REJECTED"];
export const RETRYABLE_STATES = ["FAILURE", "REVOKED", "REJECTED"];
export const CANCELLED_STATES = ["REVOKED", "REJECTED"];

// Upstream workers raise these when a step gets nothing it can analyse
// (LECmd on a case without .lnk files, FLOSS on a script, ...).
const NOT_APPLICABLE_PATTERNS = [
  /No input files provided/i,
  /currently supports the following formats/i,
  /no (?:supported|matching|compatible) (?:input )?files?/i,
];

export function isNotApplicable(task) {
  if (!task || task.status_short !== "FAILURE") return false;
  const text = String(task.error_exception || "");
  return NOT_APPLICABLE_PATTERNS.some((re) => re.test(text));
}

/** done | failed | not_applicable | cancelled | running */
export function taskOutcome(task) {
  if (!task) return "running";
  const status = task.status_short;
  const summary = (task.task_report && task.task_report.summary) || "";
  if (CANCELLED_STATES.includes(status)) return "cancelled";
  if (isNotApplicable(task)) return "not_applicable";
  if (status === "FAILURE" || summary.startsWith("FAILED")) return "failed";
  if (status === "SUCCESS") return "done";
  return "running";
}

/** A task that has a row on the server and has not finished: it can be cancelled. */
export function canCancel(task) {
  return !!(task && task.id && task.status_short && !TERMINAL_STATES.includes(task.status_short));
}

/** A failed or cancelled task: it can be run again. */
export function canRetry(task) {
  return !!(task && task.id && RETRYABLE_STATES.includes(task.status_short));
}

/** Uuids a retry replaced, from spec_json["replaced_tasks"]. */
export function replacedUuids(workflow) {
  if (!workflow || !workflow.spec_json) return new Set();
  try {
    const spec = typeof workflow.spec_json === "string" ? JSON.parse(workflow.spec_json) : workflow.spec_json;
    return new Set((spec && spec.replaced_tasks) || []);
  } catch {
    return new Set();
  }
}

const hex = (uuid) => String(uuid || "").replaceAll("-", "");

/** The workflow's tasks without the attempts a retry replaced. */
export function currentTasks(workflow) {
  const tasks = (workflow && workflow.tasks) || [];
  const replaced = replacedUuids(workflow);
  if (!replaced.size) return tasks;
  return tasks.filter((t) => !replaced.has(hex(t.uuid)));
}

/** Counts for a progress line: total, finished, failed, notApplicable, cancelled, running. */
export function progressCounts(tasks) {
  const counts = { total: tasks.length, finished: 0, failed: 0, notApplicable: 0, cancelled: 0, running: 0 };
  for (const t of tasks) {
    const outcome = taskOutcome(t);
    if (outcome === "running") counts.running += 1;
    else counts.finished += 1;
    if (outcome === "failed") counts.failed += 1;
    if (outcome === "not_applicable") counts.notApplicable += 1;
    if (outcome === "cancelled") counts.cancelled += 1;
  }
  return counts;
}

/** "1 task" / "3 tasks". */
export function plural(n, word, many = `${word}s`) {
  return `${n} ${n === 1 ? word : many}`;
}
