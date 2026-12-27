// TetraTrace — b1tw1z:3
// Regression tests for the QA pass B fixes: New case dialog, Shared with me, file list
// (zero-byte files, delete confirmation), duplicate upload warning, missing case page,
// and the "Add from evidence share" button.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";
import { createTestingPinia } from "@pinia/testing";

vi.mock("resumablejs", () => ({
  default: class {
    on() {}
    addFiles() {}
    upload() {}
    progress() {
      return 0;
    }
  },
}));
vi.mock("@/RestApiClient", () => ({
  default: {
    getAllFolders: vi.fn(() => Promise.resolve({ folders: [{ id: 1, display_name: "Mine" }], total_count: 1, page: 1, page_size: 40 })),
    getSharedFolders: vi.fn(() => Promise.resolve([{ id: 7, display_name: "Shared case" }, { id: 8, display_name: "Other" }])),
    createFolder: vi.fn(() => Promise.resolve({ id: 99, display_name: "QA" })),
    deleteFile: vi.fn(() => Promise.resolve()),
    deleteFolder: vi.fn(() => Promise.resolve()),
    refreshCsrfToken: vi.fn(() => Promise.resolve("t")),
    getFolder: vi.fn(),
    getFiles: vi.fn(() => Promise.resolve([])),
    getFolders: vi.fn(() => Promise.resolve([])),
    getMyFolderRole: vi.fn(() => Promise.resolve({ role: "Owner" })),
    getStorageProviders: vi.fn(() => Promise.resolve([])),
  },
}));

import RestApiClient from "@/RestApiClient";
import Home from "../Home.vue";
import Folder from "../Folder.vue";
import FolderList from "@/components/FolderList.vue";
import UploadFile from "@/components/UploadFile.vue";

globalThis.visualViewport ??= {
  width: 1280, height: 800, offsetLeft: 0, offsetTop: 0, scale: 1,
  addEventListener() {}, removeEventListener() {},
};

const vuetify = createVuetify({ components, directives });
const bus = { emit: vi.fn(), on: vi.fn(), off: vi.fn() };
const pinia = () => createTestingPinia({ initialState: { user: { user: { id: 1, username: "admin" } } } });

function routeMocks(name, params = {}) {
  return {
    $route: { name, query: {}, params },
    $router: { push: vi.fn(), replace: vi.fn() },
    $eventBus: bus,
    $filters: { formatBytes: (n) => `${n} B`, formatTime: (t) => t },
  };
}

beforeEach(() => {
  vi.clearAllMocks();
  document.body.innerHTML = "";
});

describe("Home case lists", () => {
  const mountHome = (name) =>
    mount(Home, {
      global: {
        plugins: [vuetify, pinia()],
        mocks: routeMocks(name),
        stubs: { HomeDashboard: true, FolderListRoot: { props: ["rootFolders", "emptyText"], template: "<div class='list'>{{ rootFolders.folders.map(f => f.display_name).join(',') }}|{{ emptyText }}</div>" } },
      },
      attachTo: document.body,
    });

  it("Shared with me lists only shared cases and has its own title", async () => {
    const wrapper = mountHome("sharedWithMe");
    await flushPromises();
    expect(RestApiClient.getSharedFolders).toHaveBeenCalled();
    expect(RestApiClient.getAllFolders).not.toHaveBeenCalled();
    expect(wrapper.find("h1").text()).toBe("Shared with me");
    expect(wrapper.find(".list").text()).toContain("Shared case,Other");
    expect(wrapper.text()).not.toContain("New case"); // nothing to create here
    wrapper.unmount();
  });

  it("Cases lists every case under a Cases title", async () => {
    const wrapper = mountHome("myFolders");
    await flushPromises();
    expect(RestApiClient.getAllFolders).toHaveBeenCalled();
    expect(wrapper.find("h1").text()).toBe("Cases");
    expect(wrapper.find(".list").text()).toContain("Mine");
    wrapper.unmount();
  });

  it("New case: blank names are refused and names are trimmed", async () => {
    const wrapper = mountHome("myFolders");
    await flushPromises();
    wrapper.vm.showNewFolderDialog = true;
    await flushPromises();
    expect(document.body.textContent).toContain("New case");
    expect(document.body.textContent).toContain("Case name");
    const create = () => [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Create case");
    wrapper.vm.newFolderForm.name = "   ";
    await flushPromises();
    expect(create().disabled).toBe(true);
    wrapper.vm.createFolder();
    expect(RestApiClient.createFolder).not.toHaveBeenCalled();
    wrapper.vm.newFolderForm.name = "  QA B case  ";
    await flushPromises();
    create().click();
    await flushPromises();
    expect(RestApiClient.createFolder).toHaveBeenCalledWith("QA B case");
    wrapper.unmount();
  });
});

describe("FolderList", () => {
  const FILES = [
    { id: 1, uuid: "f1", display_name: "empty.txt", filesize: 0, magic_mime: "inode/x-empty", user: { id: 1 }, updated_at: "2026-12-27T08:00:00Z" },
    { id: 2, uuid: "d1", display_name: "Sub", workflows: [], user: { id: 1 }, updated_at: "2026-12-27T08:00:00Z" },
  ];
  const mountList = () =>
    mount(FolderList, {
      props: { items: FILES, isLoading: false, folder: { id: 5, workflows: [] } },
      global: { plugins: [vuetify, pinia()], mocks: routeMocks("folder"), stubs: { RouterLink: { template: "<a><slot /></a>" }, ProfilePicture: true } },
      attachTo: document.body,
    });

  it("treats a zero-byte file as a file (it was deleted as a folder)", async () => {
    const wrapper = mountList();
    expect(wrapper.vm.isFile(FILES[0])).toBe(true);
    expect(wrapper.vm.isFile(FILES[1])).toBe(false);
    await wrapper.find('button[aria-label="Delete empty.txt"]').trigger("click");
    await flushPromises();
    expect(document.body.textContent).toContain("Delete file?");
    [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Delete file").click();
    await flushPromises();
    expect(RestApiClient.deleteFile).toHaveBeenCalledWith(FILES[0]);
    expect(RestApiClient.deleteFolder).not.toHaveBeenCalled();
    expect(wrapper.emitted("file-deleted")).toHaveLength(1);
    wrapper.unmount();
  });

  it("asks in the app's own dialog before deleting a folder, and Cancel keeps it", async () => {
    const confirmSpy = vi.fn();
    window.confirm = confirmSpy;
    const wrapper = mountList();
    await wrapper.find('button[aria-label="Delete Sub"]').trigger("click");
    await flushPromises();
    expect(confirmSpy).not.toHaveBeenCalled();
    expect(document.body.textContent).toContain("Delete folder?");
    [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Cancel").click();
    await flushPromises();
    expect(RestApiClient.deleteFolder).not.toHaveBeenCalled();
    wrapper.unmount();
  });
});

describe("UploadFile", () => {
  it("warns before uploading a file that is already in the folder", async () => {
    const wrapper = mount(UploadFile, {
      props: { folderId: "5", existingFiles: [{ display_name: "eicar.com", filesize: 68 }] },
      global: { plugins: [vuetify] },
    });
    await flushPromises();
    wrapper.vm.files = [new File(["x".repeat(68)], "eicar.com"), new File(["y"], "new.txt")];
    await flushPromises();
    expect(wrapper.text()).toContain("Already in this folder");
    expect(wrapper.text()).toContain("eicar.com:");
    expect(wrapper.text()).toContain("Upload anyway");
    wrapper.vm.files = [new File(["y"], "new.txt")];
    await flushPromises();
    expect(wrapper.text()).not.toContain("Already in this folder");
  });
});

describe("Folder page", () => {
  const mountFolder = () =>
    mount(Folder, {
      props: { folderId: "85" },
      global: {
        plugins: [vuetify, pinia()],
        mocks: routeMocks("folder", { folderId: "85" }),
        stubs: { RouterLink: { template: "<a><slot /></a>" }, Breadcrumbs: true, FolderList: true, CaseTabs: true, WorkflowCanvas: true, Workflow: true },
      },
    });

  it("says a deleted or unknown case does not exist (it spun on Loading items forever)", async () => {
    RestApiClient.getFolder.mockRejectedValueOnce({ response: { status: 404 } });
    const wrapper = mountFolder();
    await flushPromises();
    expect(wrapper.text()).toContain("This case or folder does not exist");
    expect(wrapper.text()).toContain("Back to the dashboard");
  });

  it("shows Add from evidence share disabled, with the reason, when no share is mounted", async () => {
    RestApiClient.getFolder.mockResolvedValueOnce({ id: 85, display_name: "QA", workflows: [], user_roles: [], group_roles: [] });
    const wrapper = mountFolder();
    await flushPromises();
    const btn = wrapper.findAll("button").find((b) => b.text().includes("Add from evidence share"));
    expect(btn.exists()).toBe(true);
    expect(btn.attributes("disabled")).toBeDefined();
    expect(btn.element.parentElement.getAttribute("title")).toContain("docker-compose.evidence.yml");
  });

  it("enables Add from evidence share when the server has a share", async () => {
    RestApiClient.getStorageProviders.mockResolvedValueOnce([{ name: "evidence", display_name: "Evidence", available: true }]);
    RestApiClient.getFolder.mockResolvedValueOnce({ id: 85, display_name: "QA", workflows: [], user_roles: [], group_roles: [] });
    const wrapper = mountFolder();
    await flushPromises();
    const btn = wrapper.findAll("button").find((b) => b.text().includes("Add from evidence share"));
    expect(btn.attributes("disabled")).toBeUndefined();
  });
});

describe("Read-only platform roles (viewer, auditor)", () => {
  it("canWritePlatform follows the top bar's role logic", async () => {
    const { canWritePlatform } = await import("@/components/case/roles");
    expect(canWritePlatform({ role: "viewer" })).toBe(false);
    expect(canWritePlatform({ role: "auditor" })).toBe(false);
    expect(canWritePlatform({ role: "analyst" })).toBe(true);
    expect(canWritePlatform({ role: "lead" })).toBe(true);
    expect(canWritePlatform({ is_admin: true, role: "viewer" })).toBe(true);
    expect(canWritePlatform(null)).toBe(false);
  });

  it("hides New case on the case list for a viewer", async () => {
    const wrapper = mount(Home, {
      global: {
        plugins: [vuetify, createTestingPinia({ initialState: { user: { user: { id: 3, username: "v", role: "viewer" } } } })],
        mocks: routeMocks("myFolders"),
        stubs: { HomeDashboard: true, FolderListRoot: true },
      },
    });
    await flushPromises();
    expect(wrapper.findAll("button").some((b) => b.text() === "New case")).toBe(false);
  });

  it("hides Upload, New subfolder, Share and the evidence share for an auditor even with folder Owner role", async () => {
    RestApiClient.getFolder.mockResolvedValueOnce({ id: 85, display_name: "QA", workflows: [], user_roles: [], group_roles: [] });
    const wrapper = mount(Folder, {
      props: { folderId: "85" },
      global: {
        plugins: [vuetify, createTestingPinia({ initialState: { user: { user: { id: 3, username: "a", role: "auditor" } } } })],
        mocks: routeMocks("folder", { folderId: "85" }),
        stubs: { RouterLink: { template: "<a><slot /></a>" }, Breadcrumbs: true, FolderList: true, CaseTabs: true, WorkflowCanvas: true, Workflow: true },
      },
    });
    await flushPromises();
    const labels = wrapper.findAll("button").map((b) => b.text());
    for (const hidden of ["Upload files", "New subfolder", "Share", "Add from evidence share"]) {
      expect(labels.some((l) => l.includes(hidden))).toBe(false);
    }
    expect(labels.some((l) => l.includes("Export case ZIP"))).toBe(true);
  });
});
