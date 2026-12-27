// TetraTrace — b1tw1z:3 · QA pass B: "Add from evidence share".
import { describe, it, expect, vi } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";

vi.mock("@/RestApiClient", () => ({
  default: {
    browseStorageProvider: vi.fn((provider, path) =>
      Promise.resolve(
        path === "cases"
          ? { provider, path: "cases", entries: [{ name: "disk.img", path: "cases/disk.img", is_dir: false, size: 2048 }], truncated: false }
          : { provider, path: "", entries: [{ name: "cases", path: "cases", is_dir: true, size: null }, { name: "mem.raw", path: "mem.raw", is_dir: false, size: 10 }], truncated: false },
      ),
    ),
    importFromStorageProvider: vi.fn(() => Promise.resolve([{ id: 1, display_name: "disk.img" }])),
  },
}));
import RestApiClient from "@/RestApiClient";
import EvidenceShareDialog from "../EvidenceShareDialog.vue";

const vuetify = createVuetify({ components, directives });
// happy-dom has no visualViewport; Vuetify's dialog overlay positions against it.
globalThis.visualViewport ??= {
  width: 1280, height: 800, offsetLeft: 0, offsetTop: 0, scale: 1,
  addEventListener() {}, removeEventListener() {},
};

describe("EvidenceShareDialog", () => {
  it("browses the share, picks a file and adds it to the case in place", async () => {
    const wrapper = mount(EvidenceShareDialog, {
      props: { modelValue: false, folderId: 84, providers: [{ name: "evidence", display_name: "Evidence share", available: true }] },
      global: { plugins: [vuetify], mocks: { $filters: { formatBytes: (n) => `${n} B` } } },
      attachTo: document.body,
    });
    await wrapper.setProps({ modelValue: true });
    await flushPromises();
    expect(RestApiClient.browseStorageProvider).toHaveBeenCalledWith("evidence", "");
    const rows = () => [...document.querySelectorAll(".listing .row")];
    expect(rows().map((r) => r.textContent.trim())).toEqual(["cases", "mem.raw10 B"]);
    rows()[0].click(); // open the folder
    await flushPromises();
    expect(RestApiClient.browseStorageProvider).toHaveBeenLastCalledWith("evidence", "cases");
    rows().find((r) => r.textContent.includes("disk.img")).click(); // pick the file
    await flushPromises();
    expect(document.body.textContent).toContain("1 file selected");
    [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Add to case").click();
    await flushPromises();
    expect(RestApiClient.importFromStorageProvider).toHaveBeenCalledWith("evidence", 84, ["cases/disk.img"]);
    expect(wrapper.emitted("imported")[0][0]).toHaveLength(1);
    expect(wrapper.emitted("update:modelValue").pop()).toEqual([false]);
    wrapper.unmount();
  });
});
