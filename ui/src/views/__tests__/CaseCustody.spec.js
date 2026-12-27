// TetraTrace — b1tw1z:3
import { describe, it, expect, vi } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";

const CUSTODY = {
  case: { id: 40, name: "Malicious evidence", created: "2026-12-26T17:08:05Z" },
  files: [
    { id: 1, name: "web01.img", size: 35651584, origin: "evidence upload", added: "2026-12-26T17:08:05Z", added_by: "admin", md5: "m1", sha1: "s1", sha256: "a".repeat(64) },
    { id: 2, name: "eicar.com", size: 68, origin: "evidence upload", added: "2026-12-26T17:08:05Z", added_by: "admin", md5: "m2", sha1: "s2", sha256: "b".repeat(64) },
    { id: 3, name: "web01.img-auto.txt", size: 12049, origin: "output of task Disk", added: "2026-12-26T17:08:08Z", added_by: "admin", md5: "m3", sha1: "s3", sha256: "c".repeat(64) },
  ],
  events: [
    { time: "2026-12-26T17:08:05Z", user: "admin", action: "api.write", method: "POST", path: "/api/v1/folders/40/workflows/", status: 200, ip: "10.0.0.1", detail: null },
    { time: "2026-12-26T17:08:11Z", user: "admin", action: "api.write", method: "POST", path: "/api/v1/folders/40/workflows/35/run/", status: 200, ip: "10.0.0.1", detail: null },
  ],
  generated: "2026-12-26T19:45:45Z",
};

vi.mock("@/RestApiClient", () => ({
  default: {
    getFolder: vi.fn(() => Promise.resolve({ id: 40, display_name: "Malicious evidence" })),
    getCaseCustody: vi.fn(() => Promise.resolve(CUSTODY)),
    verifyCaseEvidence: vi.fn(() =>
      Promise.resolve({
        results: [
          { id: 1, name: "web01.img", status: "verified", expected_sha256: "a", actual_sha256: "a" },
          { id: 2, name: "eicar.com", status: "MISMATCH", expected_sha256: "b", actual_sha256: "f".repeat(64) },
        ],
        verified: 1,
        total: 2,
        detail: "1 file changed since upload",
      })
    ),
    caseExportUrl: vi.fn(() => "http://api/export.zip"),
  },
}));

import RestApiClient from "@/RestApiClient";
import CaseCustody from "../CaseCustody.vue";

const vuetify = createVuetify({ components, directives });

async function mountCustody() {
  const wrapper = mount(CaseCustody, {
    props: { folderId: "40" },
    global: {
      plugins: [vuetify],
      stubs: { CaseHeader: { template: "<div class='hdr'><slot name='actions' /></div>" } },
    },
  });
  await flushPromises();
  return wrapper;
}

const fileRows = (w) => w.findAll(".ft tbody tr:not(.detail)");

describe("CaseCustody", () => {
  it("lists evidence files by default and all files on request", async () => {
    const wrapper = await mountCustody();
    expect(fileRows(wrapper)).toHaveLength(2);
    expect(wrapper.text()).toContain("not checked");
    await wrapper.findAll(".seg button")[1].trigger("click");
    expect(fileRows(wrapper)).toHaveLength(3);
  });

  it("verifies evidence and stamps each file", async () => {
    const wrapper = await mountCustody();
    await wrapper.findAll("button").find((b) => b.text() === "Verify evidence").trigger("click");
    await flushPromises();
    expect(RestApiClient.verifyCaseEvidence).toHaveBeenCalledWith("40");
    const stamps = fileRows(wrapper).map((r) => r.find(".status-stamp").text());
    expect(stamps).toEqual(["Verified", "Mismatch"]);
    expect(wrapper.find(".verify-bar").text()).toContain("1 of 2 files in this case matches its recorded");
    expect(wrapper.find(".verify-bar").classes()).toContain("bad");
  });

  it("shows all hashes and the new hash of a mismatch when a row opens", async () => {
    const wrapper = await mountCustody();
    await wrapper.findAll("button").find((b) => b.text() === "Verify evidence").trigger("click");
    await flushPromises();
    await fileRows(wrapper)[1].trigger("click");
    const detail = wrapper.find(".ft tr.detail").text();
    expect(detail).toContain("MD5");
    expect(detail).toContain("m2");
    expect(detail).toContain("f".repeat(64));
  });

  it("filters files by hash", async () => {
    const wrapper = await mountCustody();
    wrapper.vm.fileQuery = "bbbb";
    await flushPromises();
    expect(fileRows(wrapper).map((r) => r.find(".fname").text())).toEqual(["eicar.com"]);
  });

  it("describes the custody log newest first", async () => {
    const wrapper = await mountCustody();
    const items = wrapper.findAll(".log li").map((l) => l.find(".what b").text());
    expect(items).toEqual(["Ran a workflow", "Created a workflow"]);
  });
});
