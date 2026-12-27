// TetraTrace — b1tw1z:3 · QA pass B: Cancel / Retry buttons on tasks.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";

vi.mock("@/RestApiClient", () => ({
  default: {
    cancelTask: vi.fn(() => Promise.resolve({ workflow_id: 7, tasks: [{ id: 3, status_short: "REVOKED" }] })),
    retryTask: vi.fn(() => Promise.resolve({ workflow_id: 7, tasks: [{ id: 9, status_short: "PENDING" }] })),
  },
}));
import RestApiClient from "@/RestApiClient";
import TaskControls from "../TaskControls.vue";

const vuetify = createVuetify({ components, directives });
// happy-dom has no visualViewport; Vuetify's dialog overlay positions against it.
globalThis.visualViewport ??= {
  width: 1280, height: 800, offsetLeft: 0, offsetTop: 0, scale: 1,
  addEventListener() {}, removeEventListener() {},
};
const bus = { emit: vi.fn() };

function mountControls(task, provide = {}) {
  return mount(TaskControls, {
    props: { task, folderId: 5, workflowId: 7, taskName: "Plaso" },
    global: { plugins: [vuetify], provide, mocks: { $eventBus: bus } },
    attachTo: document.body,
  });
}

beforeEach(() => {
  vi.clearAllMocks();
  document.body.innerHTML = "";
});

describe("TaskControls", () => {
  it("shows Cancel on a running task and asks before cancelling", async () => {
    const wrapper = mountControls({ id: 3, status_short: "PROGRESS" });
    const cancel = wrapper.find('button[aria-label="Cancel Plaso"]');
    expect(cancel.exists()).toBe(true);
    expect(wrapper.find('button[aria-label="Retry Plaso"]').exists()).toBe(false);
    await cancel.trigger("click");
    await flushPromises();
    expect(RestApiClient.cancelTask).not.toHaveBeenCalled(); // confirm first
    const confirm = [...document.querySelectorAll("button")].find((b) => b.textContent.trim() === "Cancel task");
    expect(document.body.textContent).toContain("Cancel this task?");
    confirm.click();
    await flushPromises();
    expect(RestApiClient.cancelTask).toHaveBeenCalledWith(5, 7, 3);
    expect(wrapper.emitted("changed")[0][0].action).toBe("cancel");
    wrapper.unmount();
  });

  it("retries a failed task straight away", async () => {
    const wrapper = mountControls({ id: 4, status_short: "FAILURE" });
    expect(wrapper.find('button[aria-label="Cancel Plaso"]').exists()).toBe(false);
    await wrapper.find('button[aria-label="Retry Plaso"]').trigger("click");
    await flushPromises();
    expect(RestApiClient.retryTask).toHaveBeenCalledWith(5, 7, 4);
    expect(wrapper.emitted("changed")[0][0]).toMatchObject({ action: "retry" });
    wrapper.unmount();
  });

  it("shows nothing for finished tasks or for people who cannot edit", () => {
    expect(mountControls({ id: 4, status_short: "SUCCESS" }).find("button").exists()).toBe(false);
    expect(mountControls({ id: 4, status_short: "FAILURE" }, { canControlTasks: false }).find("button").exists()).toBe(false);
  });

  it("reports a 409 and reloads so the buttons match the task", async () => {
    RestApiClient.retryTask.mockRejectedValueOnce({ response: { status: 409, data: { detail: "The task is still running." } } });
    const wrapper = mountControls({ id: 4, status_short: "REVOKED" });
    await wrapper.find('button[aria-label="Retry Plaso"]').trigger("click");
    await flushPromises();
    expect(bus.emit).toHaveBeenCalledWith("showSnackbar", expect.objectContaining({ message: "Could not retry the task: The task is still running.", color: "error" }));
    expect(wrapper.emitted("changed")[0][0]).toEqual({ action: "retry", response: null });
    wrapper.unmount();
  });
});
