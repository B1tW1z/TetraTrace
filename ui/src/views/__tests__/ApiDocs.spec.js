// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, beforeEach } from "vitest";
import { flushPromises } from "@vue/test-utils";
import { createPinia } from "pinia";
import axios from "axios";
import RestApiClient from "@/RestApiClient";
import ApiDocs from "../ApiDocs.vue";
import { mountPublic } from "./publicTestUtils";
import { CATALOG, SPEC } from "@/components/apidocs/__tests__/fixtureSpec";

vi.mock("axios", () => ({ default: { get: vi.fn() } }));
vi.mock("@/RestApiClient", () => ({
  default: { getUserApiKeys: vi.fn(), createUserApiKey: vi.fn(), deleteUserApiKey: vi.fn() },
}));

const KEY = {
  id: 7,
  display_name: "nightly",
  description: "export job",
  created_at: "2025-12-25T10:00:00Z",
  token_exp: "2026-01-01T10:00:00",
};
const exp = Math.floor(Date.parse("2027-01-03T10:00:00Z") / 1000);
const NEW_TOKEN = `eyJhbGciOiJIUzI1NiJ9.${btoa(JSON.stringify({ exp })).replace(/=+$/, "")}.sig`;

// users/me answers with `user`, or 401 (signed out); the spec always loads.
function serve({ user = null, spec = SPEC, catalog = CATALOG } = {}) {
  axios.get.mockImplementation((url) => {
    if (url.endsWith("/endpoints")) return catalog ? Promise.resolve({ data: catalog }) : Promise.reject({ response: { status: 404 } });
    if (url.endsWith("/openapi.json")) return spec ? Promise.resolve({ data: spec }) : Promise.reject(new Error("down"));
    if (url.endsWith("/users/me/")) {
      return user ? Promise.resolve({ data: user }) : Promise.reject({ response: { status: 401 } });
    }
    if (url.endsWith("/auth/refresh")) return Promise.reject({ response: { status: 401 } });
    return Promise.reject(new Error(`unexpected ${url}`));
  });
}

async function mountPage(path = "/api") {
  const result = await mountPublic(ApiDocs, { path, plugins: [createPinia()] });
  await flushPromises();
  return result;
}

describe("ApiDocs", () => {
  beforeEach(() => {
    axios.get.mockReset();
    RestApiClient.getUserApiKeys.mockReset().mockResolvedValue([KEY]);
    RestApiClient.createUserApiKey.mockReset().mockResolvedValue({ token: NEW_TOKEN, display_name: "ci" });
    RestApiClient.deleteUserApiKey.mockReset().mockResolvedValue(null);
    Element.prototype.scrollIntoView = vi.fn();
    Object.defineProperty(navigator, "clipboard", { value: { writeText: vi.fn().mockResolvedValue() }, configurable: true });
  });

  it("builds the reference from the public openapi.json, grouped by tag", async () => {
    serve();
    const { wrapper } = await mountPage();
    expect(axios.get).toHaveBeenCalledWith(expect.stringMatching(/\/api\/v1\/openapi\.json$/));
    expect(wrapper.find(".res").text()).toBe("8 endpoints under /api/v1 in 6 groups");
    expect(wrapper.findAll(".tag-group h3").map((h) => h.text())).toEqual([
      "Users & API keys 1",
      "Files 1",
      "Workflows 2",
      "Cases & folders 1",
      "Assistant 2",
      "Admin 1",
    ]);
    expect(wrapper.findAll(".tt-ep")).toHaveLength(8);
    expect(wrapper.find(".base code").text()).toMatch(/\/api\/v1$/);
    expect(wrapper.text()).toContain("made by b1tw1z:3");
  });

  it("shows the guide: auth flow, roles, recipes and a sign-in link when signed out", async () => {
    serve();
    const { wrapper } = await mountPage();
    expect(wrapper.find("#authentication").text()).toContain("x-openrelik-refresh-token");
    expect(wrapper.find("#authentication").text()).toContain("No CSRF token needed");
    expect(wrapper.findAll("#recipes .recipe")).toHaveLength(10);
    const signIn = wrapper.find(".signed-out a");
    expect(signIn.attributes("href")).toBe("/login?redirect=/api");
    expect(wrapper.find("#quick-start").text()).toContain("paste-your-api-key-here");
    expect(RestApiClient.getUserApiKeys).not.toHaveBeenCalled();
  });

  it("filters by search and method, hiding the guide while filtering", async () => {
    serve();
    const { wrapper } = await mountPage();
    await wrapper.find(".tt-search input").setValue("pdf");
    expect(wrapper.find(".res").text()).toBe("1 of 8 endpoints match");
    expect(wrapper.findAll(".tt-ep")).toHaveLength(1);
    expect(wrapper.find(".tt-ep .path mark").text()).toBe("pdf");
    expect(wrapper.find("#authentication").exists()).toBe(false);
    expect(wrapper.find(".filtered-note").exists()).toBe(true);

    await wrapper.find(".filtered-note button").trigger("click");
    const del = wrapper.findAll(".cats .tt-chip").find((c) => c.text().startsWith("DELETE"));
    await del.trigger("click");
    expect(wrapper.findAll(".tt-ep .tt-method").map((m) => m.text())).toEqual(["DELETE"]);

    await wrapper.find(".tt-search input").setValue("no such endpoint");
    expect(wrapper.text()).toContain("No endpoints match");
  });

  it("opens an endpoint with parameters, body fields, responses and curl", async () => {
    serve();
    const { wrapper } = await mountPage();
    const card = wrapper.find("#op-create-workflow-folders-folder-id-workflows-post");
    await card.find(".head").trigger("click");
    expect(card.find(".head").attributes("aria-expanded")).toBe("true");
    const text = card.text();
    expect(text).toContain("Create a new workflow.");
    expect(text).not.toContain("request_body");
    expect(text).toContain("WorkflowCreateRequest");
    expect(card.findAll("tbody tr").map((r) => r.find("td").text())).toEqual(["folder_id*", "folder_id*", "file_ids*", "template_id", "template_params"]);
    expect(text).not.toContain("x-csrf-token");
    expect(text).toContain("Read-only roles (auditor, viewer) get 403.");
    expect(card.find(".tt-code code").text()).toContain('curl -s -X POST "$API/folders/$FOLDER_ID/workflows/"');
    expect(card.find(".hint").text()).toContain("FOLDER_ID");
  });

  it("escapes descriptions from the server", async () => {
    serve();
    const { wrapper } = await mountPage();
    const card = wrapper.find("#op-get-faq-assistant-faq-get");
    await card.find(".head").trigger("click");
    expect(card.find("img").exists()).toBe(false);
    expect(card.text()).toContain("<img src=x onerror=alert(1)>");
    expect(card.find(".pub").text()).toBe("public");
  });

  it("opens the endpoint named in the URL hash", async () => {
    serve();
    const { wrapper } = await mountPage("/api#op-get-faq-assistant-faq-get");
    await flushPromises();
    expect(wrapper.find("#op-get-faq-assistant-faq-get .head").attributes("aria-expanded")).toBe("true");
  });

  it("shows an error with a retry when the spec cannot be loaded", async () => {
    serve({ spec: null });
    const { wrapper } = await mountPage();
    expect(wrapper.text()).toContain("could not be loaded");
    serve();
    await wrapper.findAll(".empty button").at(0).trigger("click");
    await flushPromises();
    expect(wrapper.findAll(".tt-ep")).toHaveLength(8);
  });

  it("lets a signed-in user create a key, shown once and filled into the quick start", async () => {
    serve({ user: { username: "admin", display_name: "Admin", is_admin: true } });
    const { wrapper } = await mountPage();
    expect(wrapper.find(".who").text()).toContain("Admin");
    expect(wrapper.find(".keys").text()).toContain("nightly");
    expect(wrapper.find(".keys").text()).toContain("expired");
    expect(wrapper.find(".life").text()).toContain("7 days");

    const inputs = wrapper.findAll(".create input");
    await inputs[0].setValue("ci");
    await inputs[1].setValue("pipeline");
    await wrapper.find(".create").trigger("submit");
    await flushPromises();
    expect(RestApiClient.createUserApiKey).toHaveBeenCalledWith("ci", 10080, "pipeline");
    expect(wrapper.find(".fresh .key").text()).toBe(NEW_TOKEN);
    expect(wrapper.find(".fresh").text()).toContain("Shown once");
    expect(wrapper.find("#quick-start").text()).toContain(`export TT_API_KEY="${NEW_TOKEN}"`);
    expect(wrapper.find("#recipes .setup").text()).toContain(NEW_TOKEN);

    await wrapper.find(".copybtn").trigger("click");
    await flushPromises();
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(NEW_TOKEN);

    await wrapper.find(".dismiss").trigger("click");
    expect(wrapper.find(".fresh").exists()).toBe(false);
    expect(wrapper.find("#quick-start").text()).not.toContain(NEW_TOKEN);
  });

  it("revokes a key after a confirm", async () => {
    serve({ user: { username: "admin", is_admin: true } });
    const { wrapper } = await mountPage();
    await wrapper.find(".keys .revoke").trigger("click");
    expect(RestApiClient.deleteUserApiKey).not.toHaveBeenCalled();
    await wrapper.find(".keys .revoke.really").trigger("click");
    await flushPromises();
    expect(RestApiClient.deleteUserApiKey).toHaveBeenCalledWith(7);
  });

  it("warns read-only users that writes answer 403", async () => {
    serve({ user: { username: "val", role: "viewer" } });
    const { wrapper } = await mountPage();
    expect(wrapper.find(".who").text()).toContain("viewer · read-only");
    expect(wrapper.find(".ro-note").text()).toContain("403");
  });
});

describe("ApiDocs: endpoints by category", () => {
  beforeEach(() => {
    axios.get.mockReset();
    RestApiClient.getUserApiKeys.mockReset().mockResolvedValue([]);
    Element.prototype.scrollIntoView = vi.fn();
  });

  it("lists the server's categories with counts, descriptions and access badges", async () => {
    serve();
    const { wrapper } = await mountPage();
    const section = wrapper.find("#endpoints");
    expect(section.findAll(".cat h3").map((h) => h.text())).toEqual([
      "Sign-in and tokens 1",
      "Cases and folders 1",
      "Workflows and templates 2",
      "Administration 2",
    ]);
    expect(section.find(".cat header p").text()).toContain("Outside /api/v1");
    expect(section.find(".count").text()).toBe("6 endpoints in 4 categories");
    const badges = section.findAll(".cat .tt-access").map((b) => `${b.text()}|${b.classes().find((c) => c.startsWith("a-"))}`);
    expect(badges).toEqual(["Public|a-public", "Write|a-write", "Write|a-write", "Case access|a-signed", "Admin|a-admin", "Audit readers|a-audit"]);
    expect(section.find(".src").exists()).toBe(false);
    expect(wrapper.find('.side a[href="#endpoints"]').text()).toContain("By category");
  });

  it("filters the list with its own box", async () => {
    serve();
    const { wrapper } = await mountPage();
    const section = wrapper.find("#endpoints");
    await section.find(".filter input").setValue("admin patch");
    expect(section.findAll(".cat .row")).toHaveLength(1);
    expect(section.find(".count").text()).toBe("1 of 6 endpoints");
    await section.find(".filter input").setValue("zzz");
    expect(section.text()).toContain("No endpoints match");
  });

  it("opens the full reference entry when a row is clicked", async () => {
    serve();
    const { wrapper } = await mountPage();
    const row = wrapper.findAll("#endpoints .row.link").find((r) => r.text().includes("report.pdf"));
    await row.trigger("click");
    await flushPromises();
    const card = wrapper.find("#op-get-workflow-pdf-report");
    expect(card.find(".head").attributes("aria-expanded")).toBe("true");
    expect(card.find(".tt-code code").text()).toContain("-o report.pdf");
    // Rows without OpenAPI details (the admin audit log is not in this fixture) are not buttons.
    const audit = wrapper.findAll("#endpoints .row").find((r) => r.text().includes("/admin/audit"));
    expect(audit.element.tagName).toBe("DIV");
  });

  it("falls back to openapi.json when the server has no /endpoints", async () => {
    serve({ catalog: null });
    const { wrapper } = await mountPage();
    const section = wrapper.find("#endpoints");
    expect(section.find(".src").text()).toContain("Built from openapi.json");
    expect(section.find(".count").text()).toBe("8 endpoints in 6 categories");
  });

  it("supports the /api#endpoints deep link", async () => {
    serve();
    const { wrapper } = await mountPage("/api#endpoints");
    await flushPromises();
    expect(wrapper.vm.current).toBe("endpoints");
    expect(window.location.hash).toBe("#endpoints");
  });

  it("swaps Sign in for Open dashboard when signed in", async () => {
    serve({ user: { username: "admin", is_admin: true } });
    const { wrapper } = await mountPage();
    expect(wrapper.find(".tt-pnav .acts").text()).toContain("Open dashboard");
    expect(wrapper.find(".tt-pnav .acts").text()).not.toContain("Sign in");
  });
});
