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
