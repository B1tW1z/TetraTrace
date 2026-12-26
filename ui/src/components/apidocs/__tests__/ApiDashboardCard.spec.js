// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, beforeEach } from "vitest";
import { mount, flushPromises } from "@vue/test-utils";
import { createVuetify } from "vuetify";
import * as components from "vuetify/components";
import * as directives from "vuetify/directives";
import axios from "axios";
import ApiDashboardCard from "../ApiDashboardCard.vue";
import { CATALOG } from "./fixtureSpec";

vi.mock("axios", () => ({ default: { get: vi.fn() } }));

async function mountCard(props = {}) {
  const wrapper = mount(ApiDashboardCard, {
    props,
    global: {
      plugins: [createVuetify({ components, directives })],
      stubs: { RouterLink: { props: ["to"], template: '<a :data-to="JSON.stringify(to)"><slot /></a>' } },
    },
  });
  await flushPromises();
  return wrapper;
}

describe("ApiDashboardCard", () => {
  beforeEach(() => {
    axios.get.mockReset();
  });

  it("shows the total and the largest categories with counts", async () => {
    axios.get.mockResolvedValue({ data: CATALOG });
    const wrapper = await mountCard({ limit: 3 });
    expect(wrapper.find(".total").text()).toBe("6endpoints in 4 categories");
    const cats = wrapper.findAll(".cat").map((c) => `${c.find(".name").text()} ${c.find(".n").text()}`);
    expect(cats).toEqual(["Workflows and templates 2", "Administration 2", "Sign-in and tokens 1"]);
    expect(JSON.parse(wrapper.find(".cat").attributes("data-to"))).toEqual({ name: "apiDocs", hash: "#cat-workflows" });
  });

  it("links to the endpoint list and to API keys", async () => {
    axios.get.mockResolvedValue({ data: CATALOG });
    const wrapper = await mountCard();
    expect(wrapper.text()).toContain("Endpoints by category");
    expect(wrapper.text()).toContain("Your API keys");
    expect(wrapper.text()).toContain("Docs and curl recipes");
  });

  it("says so when the list cannot be loaded", async () => {
    axios.get.mockRejectedValue(new Error("down"));
    const wrapper = await mountCard();
    expect(wrapper.text()).toContain("could not be loaded");
  });
});
