import { describe, it, expect } from "vitest";
import { mount } from "@vue/test-utils";
import VerdictStamp from "../VerdictStamp.vue";

const stamp = (props) => mount(VerdictStamp, { props });

describe("VerdictStamp", () => {
  it("shows nothing while a task is running", () => {
    expect(stamp({ status: "PROGRESS" }).find(".verdict-stamp").exists()).toBe(false);
  });

  it.each([
    [{ status: "FAILURE" }, "Failed"],
    [{ status: "SUCCESS", reportSummary: "FAILED: 1 of 1 image(s) could not be analysed" }, "Failed"],
    [{ status: "SUCCESS", flagged: true }, "Flagged"],
    [{ status: "SUCCESS", hasOutputFiles: false }, "No output"],
    [{ status: "SUCCESS", reportSummary: "SUCCESS: 2 file(s) scanned" }, "Complete"],
  ])("maps %o to %s", (props, label) => {
    expect(stamp(props).text()).toBe(label);
  });

  it("does not animate tasks that were already finished on load", () => {
    expect(stamp({ status: "SUCCESS" }).classes()).not.toContain("landing");
  });

  it("animates when a running task finishes", async () => {
    const wrapper = stamp({ status: "PROGRESS" });
    await wrapper.setProps({ status: "SUCCESS", flagged: true });
    expect(wrapper.find(".verdict-stamp").classes()).toContain("landing");
  });
});

// TetraTrace — b1tw1z:3 · QA pass B: a step with no input it can read, and a cancelled task.
describe("VerdictStamp (QA pass B)", () => {
  it.each([
    [{ status: "FAILURE", errorException: "ValueError('No input files provided to LECmd.exe.')" }, "Not applicable"],
    [{ status: "FAILURE", errorException: "RuntimeError('FLOSS currently supports the following formats ...: PE')" }, "Not applicable"],
    [{ status: "FAILURE", errorException: "RuntimeError('segfault')" }, "Failed"],
    [{ status: "REVOKED" }, "Cancelled"],
    [{ status: "REJECTED" }, "Cancelled"],
  ])("maps %o to %s", (props, label) => {
    const wrapper = stamp(props);
    expect(wrapper.text()).toBe(label);
  });

  it("uses the muted tone for not applicable and cancelled", () => {
    expect(stamp({ status: "REVOKED" }).classes()).toContain("verdict-muted");
    expect(stamp({ status: "FAILURE", errorException: "No input files provided" }).classes()).toContain("verdict-muted");
  });
});
