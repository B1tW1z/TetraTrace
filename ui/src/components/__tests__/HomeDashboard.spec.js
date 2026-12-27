// TetraTrace — b1tw1z:3
import { describe, it, expect, vi } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";
import { createTestingPinia } from "@pinia/testing";

const DASH = {
  cases: [
    { id: 40, name: "Malicious evidence", workflows: 7, tasks: 42, running: 0, failed: 0, top_priority: 80, last_activity: "2026-12-26T17:09:27Z" },
    { id: 33, name: "Benign evidence", workflows: 6, tasks: 30, running: 0, failed: 0, top_priority: 20, last_activity: "2026-12-26T17:08:03Z" },
    { id: 9, name: "Running case", workflows: 1, tasks: 3, running: 2, failed: 0, top_priority: 0, last_activity: "2026-12-26T17:08:03Z" },
  ],
  flagged: [
    { case_id: 40, case: "Malicious evidence", folder_id: 44, workflow_id: 38, workflow: "Phishing email: email", task: "TetraTrace Email Analysis: Headers", priority: 80, summary: "2 suspicious", time: "2026-12-26T17:08:35Z" },
    { case_id: 40, case: "Malicious evidence", folder_id: 47, workflow_id: 39, workflow: "Network triage", task: "TetraTrace Suricata IDS: IDS alerts", priority: 40, summary: "33 alerts", time: "2026-12-26T17:08:35Z" },
    { case_id: 40, case: "Malicious evidence", folder_id: 47, workflow_id: 39, workflow: "Network triage", task: "TetraTrace Network Analysis", priority: 45, summary: "10 findings", time: "2026-12-26T17:08:35Z" },
  ],
  recent: [
    { time: "2026-12-26T17:09:27Z", case_id: 40, case: "Malicious evidence", folder_id: 47, workflow: "Network triage", task: "TetraTrace Suricata IDS: IDS alerts", priority: 40, status: "SUCCESS" },
  ],
  totals: { workflows: 14, tasks: 75, running: 2, failed: 0 },
  workers: [
    { name: "worker-a", ok: true },
    { name: "worker-b", ok: false },
  ],
};

// The API card loads the endpoint list with plain axios.
vi.mock("axios", () => ({
  default: {
    get: vi.fn(() =>
      Promise.resolve({
        data: [
          { tag: "files", name: "Evidence and files", description: "", endpoints: [{ method: "GET", path: "/api/v1/files/1", summary: "", access: "signed in" }] },
          { tag: "cases", name: "Case tools", description: "", endpoints: [{ method: "GET", path: "/api/v1/cases/1/timeline", summary: "", access: "signed in" }, { method: "GET", path: "/api/v1/cases/1/custody", summary: "", access: "signed in" }] },
        ],
      }),
    ),
  },
}));

vi.mock("@/RestApiClient", () => ({
  default: {
    getDashboard: vi.fn(() => Promise.resolve(DASH)),
    caseExportUrl: vi.fn((id, tz) => `http://api/cases/${id}/export.zip?tz=${tz}`),
  },
}));

import RestApiClient from "@/RestApiClient";
import HomeDashboard from "../HomeDashboard.vue";

const vuetify = createVuetify({ components, directives });

async function mountDash() {
  const wrapper = mount(HomeDashboard, {
    global: {
      plugins: [vuetify, createTestingPinia({ initialState: { user: { user: { username: "analyst" } } } })],
      stubs: { RouterLink: { props: ["to"], template: "<a><slot /></a>" } },
    },
  });
  await flushPromises();
  return wrapper;
}

describe("HomeDashboard", () => {
  it("shows the counters", async () => {
    const wrapper = await mountDash();
    const kpis = wrapper.findAll(".kpi").map((k) => k.text());
    expect(kpis[0]).toContain("Open cases3");
    expect(kpis[1]).toContain("Flagged findings3");
    expect(kpis[1]).toContain("1 critical · 2 high");
    expect(kpis[2]).toContain("73 of 75 tasks done");
    expect(kpis[3]).toContain("1/2");
    expect(kpis[3]).toContain("1 not answering");
    expect(wrapper.find(".kpi.hot").exists()).toBe(true);
  });

  it("lists cases with verdict stamps and a running state", async () => {
    const wrapper = await mountDash();
    const rows = wrapper.findAll("tbody tr");
    expect(rows[0].text()).toContain("Malicious evidence");
    expect(rows[0].text()).toContain("Flagged");
    expect(rows[1].text()).toContain("Complete");
    expect(rows[2].text()).toContain("running");
  });

  it("levels flagged findings by priority", async () => {
    const wrapper = await mountDash();
    expect(wrapper.findAll(".fl .sev-tag").map((t) => t.text())).toEqual(["CRITICAL", "HIGH", "HIGH"]);
    expect(wrapper.find(".fl").text()).toContain("Email Analysis: Headers: 2 suspicious");
  });

  it("exports a case ZIP in one click", async () => {
    const wrapper = await mountDash();
    const click = vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => {});
    await wrapper.find('button[aria-label="Export Malicious evidence as ZIP"]').trigger("click");
    expect(RestApiClient.caseExportUrl).toHaveBeenCalledWith(40, expect.any(String));
    expect(click).toHaveBeenCalled();
    click.mockRestore();
  });

  it("asks for a new case", async () => {
    const wrapper = await mountDash();
    const btn = wrapper.findAll("button").find((b) => b.text() === "New case");
    await btn.trigger("click");
    expect(wrapper.emitted("new-case")).toHaveLength(1);
  });

  it("shows the API card with the endpoint total and categories", async () => {
    const wrapper = await mountDash();
    const card = wrapper.find(".tt-apicard");
    expect(card.find(".total").text()).toContain("3");
    expect(card.findAll(".cat .name").map((n) => n.text())).toEqual(["Case tools", "Evidence and files"]);
    expect(card.text()).toContain("Endpoints by category");
    expect(card.text()).toContain("Your API keys");
  });
});

// TetraTrace — b1tw1z:3 · QA pass B
describe("HomeDashboard (QA pass B)", () => {
  it("writes proper plurals instead of task(s) / case(s)", async () => {
    const wrapper = await mountDash();
    const hello = wrapper.find(".hello").text();
    expect(hello).toContain("2 tasks running");
    expect(hello).toContain("3 open cases");
    expect(hello).not.toContain("(s)");
  });

  it("drops the shared worker prefix from worker tiles but keeps the full name in the tooltip", async () => {
    RestApiClient.getDashboard.mockResolvedValueOnce({
      ...DASH,
      workers: [{ name: "openrelik-worker-bulkextractor", ok: true }, { name: "tetratrace-worker-disk", ok: false }],
    });
    const wrapper = await mountDash();
    const tiles = wrapper.findAll(".wh > div");
    expect(tiles.map((t) => t.find("b").text())).toEqual(["bulkextractor", "disk"]);
    expect(tiles[0].attributes("title")).toBe("openrelik-worker-bulkextractor: ready");
    expect(tiles[1].attributes("title")).toBe("tetratrace-worker-disk: not answering");
  });

  it("says a case without workflows has none yet (it showed a No output stamp)", async () => {
    RestApiClient.getDashboard.mockResolvedValueOnce({
      ...DASH,
      cases: [{ id: 84, name: "QA B Case 1", workflows: 0, tasks: 0, running: 0, failed: 0, top_priority: 0, last_activity: null }],
    });
    const wrapper = await mountDash();
    const row = wrapper.findAll("tbody tr")[0];
    expect(row.text()).toContain("no workflows yet");
    expect(row.find(".verdict-stamp").exists()).toBe(false);
  });
});
