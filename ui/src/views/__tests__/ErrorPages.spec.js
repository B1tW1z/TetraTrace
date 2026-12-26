// TetraTrace — b1tw1z:3
import { describe, it, expect, vi } from "vitest";
import NotFound from "../NotFound.vue";
import ServerError from "../ServerError.vue";
import { mountPublic } from "./publicTestUtils";

describe("NotFound", () => {
  it("shows the exhibit tag and the missing path", async () => {
    const { wrapper } = await mountPublic(NotFound, { path: "/definitely-missing?x=1" });
    expect(wrapper.find(".bigtag").text()).toContain("404");
    expect(wrapper.find(".bigtag").text()).toContain("NOT IN CUSTODY");
    expect(wrapper.find("h1").text()).toBe("Evidence not found");
    expect(wrapper.find(".path").text()).toContain("/definitely-missing?x=1");
    expect(wrapper.text()).toContain("Go to Home");
  });
});

describe("ServerError", () => {
  it("lists request, status, time and a reference", async () => {
    const { wrapper } = await mountPublic(ServerError, {
      path: "/error",
      props: { status: "500", request: "/folder/1" },
    });
    expect(wrapper.find(".kick").text()).toBe("Error 500");
    expect(wrapper.find("h1").text()).toBe("Chain broken");
    const rows = wrapper.findAll(".det dt").map((dt) => dt.text());
    expect(rows).toEqual(["request", "status", "time", "ref"]);
    const values = wrapper.findAll(".det dd").map((dd) => dd.text());
    expect(values[0]).toBe("/folder/1");
    expect(values[1]).toBe("500 Internal Server Error");
    expect(values[2]).not.toMatch(/\d{4}|\//); // time of day only, no date
    expect(values[3]).toMatch(/^[0-9a-f]{8}$/);
  });

  it("explains an unreachable server", async () => {
    const { wrapper } = await mountPublic(ServerError, { path: "/error", props: { status: "unreachable" } });
    expect(wrapper.find(".kick").text()).toBe("Server unreachable");
    expect(wrapper.text()).toContain("could not reach its API server");
  });

  it("copies the details for an admin", async () => {
    const writeText = vi.fn().mockResolvedValue();
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const { wrapper } = await mountPublic(ServerError, {
      path: "/error",
      props: { status: "502", request: "/folder/9" },
    });
    const copy = wrapper.findAll("button").find((b) => b.text().includes("Copy details"));
    await copy.trigger("click");
    expect(writeText).toHaveBeenCalledWith(expect.stringContaining("status   502 Bad Gateway"));
    expect(writeText.mock.calls[0][0]).toContain("request  /folder/9");
  });

  it("retries by going back to the failed request", async () => {
    const { wrapper, router } = await mountPublic(ServerError, {
      path: "/error",
      props: { status: "500", request: "/faq" },
    });
    const retry = wrapper.findAll("button").find((b) => b.text().includes("Try again"));
    await retry.trigger("click");
    await new Promise((r) => setTimeout(r));
    expect(router.currentRoute.value.name).toBe("faq");
  });
});
