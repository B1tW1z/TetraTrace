// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import Terms, { SECTIONS } from "../Terms.vue";
import { mountPublic } from "./publicTestUtils";

const MONTHS = /\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+\d|\b(19|20)\d\d\b|last updated/i;

describe("Terms", () => {
  it("lists nine numbered sections, closed by default", async () => {
    const { wrapper } = await mountPublic(Terms, { path: "/terms" });
    const items = wrapper.findAll(".tt-acc .it");
    expect(items).toHaveLength(9);
    expect(items[0].find(".num").text()).toBe("01");
    expect(wrapper.findAll('.q[aria-expanded="true"]')).toHaveLength(0);
    expect(wrapper.text()).toContain("Draft for review, not legal advice");
  });

  it("carries no dates anywhere", async () => {
    const { wrapper } = await mountPublic(Terms, { path: "/terms" });
    await wrapper.findAll(".acc-tools button")[0].trigger("click"); // expand all
    expect(wrapper.text()).not.toMatch(MONTHS);
    expect(JSON.stringify(SECTIONS)).not.toMatch(MONTHS);
  });

  it("searches the text, highlights hits and opens matching sections", async () => {
    const { wrapper } = await mountPublic(Terms, { path: "/terms" });
    await wrapper.find(".tt-search input").setValue("warranty");
    expect(wrapper.find(".res").text()).toBe("1 of 9 sections mention “warranty”");
    const item = wrapper.find(".tt-acc .it");
    expect(item.find(".q").attributes("aria-expanded")).toBe("true");
    expect(item.find("mark").text().toLowerCase()).toBe("warranty");
  });

  it("filters by topic and expands or collapses everything", async () => {
    const { wrapper } = await mountPublic(Terms, { path: "/terms" });
    const chip = wrapper.findAll(".tt-chip").find((c) => c.text().startsWith("Accounts"));
    await chip.trigger("click");
    expect(wrapper.findAll(".tt-acc .it")).toHaveLength(2);
    await wrapper.findAll(".acc-tools button")[0].trigger("click");
    expect(wrapper.findAll('.q[aria-expanded="true"]')).toHaveLength(2);
    expect(wrapper.find(".roles").text()).toContain("auditor");
    await wrapper.findAll(".acc-tools button")[1].trigger("click");
    expect(wrapper.findAll('.q[aria-expanded="true"]')).toHaveLength(0);
  });
});
