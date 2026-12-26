// TetraTrace — b1tw1z:3
import { describe, it, expect } from "vitest";
import { navItems, activeKey, userRole } from "../navItems";

describe("top bar navigation", () => {
  it("shows Admin only to roles that can open it", () => {
    const keys = (user) => navItems(user).map((i) => i.key);
    expect(keys({ is_admin: true })).toContain("admin");
    expect(navItems({ is_admin: true }).at(-1).title).toBe("Admin");
    expect(navItems({ role: "auditor" }).at(-1).title).toBe("Audit log");
    expect(keys({ role: "analyst" })).not.toContain("admin");
    expect(keys({ role: "viewer" })).toEqual(["dashboard", "cases", "shared", "metrics", "api", "faq", "about"]);
  });

  it("marks the section of the current page", () => {
    const items = navItems({ role: "analyst" });
    expect(activeKey(items, "home")).toBe("dashboard");
    expect(activeKey(items, "caseTimeline")).toBe("cases");
    expect(activeKey(items, "file")).toBe("cases");
    expect(activeKey(items, "apiDocs")).toBe("api");
    expect(activeKey(items, "welcome")).toBe("about");
    expect(activeKey(items, "somethingElse")).toBe(null);
  });

  it("treats users without a role as analysts", () => {
    expect(userRole({})).toBe("analyst");
    expect(userRole(null)).toBe("");
  });
});
