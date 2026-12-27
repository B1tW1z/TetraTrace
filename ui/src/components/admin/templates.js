// TetraTrace — b1tw1z:3
// Admin > Templates: what a workflow template runs, read from its spec_json.

function walk(node, out) {
  if (!node || typeof node !== "object") return;
  if (Array.isArray(node)) {
    node.forEach((n) => walk(n, out));
    return;
  }
  if (node.type === "task" && node.task_name) out.push(node.task_name);
  if (node.workflow) walk(node.workflow, out);
  if (node.tasks) walk(node.tasks, out);
}

/** Task names in a template's spec, in order (empty for a broken or empty spec). */
export function templateTasks(specJson) {
  let spec;
  try {
    spec = typeof specJson === "string" ? JSON.parse(specJson) : specJson;
  } catch {
    return [];
  }
  const out = [];
  walk(spec, out);
  return out;
}

/** "tetratrace-worker-disk.tasks.analyze" -> "disk"; distinct workers, in order. */
export function templateWorkers(specJson) {
  const seen = [];
  for (const name of templateTasks(specJson)) {
    const worker = name.split(".")[0].replace(/^(tetratrace|openrelik)-worker-/, "");
    if (!seen.includes(worker)) seen.push(worker);
  }
  return seen;
}
