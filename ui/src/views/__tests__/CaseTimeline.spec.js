// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";

const EVENTS = [
  { time: "2026-12-18T17:11:09+00:00", approximate: false, severity: "HIGH", source: "TetraTrace Email Analysis: Headers", workflow: "Phishing", file: "a.eml-email.txt", text: "Sender authentication failed" },
  { time: "2026-12-18T17:32:15+00:00", approximate: true, severity: "MEDIUM", source: "TetraTrace Log Analysis: Log rules", workflow: "Logs", file: "auth.log-log.txt", text: "37 failed SSH logins for root" },
  { time: "2026-12-18T19:05:00+00:00", approximate: false, severity: "INFO", source: "TetraTrace Log Analysis: Log rules", workflow: "Logs", file: "auth.log-log.txt", text: "sudo by alice" },
  { time: "2026-12-19T20:05:47+00:00", approximate: false, severity: "CRITICAL", source: "TetraTrace Log Analysis: Log rules", workflow: "Logs", file: "1102.evtx-log.txt", text: "Security log cleared" },
  { time: "2026-12-19T21:00:00+00:00", approximate: false, severity: "LOW", source: "TetraTrace Disk Analysis: Partitions", workflow: "Disk", file: "disk.txt", text: "Deleted file" },
];

vi.mock("@/RestApiClient", () => ({
  default: {
    getFolder: vi.fn(() => Promise.resolve({ id: 40, display_name: "Malicious evidence", parent: null })),
    getCaseTimeline: vi.fn(() => Promise.resolve({ events: EVENTS, total: 5, truncated: false })),
    caseExportUrl: vi.fn(() => "http://api/export.zip"),
  },
}));

import CaseTimeline from "../CaseTimeline.vue";
import { useUserSettings } from "@/composables/useUserSettings";

const vuetify = createVuetify({ components, directives });

async function mountTimeline() {
  const wrapper = mount(CaseTimeline, {
    props: { folderId: "40" },
    global: {
      plugins: [vuetify],
      stubs: {
        RouterLink: { props: ["to"], template: "<a><slot /></a>" },
        CaseHeader: { template: "<div class='hdr'><slot name='actions' /></div>" },
      },
    },
  });
  await flushPromises();
  return wrapper;
}

const rowTexts = (w) => w.findAll(".ev .txt").map((e) => e.text());
const chip = (w, label) => w.findAll(".tchip").find((c) => c.text().startsWith(label));

describe("CaseTimeline", () => {
  beforeEach(() => {
    localStorage.removeItem("tetratrace-timeline-view");
    useUserSettings().settings.TimeZone = "UTC";
  });

  it("hides LOW and INFO by default and can show them", async () => {
    const wrapper = await mountTimeline();
    expect(rowTexts(wrapper)).toEqual(["Sender authentication failed", "37 failed SSH logins for root", "Security log cleared"]);
    expect(wrapper.text()).toContain("LOW and INFO hidden (2)");
    await wrapper.findAll(".more a").find((a) => a.text() === "show them").trigger("click");
    expect(rowTexts(wrapper)).toHaveLength(5);
  });

  it("groups by day in the chosen zone and marks approximate times", async () => {
    const wrapper = await mountTimeline();
    const days = wrapper.findAll(".day");
    expect(days.map((d) => d.text().slice(0, 15))).toEqual(["Fri 18 Dec 2026", "Sat 19 Dec 2026"]);
    expect(days[0].text()).toContain("2 of 3 shown · MEDIUM and above");
    expect(wrapper.findAll(".ev time")[1].text()).toBe("~17:32:15");
    expect(wrapper.find(".ev .file").text()).toBe("a.eml-email.txt");
  });

  it("filters by source chip with faceted counts", async () => {
    const wrapper = await mountTimeline();
    expect(chip(wrapper, "Log Analysis").text()).toContain("2");
    await chip(wrapper, "Log Analysis").trigger("click");
    expect(rowTexts(wrapper)).toEqual(["37 failed SSH logins for root", "Security log cleared"]);
    await chip(wrapper, "All").trigger("click");
    expect(rowTexts(wrapper)).toHaveLength(3);
  });

  it("toggles severities", async () => {
    const wrapper = await mountTimeline();
    await chip(wrapper, "MEDIUM").trigger("click");
    expect(rowTexts(wrapper)).toEqual(["Sender authentication failed", "Security log cleared"]);
  });

  it("filters by text and highlights the match", async () => {
    const wrapper = await mountTimeline();
    wrapper.vm.query = "root";
    await flushPromises();
    expect(rowTexts(wrapper)).toEqual(["37 failed SSH logins for root"]);
    expect(wrapper.find(".ev mark").text()).toBe("root");
  });

  it("draws a histogram and narrows the list with the brush", async () => {
    const wrapper = await mountTimeline();
    const bars = wrapper.findAll(".hist .bar");
    expect(bars.length).toBeGreaterThan(1);
    wrapper.vm.brushStart(0);
    wrapper.vm.brushEnd();
    await flushPromises();
    expect(rowTexts(wrapper)).toEqual(["Sender authentication failed", "37 failed SSH logins for root"]);
    expect(wrapper.find(".range .clear").exists()).toBe(true);
    await wrapper.find(".range .clear").trigger("click");
    expect(rowTexts(wrapper)).toHaveLength(3);
  });

  it("switches to swimlanes and remembers the view", async () => {
    const wrapper = await mountTimeline();
    wrapper.vm.view = "swimlanes";
    await flushPromises();
    expect(localStorage.getItem("tetratrace-timeline-view")).toBe("swimlanes");
    expect(wrapper.find(".ev").exists()).toBe(false);
    const lanes = wrapper.findAll(".sw .lb").map((l) => l.text());
    expect(lanes[0]).toContain("Log Analysis");
    expect(wrapper.findAll(".tbl-card tbody tr")).toHaveLength(3);
    // The most severe event is preselected in the detail panel.
    expect(wrapper.find(".det h3").text()).toBe("Security log cleared");
    await wrapper.findAll(".tbl-card tbody tr")[0].trigger("click");
    expect(wrapper.find(".det h3").text()).toBe("Sender authentication failed");
    wrapper.unmount();
    const again = await mountTimeline();
    expect(again.vm.view).toBe("swimlanes");
  });
});
