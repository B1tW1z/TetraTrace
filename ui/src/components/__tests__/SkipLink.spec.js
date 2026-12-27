// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import { mount } from "@vue/test-utils";
import SkipLink from "../SkipLink.vue";

describe("SkipLink", () => {
  it("moves keyboard focus to the main content", async () => {
    const main = document.createElement("main");
    main.id = "main";
    main.tabIndex = -1;
    main.scrollIntoView = () => {};
    document.body.appendChild(main);
    const wrapper = mount(SkipLink, { attachTo: document.body });
    expect(wrapper.text()).toBe("Skip to main content");
    expect(wrapper.attributes("href")).toBe("#main");
    await wrapper.trigger("click");
    expect(document.activeElement).toBe(main);
    wrapper.unmount();
    main.remove();
  });
});
