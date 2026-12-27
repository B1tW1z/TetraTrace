// TetraTrace — b1tw1z:3
// Sign-in lockout: the message on the sign-in page and Unlock on the admin page.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";
import { createTestingPinia } from "@pinia/testing";

vi.mock("axios", () => ({ default: { get: vi.fn(), post: vi.fn() } }));
vi.mock("@/RestApiClient", () => ({
  default: {
    getPlatformRoles: vi.fn(),
    getAdminUsers: vi.fn(),
    getAuditLog: vi.fn(),
    unlockUser: vi.fn(),
    resetUserPassword: vi.fn(),
  },
}));

import axios from "axios";
import RestApiClient from "@/RestApiClient";
import Login from "../Login.vue";
import Admin from "../Admin.vue";
import { mountPublic } from "./publicTestUtils";

// happy-dom has no visualViewport; Vuetify's snackbar overlay positions against it.
globalThis.visualViewport ??= {
  width: 1280, height: 800, offsetLeft: 0, offsetTop: 0, scale: 1,
  addEventListener() {}, removeEventListener() {},
};

const LOCKED =
  "Too many failed sign-in attempts. Sign-in for this username is locked for 15 more minutes " +
  "(until 10:42 UTC). Try again later, or ask an admin to unlock it.";

async function signIn(wrapper, username, password) {
  const inputs = wrapper.findAll("input");
  await inputs.find((i) => i.attributes("autocomplete") === "username").setValue(username);
  await inputs.find((i) => i.attributes("autocomplete") === "current-password").setValue(password);
  await wrapper.findAll("button").find((b) => b.text() === "Sign in").trigger("click");
  await flushPromises();
}

describe("Login lockout", () => {
  beforeEach(() => {
    axios.get.mockResolvedValue({ data: { enabled: false, require_approval: true } });
  });

  it("shows the lockout message from a 429 and keeps it on screen", async () => {
    axios.post.mockRejectedValue({ response: { status: 429, data: { detail: LOCKED } } });
    const { wrapper } = await mountPublic(Login, { path: "/login" });
    await signIn(wrapper, "alice", "wrong");
    const alert = wrapper.find(".lockout");
    expect(alert.exists()).toBe(true);
    expect(alert.text()).toContain("Sign-in locked");
    expect(alert.text()).toContain("until 16:12 IST"); // shown in the user's zone (IST by default)
    expect(wrapper.vm.showError).toBe(false); // not the transient error snackbar
    expect(wrapper.vm.password).toBe("");
    wrapper.unmount();
  });

  it("clears the message when the username changes, and plain failures use the snackbar", async () => {
    axios.post.mockRejectedValueOnce({ response: { status: 429, data: { detail: LOCKED } } });
    const { wrapper } = await mountPublic(Login, { path: "/login" });
    await signIn(wrapper, "alice", "wrong");
    expect(wrapper.find(".lockout").exists()).toBe(true);
    axios.post.mockRejectedValueOnce({ response: { status: 401, data: { detail: "Incorrect username or password" } } });
    await signIn(wrapper, "bob", "wrong");
    expect(wrapper.find(".lockout").exists()).toBe(false);
    expect(wrapper.vm.showError).toBe(true);
    expect(wrapper.vm.error).toBe("Incorrect username or password");
    wrapper.unmount();
  });
});

const vuetify = createVuetify({ components, directives });
const USERS = [
  {
    uuid: "u-alice", username: "alice", display_name: "Alice", auth_method: "local", role: "analyst",
    is_active: true, is_admin: false, locked_until: "2026-12-27T10:42:00Z", failed_sign_ins: 5,
  },
  {
    uuid: "u-boss", username: "boss", display_name: "Boss", auth_method: "local", role: "admin",
    is_active: true, is_admin: true, locked_until: null, failed_sign_ins: 0,
  },
];

function mountAdmin() {
  return mount(Admin, {
    global: {
      plugins: [
        vuetify,
        createTestingPinia({ initialState: { user: { user: { uuid: "u-boss", is_admin: true, role: "admin" } } } }),
      ],
      mocks: { $filters: { formatTime: (v) => `T(${v})` } },
      stubs: { VDialog: true },
    },
  });
}

describe("Admin lockout", () => {
  beforeEach(() => {
    RestApiClient.getPlatformRoles.mockResolvedValue([{ name: "admin", description: "" }, { name: "analyst", description: "" }]);
    RestApiClient.getAdminUsers.mockResolvedValue(USERS.map((u) => ({ ...u })));
    RestApiClient.getAuditLog.mockResolvedValue([]);
  });

  it("lists locked accounts and unlocks one", async () => {
    RestApiClient.unlockUser.mockResolvedValue({ username: "alice", was_locked: true });
    const wrapper = mountAdmin();
    await flushPromises();
    expect(wrapper.find(".locked-banner").text()).toContain("1 account is locked");
    expect(wrapper.find(".locked-banner").text()).toContain("alice");
    const chip = wrapper.find(".locked-chip");
    expect(chip.text()).toContain("Locked until T(2026-12-27T10:42:00Z)");
    expect(chip.attributes("title")).toBe("5 failed sign-ins");
    const buttons = wrapper.findAll(".unlock-btn");
    expect(buttons).toHaveLength(1);

    await buttons[0].trigger("click");
    await flushPromises();
    expect(RestApiClient.unlockUser).toHaveBeenCalledWith("u-alice");
    expect(wrapper.find(".unlock-btn").exists()).toBe(false);
    expect(wrapper.find(".locked-chip").exists()).toBe(false);
    expect(wrapper.find(".locked-banner").exists()).toBe(false);
    expect(wrapper.vm.snackbar.text).toBe("alice can sign in again.");
    wrapper.unmount();
  });

  it("keeps the lock and reports the error when unlocking fails", async () => {
    RestApiClient.unlockUser.mockRejectedValue({ response: { data: { detail: "User not found" } } });
    const wrapper = mountAdmin();
    await flushPromises();
    await wrapper.find(".unlock-btn").trigger("click");
    await flushPromises();
    expect(wrapper.find(".locked-chip").exists()).toBe(true);
    expect(wrapper.vm.snackbar).toMatchObject({ text: "User not found", color: "error" });
    wrapper.unmount();
  });

  it("offers the lockout entries in the audit filter", () => {
    const wrapper = mountAdmin();
    expect(wrapper.vm.auditActions).toEqual(expect.arrayContaining(["login.locked", "login.unlock"]));
    wrapper.unmount();
  });
});
