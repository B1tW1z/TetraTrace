// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import { mount } from "@vue/test-utils";
import LoadingScreen from "../LoadingScreen.vue";

describe("LoadingScreen", () => {
  it("shows the wordmark and a status line", () => {
    const wrapper = mount(LoadingScreen, { props: { status: "Loading workers…" } });
    expect(wrapper.find(".wm").text()).toBe("TetraTrace");
    expect(wrapper.find('[role="status"]').text()).toBe("Loading workers…");
    expect(wrapper.findAll("path[pathLength='1']")).toHaveLength(2);
  });

  it("defaults the status text", () => {
    expect(mount(LoadingScreen).text()).toContain("Opening case file…");
  });

  it("covers the window when fullscreen", () => {
    expect(mount(LoadingScreen, { props: { fullscreen: true } }).classes()).toContain("fullscreen");
  });

  it("has a 24 px inline variant labelled by the status", () => {
    const wrapper = mount(LoadingScreen, { props: { inline: true, status: "Saving" } });
    expect(wrapper.find(".wm").exists()).toBe(false);
    expect(wrapper.attributes("role")).toBe("status");
    expect(wrapper.attributes("aria-label")).toBe("Saving");
    expect(wrapper.find("svg").attributes("width")).toBe("24");
  });
});
