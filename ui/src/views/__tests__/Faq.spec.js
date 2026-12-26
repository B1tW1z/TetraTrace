// TetraTrace — b1tw1z:3
import { describe, it, expect, vi, beforeEach } from "vitest";
import axios from "axios";
import Faq from "../Faq.vue";
import { mountPublic } from "./publicTestUtils";

vi.mock("axios", () => ({ default: { get: vi.fn() } }));

const ENTRIES = [
  { q: "What is TetraTrace?", a: "A forensics platform on your own machine.", topic: "Getting started" },
  { q: "How do I upload evidence?", a: "Use **Upload**; every file is hashed.", topic: "Getting started" },
  { q: "Is my evidence sent anywhere?", a: "No. <img src=x onerror=alert(1)> stays local.", topic: "Privacy & evidence" },
  { q: "How do roles work?", a: "Admins approve accounts.", topic: "Accounts, roles & audit" },
];

describe("Faq", () => {
  beforeEach(() => {
    axios.get.mockReset();
  });

  it("loads the public FAQ without credentials and groups it by topic", async () => {
    axios.get.mockResolvedValue({ data: ENTRIES });
    const { wrapper } = await mountPublic(Faq, { path: "/faq" });
    expect(axios.get).toHaveBeenCalledWith(expect.stringMatching(/\/api\/v1\/assistant\/faq$/));
    expect(wrapper.findAll(".grp").map((g) => g.text())).toEqual([
      "Getting started",
      "Privacy & evidence",
      "Accounts, roles & audit",
    ]);
    expect(wrapper.findAll(".tt-acc .it")).toHaveLength(4);
    expect(wrapper.find(".res").text()).toBe("4 answers in 3 topics");
  });

  it("renders bold safely and never injects HTML from answers", async () => {
    axios.get.mockResolvedValue({ data: ENTRIES });
    const { wrapper } = await mountPublic(Faq, { path: "/faq" });
    expect(wrapper.html()).toContain("<strong>Upload</strong>");
    expect(wrapper.find(".a img").exists()).toBe(false);
    expect(wrapper.html()).toContain("&lt;img");
  });

  it("filters, counts and highlights as you search, opening matching answers", async () => {
    axios.get.mockResolvedValue({ data: ENTRIES });
    const { wrapper } = await mountPublic(Faq, { path: "/faq" });
    await wrapper.find(".tt-search input").setValue("evidence");
    expect(wrapper.find(".res").text()).toBe("2 of 4 answers mention “evidence”");
    expect(wrapper.findAll(".tt-acc .it")).toHaveLength(2);
    expect(wrapper.findAll(".qt mark").map((m) => m.text())).toEqual(["evidence", "evidence"]);
    // The question matched but its answer did not, so it stays closed.
    const buttons = wrapper.findAll(".q");
    expect(buttons.map((b) => b.attributes("aria-expanded"))).toEqual(["false", "false"]);
    expect(wrapper.text()).toContain("All questions");
  });

  it("narrows by topic chip", async () => {
    axios.get.mockResolvedValue({ data: ENTRIES });
    const { wrapper } = await mountPublic(Faq, { path: "/faq" });
    const chip = wrapper.findAll(".tt-chip").find((c) => c.text().startsWith("Privacy"));
    await chip.trigger("click");
    expect(chip.attributes("aria-pressed")).toBe("true");
    expect(wrapper.findAll(".tt-acc .it")).toHaveLength(1);
  });

  it("toggles an answer open and closed", async () => {
    axios.get.mockResolvedValue({ data: ENTRIES });
    const { wrapper } = await mountPublic(Faq, { path: "/faq" });
    const q = wrapper.find(".q");
    await q.trigger("click");
    expect(q.attributes("aria-expanded")).toBe("true");
    await q.trigger("click");
    expect(q.attributes("aria-expanded")).toBe("false");
  });

  it("shows an error with a retry when the server cannot be reached", async () => {
    axios.get.mockRejectedValue(new Error("Network Error"));
    const { wrapper } = await mountPublic(Faq, { path: "/faq" });
    expect(wrapper.text()).toContain("could not be loaded");
    expect(wrapper.text()).toContain("Try again");
  });

  it("points stuck visitors to the assistant and shows the signature", async () => {
    axios.get.mockResolvedValue({ data: ENTRIES });
    const { wrapper } = await mountPublic(Faq, { path: "/faq" });
    expect(wrapper.text()).toContain("Ask the assistant");
    expect(wrapper.text()).toContain("made by b1tw1z:3");
  });
});
