// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, afterEach } from "vitest";
import Landing from "../Landing.vue";
import { mountPublic } from "./publicTestUtils";

function setReducedMotion(reduce) {
  vi.spyOn(window, "matchMedia").mockImplementation((query) => ({
    matches: reduce && query.includes("reduced-motion"),
    media: query,
    addEventListener() {},
    removeEventListener() {},
  }));
}

describe("Landing", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  it("lists the eleven workers, the upstream slot and seven templates", async () => {
    setReducedMotion(true);
    const { wrapper } = await mountPublic(Landing, { path: "/welcome" });
    expect(wrapper.findAll(".wk > li")).toHaveLength(12);
    expect(wrapper.find(".wk .up").text()).toContain("Upstream workers");
    expect(wrapper.findAll(".tpl .tc")).toHaveLength(7);
    for (const id of ["workers", "how-it-works", "templates", "privacy"]) {
      expect(wrapper.find(`section#${id}`).exists()).toBe(true);
    }
  });

  it("shows every verdict at once with reduced motion", async () => {
    setReducedMotion(true);
    const { wrapper } = await mountPublic(Landing, { path: "/welcome" });
    const stamps = wrapper.findAll(".tasks .verdict-stamp").map((s) => s.text());
    expect(stamps).toEqual(["Complete", "Complete", "Flagged", "Flagged", "Complete", "Complete"]);
    expect(wrapper.find(".scan").exists()).toBe(false);
    expect(wrapper.find(".rec").text()).toBe("complete");
    expect(wrapper.find(".replay").exists()).toBe(false);
  });

  it("lands the stamps one by one while the scan runs", async () => {
    setReducedMotion(false);
    vi.stubGlobal("IntersectionObserver", undefined);
    vi.useFakeTimers();
    const { wrapper } = await mountPublic(Landing, { path: "/welcome" });
    expect(wrapper.findAll(".tasks .verdict-stamp")).toHaveLength(0);
    expect(wrapper.find(".scan").exists()).toBe(true);
    expect(wrapper.find(".rec").text()).toBe("scanning");

    await vi.advanceTimersByTimeAsync(1100);
    expect(wrapper.findAll(".tasks .verdict-stamp")).toHaveLength(1);
    expect(wrapper.find(".tasks .verdict-stamp").classes()).toContain("landing");

    await vi.advanceTimersByTimeAsync(450 * 5);
    expect(wrapper.findAll(".tasks .verdict-stamp")).toHaveLength(6);
    expect(wrapper.find(".con-f").text()).toContain("6/6 tasks");
    expect(wrapper.find(".con-f").text()).toContain("priority HIGH");
    expect(wrapper.find(".con-f").text()).toContain("PDF ready");
    expect(wrapper.find(".scan").exists()).toBe(false);
    expect(wrapper.find(".steps li.on h3").text()).toBe("Export the PDF");

    await wrapper.find(".replay").trigger("click");
    expect(wrapper.findAll(".tasks .verdict-stamp")).toHaveLength(0);
  });

  it("links to sign in, request access, GitHub and is signed in the footer", async () => {
    setReducedMotion(true);
    const { wrapper } = await mountPublic(Landing, { path: "/welcome" });
    const hrefs = wrapper.findAll("a").map((a) => a.attributes("href"));
    expect(hrefs).toContain("/login");
    expect(hrefs).toContain("/login?register=1");
    expect(hrefs).toContain("https://github.com/B1tW1z/TetraTrace");
    expect(hrefs).toContain("/terms");
    expect(wrapper.find("footer").text()).toContain("made by b1tw1z:3");
  });
});
