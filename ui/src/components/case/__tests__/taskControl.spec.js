// TetraTrace — b1tw1z:3 · QA pass B: task outcomes, Cancel/Retry eligibility, replaced attempts.
import { describe, it, expect } from "vitest";
import {
  canCancel,
  canRetry,
  currentTasks,
  isNotApplicable,
  plural,
  progressCounts,
  taskOutcome,
} from "../taskControl";

const t = (status, extra = {}) => ({ id: 1, uuid: "a", status_short: status, ...extra });

describe("taskControl", () => {
  it("tells a step with no matching input apart from a broken tool", () => {
    expect(isNotApplicable(t("FAILURE", { error_exception: "ValueError('No input files provided to RBCmd.exe.')" }))).toBe(true);
    expect(isNotApplicable(t("FAILURE", { error_exception: "boom" }))).toBe(false);
    expect(isNotApplicable(t("SUCCESS", { error_exception: "No input files provided" }))).toBe(false);
  });

  it.each([
    [t("SUCCESS"), "done"],
    [t("SUCCESS", { task_report: { summary: "FAILED: tool crashed" } }), "failed"],
    [t("FAILURE", { error_exception: "boom" }), "failed"],
    [t("FAILURE", { error_exception: "No input files provided" }), "not_applicable"],
    [t("REVOKED"), "cancelled"],
    [t("PENDING"), "running"],
    [t("PROGRESS"), "running"],
  ])("outcome of %o is %s", (task, outcome) => {
    expect(taskOutcome(task)).toBe(outcome);
  });

  it("offers Cancel only for unfinished tasks and Retry only for failed or cancelled ones", () => {
    expect(["PENDING", "RECEIVED", "STARTED", "PROGRESS"].every((s) => canCancel(t(s)))).toBe(true);
    expect(["SUCCESS", "FAILURE", "REVOKED"].some((s) => canCancel(t(s)))).toBe(false);
    expect(["FAILURE", "REVOKED", "REJECTED"].every((s) => canRetry(t(s)))).toBe(true);
    expect(["SUCCESS", "PROGRESS", "PENDING"].some((s) => canRetry(t(s)))).toBe(false);
    expect(canCancel({ status_short: "PROGRESS" })).toBe(false); // no Task row id yet
  });

  it("leaves out attempts a retry replaced", () => {
    const wf = {
      spec_json: JSON.stringify({ workflow: {}, replaced_tasks: ["aaaa"] }),
      tasks: [{ uuid: "aaaa", status_short: "FAILURE" }, { uuid: "bbbb", status_short: "PENDING" }],
    };
    expect(currentTasks(wf).map((x) => x.uuid)).toEqual(["bbbb"]);
    expect(currentTasks({ spec_json: "not json", tasks: [{ uuid: "x" }] })).toHaveLength(1);
  });

  it("counts cancelled tasks as finished, not running", () => {
    const c = progressCounts([t("SUCCESS"), t("REVOKED"), t("FAILURE", { error_exception: "No input files provided" }), t("FAILURE"), t("STARTED")]);
    expect(c).toEqual({ total: 5, finished: 4, failed: 1, notApplicable: 1, cancelled: 1, running: 1 });
  });

  it("pluralises", () => {
    expect(plural(1, "task")).toBe("1 task");
    expect(plural(0, "task")).toBe("0 tasks");
    expect(plural(2, "match", "matches")).toBe("2 matches");
  });
});
