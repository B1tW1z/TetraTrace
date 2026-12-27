// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import {
  activeModel,
  bucketEvents,
  buildLanes,
  caseVerdict,
  countBy,
  filterEvents,
  formatBytes,
  looksLikeDigest,
  modelLabel,
  parseDigest,
  priorityLevel,
  renderBold,
  shortSource,
  shortWhen,
  sourceIcon,
  verifyStamp,
} from "../case/caseUtils";

const DIGEST = [
  "Overall: CRITICAL across 7 workflow(s) and 42 task(s); 0 failed, 0 still running.",
  "- [CRITICAL] TetraTrace Email Analysis: Headers, links, attachments in Phishing email: email: 2 message(s), 2 suspicious",
  "- [HIGH] TetraTrace Malware Analysis in Files: YARA, ClamAV, IOCs, metadata: 2 of 9 file(s) flagged",
  "- [MEDIUM] TetraTrace Log Analysis: Log rules in Log review: logs: 3 log(s) analysed",
  "- ... and 9 more finding(s) at MEDIUM or above.",
  "- Failed: TetraTrace Disk Analysis (Disk image triage: disk)",
].join("\n");

describe("priorityLevel", () => {
  it.each([
    [80, "CRITICAL"],
    [95, "CRITICAL"],
    [40, "HIGH"],
    [79, "HIGH"],
    [20, "MEDIUM"],
    [10, "LOW"],
    [5, "INFO"],
    [0, "INFO"],
    [null, "INFO"],
    ["40", "HIGH"],
  ])("maps %s to %s", (priority, level) => {
    expect(priorityLevel(priority)).toBe(level);
  });
});

describe("parseDigest", () => {
  const d = parseDigest(DIGEST);

  it("reads the overall line", () => {
    expect(d.overall).toMatch(/^Overall: CRITICAL across 7 workflow/);
  });

  it("splits task, workflow and summary even when names contain colons", () => {
    expect(d.findings[0]).toMatchObject({
      level: "CRITICAL",
      task: "Email Analysis: Headers, links, attachments",
      workflow: "Phishing email: email",
      summary: "2 message(s), 2 suspicious",
    });
    expect(d.findings[1]).toMatchObject({
      level: "HIGH",
      task: "Malware Analysis",
      workflow: "Files: YARA, ClamAV, IOCs, metadata",
      summary: "2 of 9 file(s) flagged",
    });
  });

  it("counts the findings left out and reads failed tasks", () => {
    expect(d.more).toBe(9);
    expect(d.findings.at(-1)).toMatchObject({ level: "FAILED", summary: "task failed" });
    expect(d.findings).toHaveLength(4);
  });

  it("keeps other lines as notes and copes with nothing", () => {
    const q = parseDigest("Overall: INFO across 1 workflow(s) and 2 task(s); 0 failed, 0 still running.\n- Nothing at MEDIUM or above: only informational results.");
    expect(q.findings).toEqual([]);
    expect(q.notes[0]).toMatch(/^Nothing at MEDIUM/);
    expect(parseDigest(null)).toEqual({ overall: "", findings: [], more: 0, notes: [] });
  });

  it("recognises a reply that is the digest itself", () => {
    expect(looksLikeDigest(DIGEST)).toBe(true);
    expect(looksLikeDigest("The most severe result is CRITICAL.")).toBe(false);
  });
});

describe("renderBold", () => {
  it("turns **x** into bold", () => {
    expect(renderBold("A **Flagged** stamp")).toBe("A <b>Flagged</b> stamp");
  });

  it("escapes HTML before adding tags", () => {
    const out = renderBold('<img src=x onerror="alert(1)"> **<script>**');
    expect(out).not.toContain("<img");
    expect(out).not.toContain("<script>");
    expect(out).toContain("&lt;img");
    expect(out).toContain("<b>&lt;script&gt;</b>");
  });
});

describe("model helpers", () => {
  it("labels the model", () => {
    expect(modelLabel("qwen2.5:0.5b")).toBe("Qwen2.5 0.5B");
    expect(modelLabel("llama3")).toBe("Llama3");
    expect(modelLabel("")).toBe("");
  });

  it("finds the active model", () => {
    expect(activeModel({ active_llms: [{ name: "ollama", config: { model: "qwen2.5:0.5b" } }] })).toBe("qwen2.5:0.5b");
    expect(activeModel({ active_llms: [] })).toBe("");
    expect(activeModel(null)).toBe("");
  });
});

describe("sources", () => {
  it("shortens task names to a source", () => {
    expect(shortSource("TetraTrace Log Analysis: Log rules")).toBe("Log Analysis");
    expect(shortSource("TetraTrace Suricata IDS: IDS alerts")).toBe("Suricata IDS");
    expect(shortSource("Extract files from disk images: Extract artifacts")).toBe("Extract files from disk images");
    expect(shortSource("TetraTrace")).toBe("TetraTrace");
  });

  it("picks an icon per source", () => {
    expect(sourceIcon("Suricata IDS")).toBe("mdi-shield-alert-outline");
    expect(sourceIcon("Log Analysis")).toBe("mdi-text-box-outline");
    expect(sourceIcon("Something else")).toBe("mdi-cog-outline");
  });
});

const EVENTS = [
  { time: "2026-12-18T17:11:09+00:00", severity: "HIGH", source: "TetraTrace Email Analysis", file: "a.eml-email.txt", text: "Sender auth failed", workflow: "Phishing" },
  { time: "2026-12-18T17:32:15+00:00", severity: "MEDIUM", source: "TetraTrace Log Analysis: Log rules", file: "auth.log-log.txt", text: "37 failed SSH logins for root", workflow: "Logs" },
  { time: "2026-12-18T19:05:00+00:00", severity: "INFO", source: "TetraTrace Log Analysis: Log rules", file: "auth.log-log.txt", text: "sudo by alice", workflow: "Logs" },
  { time: "2026-12-19T20:05:47+00:00", severity: "CRITICAL", source: "TetraTrace Log Analysis: Log rules", file: "1102.evtx-log.txt", text: "Security log cleared", workflow: "Logs" },
  { time: "2019-03-03T09:20:28+00:00", severity: "LOW", source: "TetraTrace Disk Analysis: Partitions", file: "disk.txt", text: "Old file", workflow: "Disk" },
];

describe("filterEvents", () => {
  it("filters by level", () => {
    expect(filterEvents(EVENTS, { levels: new Set(["CRITICAL", "HIGH"]) }).map((e) => e.severity)).toEqual(["HIGH", "CRITICAL"]);
  });

  it("filters by short source name", () => {
    expect(filterEvents(EVENTS, { sources: new Set(["Log Analysis"]) })).toHaveLength(3);
    expect(filterEvents(EVENTS, { sources: new Set() })).toHaveLength(5);
  });

  it("filters by text in the event, file, source or workflow", () => {
    expect(filterEvents(EVENTS, { query: "ROOT" })).toHaveLength(1);
    expect(filterEvents(EVENTS, { query: "1102.evtx" })).toHaveLength(1);
    expect(filterEvents(EVENTS, { query: "disk" })).toHaveLength(1);
  });

  it("filters by a time window [start, end)", () => {
    const w = [Date.parse("2026-12-18T17:00:00Z"), Date.parse("2026-12-18T17:32:15Z")];
    expect(filterEvents(EVENTS, { window: w })).toHaveLength(1);
  });

  it("counts by key", () => {
    expect(countBy(EVENTS, (e) => e.severity)).toEqual({ HIGH: 1, MEDIUM: 1, INFO: 1, CRITICAL: 1, LOW: 1 });
  });
});

describe("bucketEvents", () => {
  it("uses hours when they fit, in the chosen zone", () => {
    const { unit, buckets } = bucketEvents(EVENTS.slice(0, 4), "UTC");
    expect(unit).toBe("hour");
    expect(buckets.map((b) => b.total)).toEqual([2, 1, 1]);
    expect(buckets[0].HIGH).toBe(1);
    expect(buckets[0].top).toBe("HIGH");
    expect(buckets[2].top).toBe("CRITICAL");
    expect(buckets[1].gap).toBe(true); // 17:00 then 19:00: an empty hour skipped
  });

  it("moves to coarser units when there are too many buckets", () => {
    const { unit, buckets } = bucketEvents(EVENTS, "UTC", 3);
    expect(unit).toBe("day");
    expect(buckets).toHaveLength(3);
    expect(buckets[0].label.format("YYYY")).toBe("2019");
  });

  it("follows the time zone for day boundaries", () => {
    // 20:05 UTC on the 19th is 01:35 IST on the 20th.
    const ist = bucketEvents([EVENTS[3]], "Asia/Kolkata", 1);
    expect(ist.buckets[0].label.format("YYYY-MM-DD")).toBe("2026-12-20");
  });

  it("handles no events", () => {
    expect(bucketEvents([], "UTC").buckets).toEqual([]);
  });

  it("builds swimlanes per source with clusters", () => {
    const { buckets } = bucketEvents(EVENTS.slice(0, 4), "UTC");
    const lanes = buildLanes(buckets);
    expect(lanes[0]).toMatchObject({ name: "Log Analysis", count: 3 });
    expect(lanes[0].cells.find((c) => c.i === 2).top).toBe("CRITICAL");
    expect(lanes[1]).toMatchObject({ name: "Email Analysis", count: 1 });
  });
});

describe("case helpers", () => {
  it("chooses a dashboard verdict", () => {
    expect(caseVerdict({ workflows: 2, tasks: 4, running: 1, failed: 0, top_priority: 80 })).toBeNull();
    expect(caseVerdict({ workflows: 2, tasks: 4, running: 0, failed: 0, top_priority: 80 })).toEqual({ status: "SUCCESS", flagged: true });
    expect(caseVerdict({ workflows: 2, tasks: 4, running: 0, failed: 1, top_priority: 20 })).toEqual({ status: "FAILURE" });
    expect(caseVerdict({ workflows: 0, tasks: 0, running: 0, failed: 0, top_priority: 0 })).toEqual({ status: "SUCCESS", hasOutputFiles: false });
    expect(caseVerdict({ workflows: 1, tasks: 3, running: 0, failed: 0, top_priority: 20 })).toEqual({ status: "SUCCESS" });
  });

  it("maps verification statuses to stamps", () => {
    expect(verifyStamp("verified")).toEqual({ label: "Verified", tone: "success" });
    expect(verifyStamp("MISMATCH").tone).toBe("error");
    expect(verifyStamp("missing").tone).toBe("error");
    expect(verifyStamp("no recorded hash").tone).toBe("warning");
    expect(verifyStamp(undefined).label).toBe("Not checked");
  });

  it("formats sizes", () => {
    expect(formatBytes(68)).toBe("68 B");
    expect(formatBytes(11680)).toBe("11.68 kB");
    expect(formatBytes(35651584)).toBe("35.65 MB");
  });

  it("shows today's times as clock times", () => {
    const now = Date.parse("2026-12-26T18:00:00Z");
    expect(shortWhen("2026-12-26T17:09:27Z", "UTC", now)).toBe("17:09 UTC");
    expect(shortWhen("2026-12-25T17:09:27Z", "UTC", now)).toBe("25 Dec 17:09");
    expect(shortWhen(null, "UTC", now)).toBe("");
  });
});


// TetraTrace — b1tw1z:3 · QA pass B: hour buckets skip empty stretches, so the axis can
// jump from 2019 to 2026; the labels then name the year.
describe("bucketLabel (QA pass B)", () => {
  it("adds the year to hour labels when asked", async () => {
    const { bucketLabel, inZone } = await import("../case/caseUtils");
    const bucket = { label: inZone("2019-03-03T09:20:00Z", "UTC") };
    expect(bucketLabel(bucket, "hour")).toBe("3 Mar 09:00");
    expect(bucketLabel(bucket, "hour", true)).toBe("3 Mar 2019 09:00");
  });
});
