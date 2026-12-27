// TetraTrace — b1tw1z:3
// Regression tests for the QA pass A fixes: admin page (own row, title, audit paging, tabs),
// global 403 toast, lockout time zone, session probe redirect, public header, login, API keys.
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";
import { createTestingPinia } from "@pinia/testing";

vi.mock("axios", () => ({ default: { get: vi.fn(), post: vi.fn(), create: vi.fn() } }));
vi.mock("@/RestApiClient", () => ({
  default: {
    getPlatformRoles: vi.fn(),
    getAdminUsers: vi.fn(),
    getAuditLog: vi.fn(),
    updateAdminUser: vi.fn(),
    resetUserPassword: vi.fn(),
    createUserApiKey: vi.fn(),
    getUserApiKeys: vi.fn(),
    deleteUserApiKey: vi.fn(),
  },
}));

import axios from "axios";
import RestApiClient from "@/RestApiClient";
import Admin, { sameUuid } from "../Admin.vue";
import Login from "../Login.vue";
import PublicHeader from "@/components/public/PublicHeader.vue";
import ApiKeysPanel from "@/components/apidocs/ApiKeysPanel.vue";
import { forbiddenMessage, installApiErrorToasts } from "@/utils/apiErrorToast";
import { localizeUtcClock } from "@/utils/timeZone";
import { checkSignedIn } from "@/components/public/signedIn";
import { mountPublic } from "./publicTestUtils";

globalThis.visualViewport ??= {
  width: 1280, height: 800, offsetLeft: 0, offsetTop: 0, scale: 1,
  addEventListener() {}, removeEventListener() {},
};

const vuetify = createVuetify({ components, directives });
const ADMIN_UUID = "2eff1f890c254254abb867e211775f7c"; // /users/me/ sends it without dashes
const USERS = [
  { uuid: "2eff1f89-0c25-4254-abb8-67e211775f7c", username: "admin", display_name: "admin", auth_method: "local",
    role: "admin", is_active: true, is_admin: true, locked_until: null },
  { uuid: "aaaa-1", username: "ana", display_name: "Ana", auth_method: "local", role: "analyst", is_active: true,
    is_admin: false, locked_until: null },
];

function mountAdmin(user) {
  return mount(Admin, {
    global: {
      plugins: [vuetify, createTestingPinia({ initialState: { user: { user } } })],
      mocks: { $filters: { formatTime: (v) => `T(${v})` } },
      stubs: { VDialog: true, AdminGroups: true, AdminTemplates: true, AdminWorkers: true, AdminMaintenance: true },
    },
  });
}

describe("Admin page", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    RestApiClient.getPlatformRoles.mockResolvedValue([{ name: "admin", description: "" }, { name: "analyst", description: "" }]);
    RestApiClient.getAdminUsers.mockResolvedValue(USERS.map((u) => ({ ...u })));
    RestApiClient.getAuditLog.mockResolvedValue([]);
  });

  it("matches UUIDs with and without dashes", () => {
    expect(sameUuid("2eff1f89-0c25-4254-abb8-67e211775f7c", ADMIN_UUID)).toBe(true);
    expect(sameUuid("a", "")).toBe(false);
  });

  it("gives the signed-in admin no Disable button and a locked role on their own row", async () => {
    const wrapper = mountAdmin({ uuid: ADMIN_UUID, username: "admin", is_admin: true, role: "admin" });
    await flushPromises();
    const rows = wrapper.findAll("tbody tr");
    const own = rows.find((r) => r.text().includes("admin") && !r.text().includes("Ana"));
    const other = rows.find((r) => r.text().includes("Ana"));
    expect(own.findAll("button").map((b) => b.text())).not.toContain("Disable");
    expect(own.find(".v-select--disabled, .v-field--disabled").exists()).toBe(true);
    expect(other.findAll("button").map((b) => b.text())).toContain("Disable");
    wrapper.unmount();
  });

  it("shows all admin tabs to an admin and only the audit log, titled so, to a lead", async () => {
    const admin = mountAdmin({ uuid: ADMIN_UUID, is_admin: true, role: "admin" });
    await flushPromises();
    expect(admin.findAll(".v-tab").map((t) => t.text().replace(/\d+$/, "").trim())).toEqual([
      "Users", "Groups", "Templates", "Workers", "Maintenance", "Audit log",
    ]);
    expect(admin.find(".page-title").text()).toBe("Admin");
    admin.unmount();

    RestApiClient.getAdminUsers.mockClear();
    const lead = mountAdmin({ uuid: "x", is_admin: false, role: "lead" });
    await flushPromises();
    expect(lead.findAll(".v-tab")).toHaveLength(0);
    expect(lead.find(".page-title").text()).toBe("Audit log");
    expect(RestApiClient.getAdminUsers).not.toHaveBeenCalled();
    lead.unmount();

    const viewer = mountAdmin({ uuid: "y", is_admin: false, role: "viewer" });
    await flushPromises();
    expect(viewer.find(".no-access").text()).toContain("Your role (viewer) cannot open the admin page");
    viewer.unmount();
  });

  it("pages through the audit log 50 at a time", async () => {
    const entry = (id) => ({ id, created_at: "2026-12-27T08:00:00Z", username: "x", action: "login", method: "POST",
      path: "/auth/local", status_code: 200, ip_address: "1.2.3.4", detail: id === 1 ? "after 5 failed sign-ins" : null });
    RestApiClient.getAuditLog.mockImplementation(async ({ offset }) =>
      Array.from({ length: offset === 0 ? 51 : 3 }, (_, i) => entry(offset + i + 1)),
    );
    const wrapper = mountAdmin({ uuid: "x", is_admin: false, role: "auditor" });
    await flushPromises();
    expect(RestApiClient.getAuditLog).toHaveBeenLastCalledWith({ limit: 51, offset: 0 });
    expect(wrapper.findAll("tbody tr")).toHaveLength(50);
    expect(wrapper.find(".audit-range").text()).toBe("Entries 1–50");
    expect(wrapper.find(".detail").text()).toBe("after 5 failed sign-ins");
    await wrapper.findAll("button").find((b) => b.text() === "Older").trigger("click");
    await flushPromises();
    expect(RestApiClient.getAuditLog).toHaveBeenLastCalledWith({ limit: 51, offset: 50 });
    expect(wrapper.find(".audit-range").text()).toBe("Entries 51–53 (oldest)");
    expect(wrapper.findAll("button").find((b) => b.text() === "Older").attributes("disabled")).toBeDefined();
    wrapper.unmount();
  });

  it("says what changed when a user is approved or given a role", async () => {
    RestApiClient.updateAdminUser.mockResolvedValue({ ...USERS[1], role: "lead" });
    const wrapper = mountAdmin({ uuid: ADMIN_UUID, is_admin: true, role: "admin" });
    await flushPromises();
    await wrapper.vm.update(wrapper.vm.users[1], { role: "lead" });
    await flushPromises();
    expect(wrapper.vm.snackbar).toMatchObject({ show: true, text: "ana is now lead." });
    wrapper.unmount();
  });
});

describe("global 403 toast", () => {
  it("turns an unhandled 403 into its message", () => {
    expect(forbiddenMessage({ response: { status: 403, data: { detail: "Your role (viewer) is read-only." } } })).toBe(
      "Your role (viewer) is read-only.",
    );
    expect(forbiddenMessage({ response: { status: 403, data: {} } })).toBe("You do not have permission to do that.");
    expect(forbiddenMessage({ response: { status: 500 } })).toBeNull();
    expect(forbiddenMessage(new Error("x"))).toBeNull();
  });

  it("shows it for Vue errors and stray rejections, and leaves other errors alone", () => {
    const app = { config: {} };
    const emit = vi.fn();
    const target = new EventTarget();
    installApiErrorToasts(app, emit, target);
    app.config.errorHandler({ response: { status: 403, data: { detail: "Nope" } } }, null, "");
    expect(emit).toHaveBeenCalledWith({ message: "Nope", color: "error", timeout: 6000 });
    const event = new Event("unhandledrejection", { cancelable: true });
    event.reason = { response: { status: 403, data: { detail: "Read-only" } } };
    target.dispatchEvent(event);
    expect(emit).toHaveBeenLastCalledWith({ message: "Read-only", color: "error", timeout: 6000 });
    expect(event.defaultPrevented).toBe(true);
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    app.config.errorHandler(new Error("boom"), null, "");
    expect(spy).toHaveBeenCalled();
    expect(emit).toHaveBeenCalledTimes(2);
    spy.mockRestore();
  });
});

describe("lockout time in the user's zone", () => {
  const msg = "Sign-in is locked for 15 more minutes (until 08:12 UTC). Try again later.";
  const now = new Date("2026-12-27T07:57:00Z");
  it("converts the UTC clock time", () => {
    expect(localizeUtcClock(msg, "Asia/Kolkata", now)).toContain("(until 13:42 IST)");
    expect(localizeUtcClock(msg, "UTC", now)).toBe(msg);
    expect(localizeUtcClock("no time here", "Asia/Kolkata", now)).toBe("no time here");
  });
  it("handles a lock that ends after midnight UTC", () => {
    const late = new Date("2026-12-27T23:55:00Z");
    expect(localizeUtcClock("locked (until 00:10 UTC)", "Asia/Kolkata", late)).toBe("locked (until 05:40 IST)");
  });
});

describe("signed-in check on public pages", () => {
  beforeEach(() => vi.resetAllMocks());
  it("uses the refresh cookie when the access token has expired", async () => {
    axios.get
      .mockRejectedValueOnce({ response: { status: 401 } })
      .mockResolvedValueOnce({ data: { new_csrf_token: "c" } })
      .mockResolvedValueOnce({ data: {} });
    expect(await checkSignedIn()).toBe(true);
    expect(axios.get.mock.calls[1][0]).toMatch(/\/auth\/refresh$/);
  });
  it("is signed out when the refresh fails too", async () => {
    axios.get.mockRejectedValue({ response: { status: 401 } });
    expect(await checkSignedIn()).toBe(false);
  });
});

describe("public header", () => {
  it("says Open dashboard when signed in and closes the mobile menu on Escape", async () => {
    const { wrapper } = await mountPublic(PublicHeader, { props: { signedIn: true } });
    expect(wrapper.find(".acts").text()).toContain("Open dashboard");
    await wrapper.find(".menu-btn").trigger("click");
    expect(wrapper.vm.menuOpen).toBe(true);
    document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
    expect(wrapper.vm.menuOpen).toBe(false);
    wrapper.unmount();
  });
});

describe("login form", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    axios.get.mockResolvedValue({ data: { enabled: true, require_approval: true } });
  });
  it("says what is missing instead of doing nothing, inline", async () => {
    const { wrapper } = await mountPublic(Login, { path: "/login" });
    await wrapper.findAll("button").find((b) => b.text() === "Sign in").trigger("click");
    await flushPromises();
    expect(axios.post).not.toHaveBeenCalled();
    expect(wrapper.find(".form-error").text()).toBe("Enter your username.");
    await wrapper.findAll("input").find((i) => i.attributes("autocomplete") === "username").setValue("alice");
    expect(wrapper.find(".form-error").exists()).toBe(false); // typing clears it
    await wrapper.findAll("button").find((b) => b.text() === "Sign in").trigger("click");
    await flushPromises();
    expect(wrapper.find(".form-error").text()).toBe("Enter your password.");
    wrapper.unmount();
  });
  it("keeps the deep link from the router as the place to return to", async () => {
    sessionStorage.removeItem("redirect_url");
    const { wrapper } = await mountPublic(Login, { path: "/login?redirect=/folder/3" });
    expect(sessionStorage.getItem("redirect_url")).toBe("/folder/3");
    wrapper.unmount();
  });
});

describe("API keys panel", () => {
  beforeEach(() => vi.resetAllMocks());
  it("hides the shown-once key when that key is revoked", async () => {
    RestApiClient.createUserApiKey.mockResolvedValue({ token: "eyJ.secret", display_name: "nightly" });
    RestApiClient.getUserApiKeys.mockResolvedValue([
      { id: 3, display_name: "nightly", token_exp: "2027-01-03T00:00:00" },
      { id: 9, display_name: "nightly", token_exp: "2027-01-03T00:00:00" },
    ]);
    RestApiClient.deleteUserApiKey.mockResolvedValue(null);
    const wrapper = mount(ApiKeysPanel, { global: { plugins: [vuetify] } });
    wrapper.vm.name = "nightly";
    await wrapper.vm.create();
    expect(wrapper.vm.newKey).toMatchObject({ token: "eyJ.secret", id: 9 });
    await wrapper.vm.revoke({ id: 3, display_name: "nightly" }); // an older key with the same name
    expect(wrapper.vm.newKey).not.toBeNull();
    await wrapper.vm.revoke({ id: 9, display_name: "nightly" });
    expect(wrapper.vm.newKey).toBeNull();
    expect(wrapper.emitted("key").at(-1)).toEqual([""]);
    wrapper.unmount();
  });
});
