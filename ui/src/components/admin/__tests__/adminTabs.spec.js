// TetraTrace — b1tw1z:3
// Admin page tabs built in QA pass A: Workers, Groups, Templates, Maintenance.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";

vi.mock("@/RestApiClient", () => ({
  default: {
    getTaskQueue: vi.fn(),
    getGroups: vi.fn(),
    getAdminUsers: vi.fn(),
    getGroupUsers: vi.fn(),
    createGroup: vi.fn(),
    deleteGroup: vi.fn(),
    addGroupUsers: vi.fn(),
    removeGroupUsers: vi.fn(),
    runMaintenance: vi.fn(),
    getWorkflowTemplates: vi.fn(),
    updateWorkflowTemplate: vi.fn(),
    deleteWorkflowTemplate: vi.fn(),
  },
}));

import RestApiClient from "@/RestApiClient";
import { mergeWorkers, summarize, shortTaskName, formatUptime } from "../workers";
import { templateTasks, templateWorkers } from "../templates";
import AdminWorkers from "../AdminWorkers.vue";
import AdminGroups from "../AdminGroups.vue";
import AdminTemplates from "../AdminTemplates.vue";
import AdminMaintenance from "../AdminMaintenance.vue";

globalThis.visualViewport ??= {
  width: 1280, height: 800, offsetLeft: 0, offsetTop: 0, scale: 1,
  addEventListener() {}, removeEventListener() {},
};
globalThis.ResizeObserver ??= class { observe() {} unobserve() {} disconnect() {} };

const vuetify = createVuetify({ components, directives });
const mountIt = (component) =>
  mount(component, {
    global: { plugins: [vuetify], mocks: { $filters: { formatTime: (v) => `T(${v})` } }, stubs: { VDialog: { template: "<div><slot /></div>" } } },
  });

const SPEC = JSON.stringify({
  workflow: {
    type: "chain",
    tasks: [
      { type: "task", task_name: "tetratrace-worker-disk.tasks.analyze", tasks: [
        { type: "task", task_name: "tetratrace-worker-ioc.tasks.extract", tasks: [] },
      ] },
      { type: "task", task_name: "tetratrace-worker-disk.tasks.timeline", tasks: [] },
    ],
  },
});

describe("workers.js", () => {
  const answers = {
    ping: [{ "celery@a": { ok: "pong" } }, { "celery@b": { ok: "pong" } }],
    stats: {
      "celery@a": { total: { "x.tasks.y": 3, "x.tasks.z": 2 }, uptime: 986, pool: { "max-concurrency": 1 } },
      "celery@b": { total: {}, uptime: 7200, pool: { "max-concurrency": 2 } },
    },
    active: {
      "celery@a": [],
      "celery@b": [{ id: "t1", name: "tetratrace-worker-disk.tasks.analyze", time_start: 1798300000 }],
    },
    reserved: { "celery@a": [{}], "celery@b": [] },
    scheduled: { "celery@a": [], "celery@b": [] },
    queues: {
      "celery@a": [{ name: "tetratrace-worker-email" }],
      "celery@b": [{ name: "tetratrace-worker-disk" }],
      "celery@c": [{ name: "openrelik-worker-plaso" }],
    },
  };

  it("merges the answers into one row per worker, busy first", () => {
    const rows = mergeWorkers(answers);
    expect(rows.map((r) => r.label)).toEqual(["tetratrace-worker-disk", "openrelik-worker-plaso", "tetratrace-worker-email"]);
    const disk = rows[0];
    expect(disk).toMatchObject({ host: "celery@b", busy: true, answers: true, concurrency: 2, uptime: 7200, processed: 0 });
    expect(disk.active[0]).toMatchObject({ id: "t1", short: "disk · analyze" });
    expect(disk.active[0].started).toMatch(/^2026-/);
    const email = rows.find((r) => r.host === "celery@a");
    expect(email).toMatchObject({ busy: false, reserved: 1, processed: 5 });
    // c shows up in the queue answer but did not answer the ping
    expect(rows.find((r) => r.host === "celery@c").answers).toBe(false);
  });

  it("summarizes and formats", () => {
    expect(summarize(mergeWorkers(answers))).toEqual({ total: 3, answering: 2, busy: 1, activeTasks: 1, waiting: 1 });
    expect(shortTaskName("openrelik-worker-plaso.tasks.log2timeline")).toBe("plaso · log2timeline");
    expect(formatUptime(986)).toBe("16 min");
    expect(formatUptime(7200)).toBe("2 h");
    expect(formatUptime(200000)).toBe("2 d");
    expect(formatUptime(null)).toBe("—");
  });
});

describe("templates.js", () => {
  it("lists the tasks and workers of a template spec", () => {
    expect(templateTasks(SPEC)).toHaveLength(3);
    expect(templateWorkers(SPEC)).toEqual(["disk", "ioc"]);
    expect(templateTasks("{broken")).toEqual([]);
    expect(templateTasks("null")).toEqual([]);
  });
});

describe("AdminWorkers", () => {
  beforeEach(() => vi.resetAllMocks());

  it("shows each worker with its status", async () => {
    RestApiClient.getTaskQueue.mockImplementation(async (what) => ({
      "workers/ping": [{ "celery@b": { ok: "pong" } }],
      "workers/stats": { "celery@b": { total: { a: 4 }, uptime: 60 } },
      "tasks/active": { "celery@b": [{ id: "t1", name: "tetratrace-worker-disk.tasks.analyze" }] },
      "tasks/reserved": { "celery@b": [] },
      "tasks/scheduled": { "celery@b": [] },
      "queues/active": { "celery@b": [{ name: "tetratrace-worker-disk" }] },
    })[what]);
    const wrapper = mountIt(AdminWorkers);
    await flushPromises();
    expect(RestApiClient.getTaskQueue).toHaveBeenCalledTimes(6);
    expect(wrapper.find(".summary").text()).toContain("1 of 1 workers answer");
    const row = wrapper.find("tbody tr");
    expect(row.text()).toContain("tetratrace-worker-disk");
    expect(row.text()).toContain("Busy");
    expect(row.text()).toContain("disk · analyze");
    wrapper.unmount();
  });

  it("says so when no answer came back", async () => {
    RestApiClient.getTaskQueue.mockRejectedValue({ response: { status: 403, data: { detail: "User is not an admin" } } });
    const wrapper = mountIt(AdminWorkers);
    await flushPromises();
    expect(wrapper.text()).toContain("The workers could not be asked: User is not an admin");
    wrapper.unmount();
  });
});

describe("AdminGroups", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    RestApiClient.getGroups.mockResolvedValue([{ id: 2, name: "Malware team" }, { id: 1, name: "Everyone" }]);
    RestApiClient.getAdminUsers.mockResolvedValue([
      { username: "alice", is_active: true }, { username: "bob", is_active: true }, { username: "zed", is_active: false },
    ]);
    RestApiClient.getGroupUsers.mockImplementation(async (name) =>
      name === "Everyone" ? [{ username: "alice" }, { username: "bob" }] : [{ username: "alice" }],
    );
  });

  it("lists groups with members; Everyone first and not deletable", async () => {
    const wrapper = mountIt(AdminGroups);
    await flushPromises();
    const cards = wrapper.findAll(".group-card");
    expect(cards.map((c) => c.attributes("data-group"))).toEqual(["Everyone", "Malware team"]);
    expect(cards[0].find(".delete-btn").exists()).toBe(false);
    expect(cards[0].text()).toContain("built in");
    expect(cards[1].find(".delete-btn").exists()).toBe(true);
    // candidates: active users not yet in the group
    expect(wrapper.vm.candidates({ name: "Malware team" })).toEqual(["bob"]);
    wrapper.unmount();
  });

  it("creates a group, refusing a duplicate name", async () => {
    RestApiClient.createGroup.mockResolvedValue({ name: "IR" });
    const wrapper = mountIt(AdminGroups);
    await flushPromises();
    wrapper.vm.form = { name: "malware TEAM", description: "", users: [] };
    expect(wrapper.vm.nameError).toBe("A group with this name exists.");
    await wrapper.vm.createGroup();
    expect(RestApiClient.createGroup).not.toHaveBeenCalled();
    wrapper.vm.form = { name: " IR ", description: "Incident response", users: ["bob"] };
    await wrapper.vm.createGroup();
    await flushPromises();
    expect(RestApiClient.createGroup).toHaveBeenCalledWith("IR", "Incident response", ["bob"]);
    expect(wrapper.emitted("notify")[0]).toEqual(["Group IR created."]);
    wrapper.unmount();
  });

  it("adds and removes members and deletes a group", async () => {
    RestApiClient.addGroupUsers.mockResolvedValue([]);
    RestApiClient.removeGroupUsers.mockResolvedValue([]);
    RestApiClient.deleteGroup.mockResolvedValue(null);
    const wrapper = mountIt(AdminGroups);
    await flushPromises();
    const group = { name: "Malware team" };
    wrapper.vm.adding = { "Malware team": ["bob"] };
    await wrapper.vm.addMembers(group);
    expect(RestApiClient.addGroupUsers).toHaveBeenCalledWith("Malware team", ["bob"]);
    await wrapper.vm.removeMember(group, "alice");
    expect(RestApiClient.removeGroupUsers).toHaveBeenCalledWith("Malware team", ["alice"]);
    wrapper.vm.confirmDelete = group;
    await wrapper.vm.deleteGroup();
    expect(RestApiClient.deleteGroup).toHaveBeenCalledWith("Malware team");
    expect(wrapper.emitted("notify").map((e) => e[0])).toEqual([
      "Added bob to Malware team.", "Removed alice from Malware team.", "Group Malware team deleted.",
    ]);
    wrapper.unmount();
  });
});

describe("AdminTemplates", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    RestApiClient.getWorkflowTemplates.mockResolvedValue([
      { id: 7, display_name: "Disk triage", description: "", spec_json: SPEC, user_id: 1, created_at: "2026-12-01T00:00:00Z" },
      { id: 8, display_name: "Archive", description: "Old", spec_json: "null", user_id: 2 },
    ]);
    RestApiClient.getAdminUsers.mockResolvedValue([{ id: 1, username: "admin" }]);
  });

  it("lists templates with what they run and their owner", async () => {
    const wrapper = mountIt(AdminTemplates);
    await flushPromises();
    const rows = wrapper.findAll("tbody tr[data-template]");
    expect(rows.map((r) => r.attributes("data-template"))).toEqual(["8", "7"]); // by name
    expect(rows[1].text()).toContain("3 tasks");
    expect(rows[1].text()).toContain("disk, ioc");
    expect(rows[1].text()).toContain("admin");
    expect(rows[0].text()).toContain("#2"); // owner not in the user list
    wrapper.vm.filter = "ioc";
    await flushPromises();
    expect(wrapper.findAll("tbody tr[data-template]")).toHaveLength(1);
    wrapper.unmount();
  });

  it("renames and deletes a template", async () => {
    RestApiClient.updateWorkflowTemplate.mockResolvedValue({ id: 7, display_name: "Disk triage v2", description: "New" });
    RestApiClient.deleteWorkflowTemplate.mockResolvedValue(null);
    const wrapper = mountIt(AdminTemplates);
    await flushPromises();
    const disk = wrapper.vm.templates.find((t) => t.id === 7);
    wrapper.vm.openEdit(disk);
    wrapper.vm.form = { display_name: " Disk triage v2 ", description: " New " };
    await wrapper.vm.save();
    expect(RestApiClient.updateWorkflowTemplate).toHaveBeenCalledWith(7, { display_name: "Disk triage v2", description: "New" });
    expect(disk.display_name).toBe("Disk triage v2");
    wrapper.vm.confirmDelete = disk;
    await wrapper.vm.remove();
    expect(RestApiClient.deleteWorkflowTemplate).toHaveBeenCalledWith(7);
    expect(wrapper.vm.templates.map((t) => t.id)).toEqual([8]);
    wrapper.unmount();
  });

  it("reports a refused change", async () => {
    RestApiClient.updateWorkflowTemplate.mockRejectedValue({ response: { data: { detail: "Only the template's owner or an admin can change it." } } });
    const wrapper = mountIt(AdminTemplates);
    await flushPromises();
    wrapper.vm.openEdit(wrapper.vm.templates[0]);
    await wrapper.vm.save();
    expect(wrapper.emitted("notify")[0]).toEqual(["Only the template's owner or an admin can change it.", "error"]);
    wrapper.unmount();
  });
});

describe("AdminMaintenance", () => {
  beforeEach(() => vi.resetAllMocks());

  it("needs a dry run that finds something before running for real", async () => {
    const wrapper = mountIt(AdminMaintenance);
    expect(wrapper.vm.canRunForReal("purge-deleted-files")).toBe(false);
    RestApiClient.runMaintenance.mockResolvedValueOnce({ dry_run: true, matched_files: 0, matched_bytes: 0, errors: [] });
    await wrapper.vm.run("purge-deleted-files", true);
    expect(RestApiClient.runMaintenance).toHaveBeenCalledWith("purge-deleted-files", "30D", true);
    expect(wrapper.vm.canRunForReal("purge-deleted-files")).toBe(false);
    await flushPromises();
    expect(wrapper.find('[data-job="purge-deleted-files"] .result').text()).toContain("No deleted files to purge.");

    RestApiClient.runMaintenance.mockResolvedValueOnce({ dry_run: true, matched_files: 3, matched_bytes: 2500000, errors: [] });
    await wrapper.vm.run("purge-deleted-files", true);
    expect(wrapper.vm.canRunForReal("purge-deleted-files")).toBe(true);
    expect(wrapper.vm.describe("purge-deleted-files", wrapper.vm.results["purge-deleted-files"])).toBe(
      "Would purge 3 deleted files (2.5 MB).",
    );

    RestApiClient.runMaintenance.mockResolvedValueOnce({
      dry_run: false, matched_files: 3, purged_files: 3, freed_bytes: 2500000, references_kept: 0, missing_on_disk: 0, errors: [],
    });
    wrapper.vm.confirm = wrapper.vm.jobs[0];
    await wrapper.vm.runConfirmed();
    expect(RestApiClient.runMaintenance).toHaveBeenLastCalledWith("purge-deleted-files", "30D", false);
    expect(wrapper.emitted("notify")[0]).toEqual(["Purged 3 files, freed 2.5 MB."]);
    expect(wrapper.vm.canRunForReal("purge-deleted-files")).toBe(false); // the dry run is used up
    wrapper.unmount();
  });

  it("forgets dry runs when the age changes, and lists empty folders", async () => {
    RestApiClient.runMaintenance.mockResolvedValue({ dry_run: true, count: 2, folders: [{ id: 4, display_name: "tmp" }, { id: 5, display_name: "old" }] });
    const wrapper = mountIt(AdminMaintenance);
    await wrapper.vm.run("soft-delete-empty-folders", true);
    await flushPromises();
    expect(wrapper.find('[data-job="soft-delete-empty-folders"] .folders').text()).toContain("#4 tmp");
    expect(wrapper.vm.canRunForReal("soft-delete-empty-folders")).toBe(true);
    wrapper.vm.retention = "";
    await flushPromises();
    expect(wrapper.vm.results).toEqual({});
    await wrapper.vm.run("soft-delete-empty-folders", true);
    expect(RestApiClient.runMaintenance).toHaveBeenLastCalledWith("soft-delete-empty-folders", "", true);
    wrapper.unmount();
  });
});
